"""Operational visibility: usage, cost, audit and the agent catalogue.

This is what makes the system operable by someone who did not build it. The audit
endpoint is deliberately restricted — it shows the caller their own trail unless they
hold the auditor role, because an access log is itself sensitive.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.agents.registry import AGENTS
from app.api.dependencies import PrincipalDep, ServicesDep
from app.api.schemas import AgentModel, AuditEventModel, UsageSummary
from app.persistence.db import session_scope
from app.persistence.repositories import AuditRepository, UsageRepository

router = APIRouter(prefix="/insights", tags=["insights"])

AUDITOR_ROLE = "Audit.Read"


@router.get("/agents", response_model=list[AgentModel])
async def list_agents() -> list[AgentModel]:
    """The agent catalogue, so the frontend never hard-codes the routing options."""
    return [
        AgentModel(
            name=a.name,
            label=a.label,
            description=a.description,
            tools=a.tools,
            examples=a.examples,
        )
        for a in AGENTS.values()
    ]


@router.get("/usage", response_model=UsageSummary)
async def usage(
    principal: PrincipalDep,
    services: ServicesDep,
    days: int = Query(default=30, ge=1, le=365),
) -> UsageSummary:
    async with session_scope(services.sessions) as session:
        repository = UsageRepository(session)
        return UsageSummary(
            by_agent=await repository.by_agent(days=days),
            by_department=await repository.by_department(days=days),
            spent_today_usd=round(await repository.spent_today(principal.oid), 6),
            daily_limit_usd=services.settings.daily_user_cost_usd,
        )


@router.get("/audit", response_model=list[AuditEventModel])
async def audit(
    principal: PrincipalDep,
    services: ServicesDep,
    limit: int = Query(default=50, ge=1, le=500),
    all_users: bool = Query(default=False),
) -> list[AuditEventModel]:
    if all_users and not principal.has_role(AUDITOR_ROLE):
        raise HTTPException(
            status_code=403,
            detail=f"the {AUDITOR_ROLE} application role is required to read others' audit trail",
        )
    async with session_scope(services.sessions) as session:
        events = await AuditRepository(session).recent(
            limit=limit, actor_oid=None if all_users else principal.oid
        )
        return [
            AuditEventModel(
                correlation_id=e.correlation_id,
                event=e.event,
                actor_upn=e.actor_upn,
                agent=e.agent,
                resource_ids=e.resource_ids,
                detail=e.detail,
                created_at=e.created_at,
            )
            for e in events
        ]
