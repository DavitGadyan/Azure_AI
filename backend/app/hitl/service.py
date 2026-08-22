"""Human review of everything the assistant would change.

The rule this implements, from the Terms of Reference: *AI components must not write
to systems of record without appropriate human review and approval.*

Three properties make the review real rather than decorative:

* the reviewer sees the exact rendered artefact — the email as it would arrive, the
  invitation as it would appear — not a paraphrase of it;
* a decision can be made once. A second approval on the same record is refused, so a
  replayed request cannot send the same mail twice;
* execution runs in the *approver's* delegated context and the audit record names
  both the person who asked and the person who authorised. When someone later asks
  "who sent this", there is one answer and it is a person.
"""

from __future__ import annotations

from typing import Any

from app.agents.tools.base import ProposedWrite
from app.auth.principal import CallerPrincipal
from app.integrations.graph.protocol import DraftMail, GraphClient
from app.observability.logging import get_logger
from app.persistence.db import session_scope
from app.persistence.models import Approval, ApprovalStatus, as_utc_iso
from app.persistence.repositories import ApprovalRepository, AuditRepository

logger = get_logger(__name__)


def approval_payload(approval: Approval) -> dict[str, Any]:
    return {
        "id": approval.id,
        "conversation_id": approval.conversation_id,
        "agent": approval.agent,
        "tool": approval.tool,
        "summary": approval.action_summary,
        "preview": approval.preview,
        "status": str(approval.status),
        "requested_by": approval.requested_by_upn,
        "created_at": as_utc_iso(approval.created_at),
        "expires_at": as_utc_iso(approval.expires_at),
        "decided_by": approval.decided_by_upn,
        "decision_reason": approval.decision_reason,
        "result": approval.result,
    }


class ApprovalService:
    def __init__(self, session_factory: Any, graph: GraphClient) -> None:
        self._sessions = session_factory
        self._graph = graph

    async def request(
        self,
        *,
        principal: CallerPrincipal,
        conversation_id: str,
        correlation_id: str,
        agent: str,
        proposal: ProposedWrite,
    ) -> dict[str, Any]:
        async with session_scope(self._sessions) as session:
            approval = await ApprovalRepository(session).create(
                conversation_id=conversation_id,
                requested_by_oid=principal.oid,
                requested_by_upn=principal.upn,
                agent=agent,
                tool=proposal.tool,
                action_summary=proposal.summary,
                payload=proposal.payload,
                preview=proposal.preview,
            )
            await AuditRepository(session).record(
                correlation_id=correlation_id,
                event="approval.requested",
                actor_oid=principal.oid,
                actor_upn=principal.upn,
                agent=agent,
                resource_ids=[approval.id],
                detail={"tool": proposal.tool, "summary": proposal.summary},
            )
            logger.info("approval.requested", approval_id=approval.id, tool=proposal.tool)
            return approval_payload(approval)

    async def pending(self, principal: CallerPrincipal) -> list[dict[str, Any]]:
        async with session_scope(self._sessions) as session:
            approvals = await ApprovalRepository(session).pending_for(principal.oid)
            return [approval_payload(a) for a in approvals]

    async def get(self, principal: CallerPrincipal, approval_id: str) -> dict[str, Any] | None:
        async with session_scope(self._sessions) as session:
            approval = await ApprovalRepository(session).get(approval_id)
            if approval is None or approval.requested_by_oid != principal.oid:
                # Same response for "does not exist" and "not yours": whether a
                # colleague has a pending approval is not the caller's business.
                return None
            return approval_payload(approval)

    async def reject(
        self, principal: CallerPrincipal, approval_id: str, *, reason: str, correlation_id: str
    ) -> dict[str, Any]:
        async with session_scope(self._sessions) as session:
            repository = ApprovalRepository(session)
            approval = await self._load_for_decision(repository, principal, approval_id)
            await repository.decide(
                approval,
                status=ApprovalStatus.REJECTED,
                decided_by_oid=principal.oid,
                decided_by_upn=principal.upn,
                reason=reason,
            )
            await AuditRepository(session).record(
                correlation_id=correlation_id,
                event="approval.rejected",
                actor_oid=principal.oid,
                actor_upn=principal.upn,
                on_behalf_of_oid=approval.requested_by_oid,
                agent=approval.agent,
                resource_ids=[approval.id],
                detail={"reason": reason},
            )
            logger.info("approval.rejected", approval_id=approval_id)
            return approval_payload(approval)

    async def approve_and_execute(
        self, principal: CallerPrincipal, approval_id: str, *, reason: str, correlation_id: str
    ) -> dict[str, Any]:
        async with session_scope(self._sessions) as session:
            repository = ApprovalRepository(session)
            audit = AuditRepository(session)
            approval = await self._load_for_decision(repository, principal, approval_id)

            await repository.decide(
                approval,
                status=ApprovalStatus.APPROVED,
                decided_by_oid=principal.oid,
                decided_by_upn=principal.upn,
                reason=reason,
            )
            await audit.record(
                correlation_id=correlation_id,
                event="approval.approved",
                actor_oid=principal.oid,
                actor_upn=principal.upn,
                on_behalf_of_oid=approval.requested_by_oid,
                agent=approval.agent,
                resource_ids=[approval.id],
                detail={"tool": approval.tool, "summary": approval.action_summary},
            )

            try:
                result = await self._execute(principal, approval)
            except Exception as exc:
                await repository.mark_executed(approval, result=str(exc), failed=True)
                await audit.record(
                    correlation_id=correlation_id,
                    event="approval.execution_failed",
                    actor_oid=principal.oid,
                    actor_upn=principal.upn,
                    resource_ids=[approval.id],
                    detail={"error": type(exc).__name__},
                )
                logger.error("approval.execution_failed", approval_id=approval_id)
                raise

            await repository.mark_executed(approval, result=result)
            await audit.record(
                correlation_id=correlation_id,
                event="approval.executed",
                actor_oid=principal.oid,
                actor_upn=principal.upn,
                on_behalf_of_oid=approval.requested_by_oid,
                agent=approval.agent,
                resource_ids=[approval.id],
                detail={"tool": approval.tool, "result": result},
            )
            logger.info("approval.executed", approval_id=approval_id, tool=approval.tool)
            return approval_payload(approval)

    @staticmethod
    async def _load_for_decision(
        repository: ApprovalRepository, principal: CallerPrincipal, approval_id: str
    ) -> Approval:
        approval = await repository.get(approval_id)
        if approval is None or approval.requested_by_oid != principal.oid:
            raise LookupError(f"no pending approval {approval_id} for this user")
        if approval.status != ApprovalStatus.PENDING:
            raise ValueError(f"approval {approval_id} was already {approval.status}")
        return approval

    async def _execute(self, principal: CallerPrincipal, approval: Approval) -> str:
        """Perform the approved action, as the approver."""
        payload = dict(approval.payload)

        def strings(key: str) -> list[str]:
            value = payload.get(key)
            return [str(item) for item in value] if isinstance(value, list) else []

        if approval.tool == "draft_email":
            return await self._graph.send_mail(
                principal.raw_token,
                DraftMail(
                    to=strings("to"),
                    cc=strings("cc"),
                    subject=str(payload.get("subject", "")),
                    body=str(payload.get("body", "")),
                ),
            )
        if approval.tool == "draft_meeting":
            from datetime import datetime

            return await self._graph.create_event(
                principal.raw_token,
                subject=str(payload.get("subject", "")),
                start=datetime.fromisoformat(str(payload.get("start"))),
                end=datetime.fromisoformat(str(payload.get("end"))),
                attendees=strings("attendees"),
                body=str(payload.get("body", "")),
            )
        raise ValueError(f"no executor registered for tool {approval.tool}")
