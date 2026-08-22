"""Routing a question to the function that should answer it.

Two passes, cheapest first:

1. **Deterministic.** Keyword scoring over the function vocabulary. When one function
   dominates — an unambiguous "how do I set up the VPN" — that is the answer, and no
   model is called. In the fixture corpus this settles a large share of questions for
   nothing, which matters when the budget is fixed and the volume is not.
2. **Model.** Anything ambiguous goes to a structured-output call constrained to the
   agent names, at temperature zero.

Below ``routing_confidence_threshold`` the router does not pick. It returns the
fallback agent with ``needs_clarification`` set, and the assistant asks one question
instead of confidently answering as the wrong function. Guessing is what makes users
stop trusting a router; asking costs one turn.

Every decision — method, choice, confidence — is recorded, which is what lets the
evaluation harness report routing accuracy as a trend rather than an anecdote.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from app.agents.keywords import score_agents
from app.agents.registry import AGENTS, FALLBACK_AGENT, routable_agents
from app.config import Settings
from app.llm.protocol import ChatModel, Message, Usage
from app.observability.logging import get_logger

logger = get_logger(__name__)

ROUTING_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "routing_decision",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "agent": {"type": "string", "enum": [*AGENTS.keys()]},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "reason": {"type": "string"},
            },
            "required": ["agent", "confidence", "reason"],
            "additionalProperties": False,
        },
    },
}

# A single function has to own the question by this margin for the keyword pass to
# decide alone. Tuned against the routing dataset in app/evaluation/datasets.
_DETERMINISTIC_MARGIN = 0.5


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    agent: str
    confidence: float
    reason: str
    method: str
    usage: Usage = field(default_factory=Usage)
    needs_clarification: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "agent": self.agent,
            "confidence": round(self.confidence, 3),
            "reason": self.reason,
            "method": self.method,
            "needs_clarification": self.needs_clarification,
        }


def _routing_prompt() -> str:
    lines = [
        "Route the user's question to exactly one function. Choose the function whose "
        "description covers the question; do not choose on the basis of a single shared "
        "word. If it is genuinely ambiguous or spans functions, choose 'general' and "
        "give a confidence below 0.5.",
        "",
        "Functions:",
    ]
    for agent in [*routable_agents(), AGENTS[FALLBACK_AGENT]]:
        lines.append(f"- {agent.name}: {agent.description}")
        for example in agent.examples[:2]:
            lines.append(f"    e.g. {example}")
    return "\n".join(lines)


class AgentRouter:
    def __init__(self, settings: Settings, model: ChatModel) -> None:
        self._settings = settings
        self._model = model

    async def route(self, question: str) -> RoutingDecision:
        scores = score_agents(question)
        best, best_score = max(scores.items(), key=lambda pair: pair[1])
        runner_up = sorted(scores.values(), reverse=True)[1] if len(scores) > 1 else 0.0

        if best_score >= _DETERMINISTIC_MARGIN and best_score - runner_up >= 0.2:
            decision = RoutingDecision(
                agent=best,
                confidence=best_score,
                reason=f"Question vocabulary is unambiguously {best}.",
                method="keyword",
            )
            logger.info("router.decided", **decision.as_dict())
            return decision

        completion = await self._model.complete(
            [
                Message(role="system", content=_routing_prompt()),
                Message(role="user", content=question),
            ],
            temperature=0.0,
            max_tokens=200,
            deployment=self._settings.cheap_chat_deployment,
            response_format=ROUTING_SCHEMA,
        )

        try:
            payload = json.loads(completion.content or "{}")
            agent = str(payload.get("agent", FALLBACK_AGENT))
            confidence = float(payload.get("confidence", 0.0))
            reason = str(payload.get("reason", ""))
        except (json.JSONDecodeError, TypeError, ValueError):
            # A malformed routing response is not a reason to fail the request; the
            # general agent can still answer, and the event is recorded.
            logger.warning("router.unparseable_response")
            agent, confidence, reason = FALLBACK_AGENT, 0.0, "router response was unparseable"

        if agent not in AGENTS:
            agent, confidence = FALLBACK_AGENT, 0.0

        needs_clarification = confidence < self._settings.routing_confidence_threshold
        decision = RoutingDecision(
            agent=FALLBACK_AGENT if needs_clarification else agent,
            confidence=confidence,
            reason=reason,
            method="model",
            usage=completion.usage,
            needs_clarification=needs_clarification,
        )
        logger.info("router.decided", **decision.as_dict())
        return decision
