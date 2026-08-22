"""The human review queue.

Small surface on purpose: list what is waiting, look at one, approve it, reject it.
Approval is a POST that executes; there is no separate "execute" endpoint, because
splitting the two would create a state where something is approved but not done and
nobody owns it.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.dependencies import CorrelationDep, PrincipalDep, ServicesDep
from app.api.schemas import ApprovalModel, DecisionRequest
from app.observability.logging import get_logger

router = APIRouter(prefix="/review", tags=["human review"])
logger = get_logger(__name__)


@router.get("/pending", response_model=list[ApprovalModel])
async def pending(principal: PrincipalDep, services: ServicesDep) -> list[ApprovalModel]:
    return [ApprovalModel(**a) for a in await services.approvals.pending(principal)]


@router.get("/{approval_id}", response_model=ApprovalModel)
async def get_approval(
    approval_id: str, principal: PrincipalDep, services: ServicesDep
) -> ApprovalModel:
    approval = await services.approvals.get(principal, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="approval not found")
    return ApprovalModel(**approval)


@router.post("/{approval_id}/approve", response_model=ApprovalModel)
async def approve(
    approval_id: str,
    payload: DecisionRequest,
    principal: PrincipalDep,
    services: ServicesDep,
    correlation_id: CorrelationDep,
) -> ApprovalModel:
    try:
        approval = await services.approvals.approve_and_execute(
            principal, approval_id, reason=payload.reason, correlation_id=correlation_id
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="approval not found") from exc
    except ValueError as exc:
        # Already decided. A 409 rather than a 400: the request was well formed, the
        # state was not what the caller assumed.
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("review.execution_failed", approval_id=approval_id)
        raise HTTPException(
            status_code=502, detail="the approved action could not be carried out"
        ) from exc
    return ApprovalModel(**approval)


@router.post("/{approval_id}/reject", response_model=ApprovalModel)
async def reject(
    approval_id: str,
    payload: DecisionRequest,
    principal: PrincipalDep,
    services: ServicesDep,
    correlation_id: CorrelationDep,
) -> ApprovalModel:
    try:
        approval = await services.approvals.reject(
            principal, approval_id, reason=payload.reason, correlation_id=correlation_id
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="approval not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApprovalModel(**approval)
