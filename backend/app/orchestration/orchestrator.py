"""The run loop.

One turn of conversation, from a question to an answer, with everything the Terms of
Reference require happening in a fixed order that is visible in one file:

    guardrails → route → agent loop (bounded) → guardrails → persist → audit

The bounds are not decoration. An agent loop without a step cap, a token cap, a wall
clock and a cost ceiling is an unbounded bill and an unbounded latency, and both show
up in production rather than in testing. Each bound stops the run cleanly and says
why, because a run that stops with an explanation is operable and one that hangs is
not.

A write never happens here. When an agent proposes one, the loop records an approval
and ends the turn. That is the single most important line in this module.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from app.agents.base import AgentDefinition
from app.agents.registry import get_agent
from app.agents.tools.base import ProposedWrite, ToolContext, ToolResult
from app.auth.principal import CallerPrincipal
from app.config import Settings
from app.llm.protocol import Message, ModelError, Usage
from app.observability.cost import BudgetExceeded, RunBudget
from app.observability.logging import get_logger
from app.orchestration import events
from app.orchestration.events import RunEvent
from app.rag.retriever import PermissionLeak

logger = get_logger(__name__)


@dataclass(slots=True)
class RunOutcome:
    answer: str = ""
    agent: str = ""
    citations: list[dict[str, Any]] = field(default_factory=list)
    guardrails: list[dict[str, Any]] = field(default_factory=list)
    resources: list[str] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    cost_usd: float = 0.0
    approval_id: str | None = None
    stopped_reason: str = "complete"
    latency_ms: int = 0


class Orchestrator:
    def __init__(self, settings: Settings, services: Any) -> None:
        self._settings = settings
        self._services = services

    async def run(
        self,
        *,
        principal: CallerPrincipal,
        question: str,
        conversation_id: str,
        correlation_id: str,
        history: list[Message] | None = None,
    ) -> AsyncIterator[tuple[RunEvent, RunOutcome | None]]:
        """Yield events as they happen; the final yield carries the outcome."""
        started = time.monotonic()
        outcome = RunOutcome()
        budget = self._services.costs.new_run()

        # ---- input guardrails ------------------------------------------------
        checked = await self._services.guardrails.check_input(question)
        outcome.guardrails.extend(v.as_dict() for v in checked.verdicts)
        for verdict in checked.verdicts:
            yield events.guardrail(verdict.as_dict()), None
        if checked.blocked:
            outcome.answer = checked.blocked_by.reason if checked.blocked_by else "Blocked."
            outcome.stopped_reason = "guardrail"
            outcome.latency_ms = int((time.monotonic() - started) * 1000)
            yield events.error(outcome.answer, code="guardrail_blocked"), outcome
            return

        # ---- routing ----------------------------------------------------------
        try:
            decision = await self._services.router.route(question)
        except ModelError as exc:
            logger.error("orchestrator.router_failed", error=str(exc))
            outcome.answer = "The assistant is temporarily unavailable. Please try again."
            outcome.stopped_reason = "model_error"
            yield events.error(outcome.answer, code="model_error"), outcome
            return

        budget.record(self._settings.prices, self._settings.cheap_chat_deployment, decision.usage)
        agent = get_agent(decision.agent)
        outcome.agent = agent.name
        yield events.routed(decision.as_dict()), None

        if decision.needs_clarification:
            outcome.answer = (
                "I can help, but I want to send this to the right place. Is this about "
                "people and leave, finance and procurement, research and grants, or IT? "
                "A word is enough."
            )
            outcome.stopped_reason = "clarification"
            outcome.usage = budget.usage
            outcome.cost_usd = budget.cost_usd
            outcome.latency_ms = int((time.monotonic() - started) * 1000)
            for word in outcome.answer.split(" "):
                yield events.token(word + " "), None
            yield events.done("", stopped_reason="clarification"), outcome
            return

        # ---- the bounded agent loop -------------------------------------------
        async for event, finished in self._agent_loop(
            agent=agent,
            principal=principal,
            question=question,
            conversation_id=conversation_id,
            correlation_id=correlation_id,
            history=history or [],
            budget=budget,
            outcome=outcome,
        ):
            yield event, finished

        outcome.latency_ms = int((time.monotonic() - started) * 1000)

    async def _agent_loop(
        self,
        *,
        agent: AgentDefinition,
        principal: CallerPrincipal,
        question: str,
        conversation_id: str,
        correlation_id: str,
        history: list[Message],
        budget: RunBudget,
        outcome: RunOutcome,
    ) -> AsyncIterator[tuple[RunEvent, RunOutcome | None]]:
        tools = self._services.tools.subset(agent.tools)
        specs = [tool.spec() for tool in tools]
        by_name = {tool.name: tool for tool in tools}

        messages: list[Message] = [
            Message(role="system", content=agent.system_prompt),
            *history,
            Message(role="user", content=question),
        ]
        context_block = ""
        tool_context = ToolContext(
            principal=principal,
            correlation_id=correlation_id,
            conversation_id=conversation_id,
            services=self._services,
        )

        started = time.monotonic()
        for step in range(self._settings.max_agent_steps):
            if budget.exhausted:
                outcome.stopped_reason = "budget"
                break
            if time.monotonic() - started > self._settings.max_run_seconds:
                outcome.stopped_reason = "timeout"
                break

            try:
                deployment = self._services.costs.deployment_for(oid=principal.oid, day=_today())
            except BudgetExceeded as exc:
                outcome.answer = (
                    f"You have reached your daily usage allowance ({exc}). It resets at "
                    "midnight UTC, or IDDT can raise it."
                )
                outcome.stopped_reason = "daily_budget"
                yield events.error(outcome.answer, code="budget_exceeded"), outcome
                return

            try:
                completion = await self._services.chat_model.complete(
                    messages, tools=specs, temperature=0.1, deployment=deployment
                )
            except ModelError as exc:
                logger.error("orchestrator.model_failed", error=str(exc), step=step)
                outcome.answer = "The assistant is temporarily unavailable. Please try again."
                outcome.stopped_reason = "model_error"
                yield events.error(outcome.answer, code="model_error"), outcome
                return

            cost = budget.record(self._settings.prices, deployment, completion.usage)
            self._services.costs.record(
                oid=principal.oid, day=_today(), model=deployment, usage=completion.usage
            )
            yield (
                events.usage(
                    completion.usage.prompt_tokens, completion.usage.completion_tokens, cost
                ),
                None,
            )

            if not completion.tool_calls:
                messages.append(Message(role="assistant", content=completion.content))
                outcome.answer = completion.content
                break

            messages.append(
                Message(role="assistant", content="", tool_calls=list(completion.tool_calls))
            )

            for call in completion.tool_calls:
                tool = by_name.get(call.name)
                if tool is None:
                    messages.append(
                        Message(
                            role="tool",
                            content=f"No such tool: {call.name}",
                            tool_call_id=call.id,
                            name=call.name,
                        )
                    )
                    continue

                arguments = call.arguments()
                yield events.tool_call(tool.name, arguments), None

                try:
                    result = await tool.handler(tool_context, arguments)
                except PermissionLeak:
                    # Never degrade this into a normal tool error: the index returned
                    # something it should not have, and the run stops here.
                    outcome.answer = (
                        "I stopped this request because a retrieval result failed an "
                        "access check. IDDT has been notified."
                    )
                    outcome.stopped_reason = "permission_leak"
                    yield events.error(outcome.answer, code="permission_leak"), outcome
                    return
                except Exception as exc:
                    logger.warning("tool.failed", tool=tool.name, error=str(exc))
                    messages.append(
                        Message(
                            role="tool",
                            content=f"The {tool.name} tool failed: {type(exc).__name__}",
                            tool_call_id=call.id,
                            name=tool.name,
                        )
                    )
                    continue

                # ---- the write gate -------------------------------------------
                if isinstance(result, ProposedWrite):
                    approval = await self._services.approvals.request(
                        principal=principal,
                        conversation_id=conversation_id,
                        correlation_id=correlation_id,
                        agent=agent.name,
                        proposal=result,
                    )
                    outcome.approval_id = approval["id"]
                    outcome.answer = (
                        f"I have prepared this for you to check: {result.summary}. "
                        "Nothing has been sent. Approve it in the review queue and I "
                        "will carry it out."
                    )
                    outcome.stopped_reason = "awaiting_approval"
                    outcome.usage = budget.usage
                    outcome.cost_usd = budget.cost_usd
                    yield events.approval_required(approval), None
                    # Streamed as well as returned, so a client reading the event
                    # stream and a client reading the JSON response see the same
                    # answer rather than two different ones.
                    for word in outcome.answer.split(" "):
                        yield events.token(word + " "), None
                    yield events.done("", stopped_reason="awaiting_approval"), outcome
                    return

                assert isinstance(result, ToolResult)
                if result.citations:
                    outcome.citations = result.citations
                    context_block = result.content
                    yield events.citations(result.citations), None
                outcome.resources.extend(result.resource_ids)
                yield (
                    events.tool_result(
                        tool.name,
                        characters=len(result.content),
                        resources=result.resource_ids,
                    ),
                    None,
                )
                messages.append(
                    Message(
                        role="tool",
                        content=result.content,
                        tool_call_id=call.id,
                        name=tool.name,
                    )
                )
        else:
            outcome.stopped_reason = "step_limit"

        # ---- output guardrails -------------------------------------------------
        checked = await self._services.guardrails.check_output(
            outcome.answer,
            context=context_block,
            citations=len(outcome.citations),
            question=question,
        )
        outcome.guardrails.extend(v.as_dict() for v in checked.verdicts)
        for verdict in checked.verdicts:
            yield events.guardrail(verdict.as_dict()), None
        if checked.blocked:
            outcome.answer = checked.text
            outcome.citations = []
            outcome.stopped_reason = "grounding_blocked"

        outcome.usage = budget.usage
        outcome.cost_usd = budget.cost_usd

        for word in (outcome.answer or "").split(" "):
            if word:
                yield events.token(word + " "), None
        yield events.done("", stopped_reason=outcome.stopped_reason), outcome


def _today() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).date().isoformat()
