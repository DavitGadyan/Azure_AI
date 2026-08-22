"""Liveness and readiness.

Kept apart because they answer different questions and Container Apps uses them
differently: liveness decides whether to restart the container, readiness decides
whether to send it traffic. A readiness probe that checks the database means a
deployment with a broken connection string never receives a request.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app import __version__
from app.api.dependencies import ServicesDep
from app.api.schemas import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/healthz", response_model=HealthResponse)
async def healthz(services: ServicesDep) -> HealthResponse:
    return HealthResponse(status="ok", app_env=services.settings.app_env, version=__version__)


@router.get("/readyz", response_model=ReadinessResponse)
async def readyz(services: ServicesDep, response: Response) -> ReadinessResponse:
    checks: dict[str, str] = {}

    try:
        async with services.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {type(exc).__name__}"

    try:
        count = await services.index.count()
        checks["index"] = "ok" if count else "empty"
    except Exception as exc:
        checks["index"] = f"error: {type(exc).__name__}"

    ready = all(value == "ok" for value in checks.values())
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="ready" if ready else "not ready", checks=checks)
