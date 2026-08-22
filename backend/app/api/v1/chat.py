"""Chat: streaming and non-streaming.

Both call the same orchestrator. The streaming endpoint exists because a permission-
aware retrieval plus a tool loop takes a few seconds, and a user watching a spinner
assumes it has hung; the non-streaming one exists because scripts, tests and the
evaluation harness should not have to parse an event stream.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from app.api.dependencies import CorrelationDep, PrincipalDep, ServicesDep
from app.api.schemas import (
    ChatRequest,
    ChatResponse,
    CitationModel,
    ConversationSummary,
    MessageModel,
)
from app.auth.principal import CallerPrincipal
from app.deps import Services
from app.llm.protocol import Message
from app.observability.logging import get_logger
from app.observability.telemetry import span
from app.orchestration.orchestrator import RunOutcome
from app.persistence.db import session_scope
from app.persistence.repositories import (
    AuditRepository,
    ConversationRepository,
    UsageRepository,
)

router = APIRouter(prefix="/chat", tags=["chat"])
logger = get_logger(__name__)


async def _history(services: Services, conversation_id: str | None) -> list[Message]:
    if not conversation_id:
        return []
    async with session_scope(services.sessions) as session:
        records = await ConversationRepository(session).history(conversation_id, limit=10)
    return [
        Message(role="user" if r.role == "user" else "assistant", content=r.content)
        for r in records
        if r.role in {"user", "assistant"}
    ]


async def _persist(
    services: Services,
    *,
    principal: CallerPrincipal,
    correlation_id: str,
    question: str,
    conversation_id: str | None,
    outcome: RunOutcome,
) -> tuple[str, str]:
    async with session_scope(services.sessions) as session:
        conversations = ConversationRepository(session)
        conversation = await conversations.ensure(
            conversation_id, oid=principal.oid, upn=principal.upn, title=question[:120]
        )
        await conversations.add_message(conversation, role="user", content=question)
        record = await conversations.add_message(
            conversation,
            role="assistant",
            content=outcome.answer,
            agent=outcome.agent,
            citations=outcome.citations,
            guardrails=outcome.guardrails,
            prompt_tokens=outcome.usage.prompt_tokens,
            completion_tokens=outcome.usage.completion_tokens,
            cost_usd=outcome.cost_usd,
            latency_ms=outcome.latency_ms,
        )
        await UsageRepository(session).record(
            user_oid=principal.oid,
            department="",
            agent=outcome.agent,
            model=services.settings.chat_deployment,
            prompt_tokens=outcome.usage.prompt_tokens,
            completion_tokens=outcome.usage.completion_tokens,
            cost_usd=outcome.cost_usd,
        )
        # The audit trail records which documents were reached, not what they said.
        await AuditRepository(session).record(
            correlation_id=correlation_id,
            event="chat.answered",
            actor_oid=principal.oid,
            actor_upn=principal.upn,
            agent=outcome.agent,
            resource_ids=sorted(set(outcome.resources)),
            detail={
                "stopped_reason": outcome.stopped_reason,
                "citations": len(outcome.citations),
                "guardrails": [g.get("guardrail") for g in outcome.guardrails],
                "cost_usd": round(outcome.cost_usd, 6),
                "latency_ms": outcome.latency_ms,
            },
        )
        return conversation.id, record.id


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    principal: PrincipalDep,
    services: ServicesDep,
    correlation_id: CorrelationDep,
) -> ChatResponse:
    outcome: RunOutcome | None = None
    with span("chat.run", user_oid=principal.oid):
        async for _event, finished in services.orchestrator.run(
            principal=principal,
            question=payload.message,
            conversation_id=payload.conversation_id or "",
            correlation_id=correlation_id,
            history=await _history(services, payload.conversation_id),
        ):
            if finished is not None:
                outcome = finished

    if outcome is None:  # pragma: no cover - the loop always yields an outcome
        raise HTTPException(status_code=500, detail="the run produced no result")

    conversation_id, message_id = await _persist(
        services,
        principal=principal,
        correlation_id=correlation_id,
        question=payload.message,
        conversation_id=payload.conversation_id,
        outcome=outcome,
    )
    return ChatResponse(
        conversation_id=conversation_id,
        message_id=message_id,
        answer=outcome.answer,
        agent=outcome.agent,
        citations=[CitationModel(**c) for c in outcome.citations],
        guardrails=outcome.guardrails,
        approval_id=outcome.approval_id,
        stopped_reason=outcome.stopped_reason,
        prompt_tokens=outcome.usage.prompt_tokens,
        completion_tokens=outcome.usage.completion_tokens,
        cost_usd=round(outcome.cost_usd, 6),
        latency_ms=outcome.latency_ms,
    )


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    principal: PrincipalDep,
    services: ServicesDep,
    correlation_id: CorrelationDep,
) -> EventSourceResponse:
    history = await _history(services, payload.conversation_id)

    async def event_source() -> Any:
        outcome: RunOutcome | None = None
        async for event, finished in services.orchestrator.run(
            principal=principal,
            question=payload.message,
            conversation_id=payload.conversation_id or "",
            correlation_id=correlation_id,
            history=history,
        ):
            if finished is not None:
                outcome = finished
            yield event.sse()

        if outcome is not None:
            conversation_id, message_id = await _persist(
                services,
                principal=principal,
                correlation_id=correlation_id,
                question=payload.message,
                conversation_id=payload.conversation_id,
                outcome=outcome,
            )
            # Sent last so the client can attach the reply to a conversation it can
            # reload — the id does not exist until persistence has happened.
            yield {
                "event": "persisted",
                "data": (f'{{"conversation_id":"{conversation_id}","message_id":"{message_id}"}}'),
            }

    return EventSourceResponse(event_source())


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    principal: PrincipalDep, services: ServicesDep
) -> list[ConversationSummary]:
    async with session_scope(services.sessions) as session:
        conversations = await ConversationRepository(session).list_for_user(principal.oid)
        return [
            ConversationSummary(id=c.id, title=c.title, updated_at=c.updated_at)
            for c in conversations
        ]


@router.get("/conversations/{conversation_id}", response_model=list[MessageModel])
async def get_conversation(
    conversation_id: str, principal: PrincipalDep, services: ServicesDep
) -> list[MessageModel]:
    async with session_scope(services.sessions) as session:
        repository = ConversationRepository(session)
        try:
            conversation = await repository.ensure(
                conversation_id, oid=principal.oid, upn=principal.upn, title=""
            )
        except PermissionError as exc:
            raise HTTPException(status_code=404, detail="conversation not found") from exc
        records = await repository.history(conversation.id, limit=200)
        return [
            MessageModel(
                id=r.id,
                role=r.role,
                content=r.content,
                agent=r.agent,
                citations=r.citations,
                created_at=r.created_at,
            )
            for r in records
        ]
