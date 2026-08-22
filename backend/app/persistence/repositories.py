"""Data access, kept out of the API and orchestration layers.

Repositories exist here for one practical reason: the audit trail and the approval
record have rules — append-only, single decision, decision always attributed — and
those rules are easier to keep true in one place than at every call site.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models import (
    Approval,
    ApprovalStatus,
    AuditEvent,
    Conversation,
    MessageRecord,
    UsageRecord,
)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:16]}"


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def ensure(
        self, conversation_id: str | None, *, oid: str, upn: str, title: str
    ) -> Conversation:
        if conversation_id:
            existing = await self._session.get(Conversation, conversation_id)
            if existing:
                if existing.user_oid != oid:
                    raise PermissionError("conversation belongs to another user")
                return existing
        conversation = Conversation(
            id=conversation_id or new_id("conv"),
            user_oid=oid,
            user_upn=upn,
            title=title[:256],
        )
        self._session.add(conversation)
        await self._session.flush()
        return conversation

    async def add_message(
        self,
        conversation: Conversation,
        *,
        role: str,
        content: str,
        agent: str = "",
        citations: Sequence[dict[str, Any]] = (),
        guardrails: Sequence[dict[str, Any]] = (),
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cost_usd: float = 0.0,
        latency_ms: int = 0,
    ) -> MessageRecord:
        record = MessageRecord(
            id=new_id("msg"),
            conversation_id=conversation.id,
            role=role,
            content=content,
            agent=agent,
            citations=list(citations),
            guardrails=list(guardrails),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
        )
        self._session.add(record)
        await self._session.flush()
        return record

    async def history(self, conversation_id: str, *, limit: int = 20) -> list[MessageRecord]:
        result = await self._session.execute(
            select(MessageRecord)
            .where(MessageRecord.conversation_id == conversation_id)
            .order_by(MessageRecord.created_at)
            .limit(limit)
        )
        return list(result.scalars())

    async def list_for_user(self, oid: str, *, limit: int = 30) -> list[Conversation]:
        result = await self._session.execute(
            select(Conversation)
            .where(Conversation.user_oid == oid)
            .order_by(desc(Conversation.updated_at))
            .limit(limit)
        )
        return list(result.scalars())


class ApprovalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        conversation_id: str,
        requested_by_oid: str,
        requested_by_upn: str,
        agent: str,
        tool: str,
        action_summary: str,
        payload: dict[str, Any],
        preview: str,
        ttl_hours: int = 72,
    ) -> Approval:
        approval = Approval(
            id=new_id("apr"),
            conversation_id=conversation_id,
            requested_by_oid=requested_by_oid,
            requested_by_upn=requested_by_upn,
            agent=agent,
            tool=tool,
            action_summary=action_summary[:512],
            payload=payload,
            preview=preview,
            status=ApprovalStatus.PENDING,
            expires_at=datetime.now(UTC) + timedelta(hours=ttl_hours),
        )
        self._session.add(approval)
        await self._session.flush()
        return approval

    async def get(self, approval_id: str) -> Approval | None:
        return await self._session.get(Approval, approval_id)

    async def pending_for(self, oid: str, *, limit: int = 50) -> list[Approval]:
        result = await self._session.execute(
            select(Approval)
            .where(
                Approval.requested_by_oid == oid,
                Approval.status == ApprovalStatus.PENDING,
            )
            .order_by(desc(Approval.created_at))
            .limit(limit)
        )
        return list(result.scalars())

    async def decide(
        self,
        approval: Approval,
        *,
        status: ApprovalStatus,
        decided_by_oid: str,
        decided_by_upn: str,
        reason: str = "",
    ) -> Approval:
        if approval.status != ApprovalStatus.PENDING:
            raise ValueError(f"approval {approval.id} is already {approval.status}")
        approval.status = status
        approval.decided_by_oid = decided_by_oid
        approval.decided_by_upn = decided_by_upn
        approval.decision_reason = reason
        approval.decided_at = datetime.now(UTC)
        await self._session.flush()
        return approval

    async def mark_executed(self, approval: Approval, *, result: str, failed: bool = False) -> None:
        approval.status = ApprovalStatus.FAILED if failed else ApprovalStatus.EXECUTED
        approval.result = result[:2000]
        await self._session.flush()


class AuditRepository:
    """Append-only by construction: there is no update and no delete method."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        *,
        correlation_id: str,
        event: str,
        actor_oid: str = "",
        actor_upn: str = "",
        on_behalf_of_oid: str = "",
        agent: str = "",
        resource_ids: Sequence[str] = (),
        detail: dict[str, Any] | None = None,
    ) -> None:
        self._session.add(
            AuditEvent(
                correlation_id=correlation_id,
                event=event,
                actor_oid=actor_oid,
                actor_upn=actor_upn,
                on_behalf_of_oid=on_behalf_of_oid,
                agent=agent,
                resource_ids=list(resource_ids),
                detail=detail or {},
            )
        )
        await self._session.flush()

    async def recent(self, *, limit: int = 100, actor_oid: str | None = None) -> list[AuditEvent]:
        query = select(AuditEvent).order_by(desc(AuditEvent.created_at)).limit(limit)
        if actor_oid:
            query = query.where(AuditEvent.actor_oid == actor_oid)
        result = await self._session.execute(query)
        return list(result.scalars())


class UsageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        *,
        user_oid: str,
        department: str,
        agent: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
    ) -> None:
        self._session.add(
            UsageRecord(
                day=datetime.now(UTC).date().isoformat(),
                user_oid=user_oid,
                department=department,
                agent=agent,
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_usd=cost_usd,
            )
        )
        await self._session.flush()

    async def spent_today(self, user_oid: str) -> float:
        result = await self._session.execute(
            select(func.coalesce(func.sum(UsageRecord.cost_usd), 0.0)).where(
                UsageRecord.user_oid == user_oid,
                UsageRecord.day == datetime.now(UTC).date().isoformat(),
            )
        )
        return float(result.scalar_one())

    async def by_department(self, *, days: int = 30) -> list[dict[str, Any]]:
        since = (datetime.now(UTC) - timedelta(days=days)).date().isoformat()
        result = await self._session.execute(
            select(
                UsageRecord.department,
                func.sum(UsageRecord.cost_usd).label("cost_usd"),
                func.count(UsageRecord.id).label("calls"),
            )
            .where(UsageRecord.day >= since)
            .group_by(UsageRecord.department)
        )
        return [
            {
                "department": row.department or "unassigned",
                "cost_usd": float(row.cost_usd),
                "calls": int(row.calls),
            }
            for row in result
        ]

    async def by_agent(self, *, days: int = 30) -> list[dict[str, Any]]:
        since = (datetime.now(UTC) - timedelta(days=days)).date().isoformat()
        result = await self._session.execute(
            select(
                UsageRecord.agent,
                func.sum(UsageRecord.cost_usd).label("cost_usd"),
                func.sum(UsageRecord.prompt_tokens + UsageRecord.completion_tokens).label("tokens"),
                func.count(UsageRecord.id).label("calls"),
            )
            .where(UsageRecord.day >= since)
            .group_by(UsageRecord.agent)
        )
        return [
            {
                "agent": row.agent or "unrouted",
                "cost_usd": float(row.cost_usd),
                "tokens": int(row.tokens or 0),
                "calls": int(row.calls),
            }
            for row in result
        ]
