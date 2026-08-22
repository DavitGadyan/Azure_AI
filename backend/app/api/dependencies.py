"""FastAPI dependencies: the container, the caller, and the correlation id."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from app.auth.principal import CallerPrincipal, PrincipalError
from app.deps import Services
from app.observability.logging import correlation_id, get_logger, principal_oid

logger = get_logger(__name__)


def get_services(request: Request) -> Services:
    services = getattr(request.app.state, "services", None)
    if services is None:  # pragma: no cover - only if startup failed
        raise HTTPException(status_code=503, detail="service is starting")
    return services  # type: ignore[no-any-return]


ServicesDep = Annotated[Services, Depends(get_services)]


async def get_principal(
    services: ServicesDep,
    authorization: Annotated[str | None, Header()] = None,
) -> CallerPrincipal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="a bearer token is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization.split(" ", 1)[1].strip()
    try:
        principal = await services.validator.validate(token)
        # Group membership comes from Graph, not from the token. See app.auth.groups.
        principal = await services.groups.resolve(principal)
    except PrincipalError as exc:
        logger.info("auth.rejected", reason=str(exc))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    principal_oid.set(principal.oid)
    return principal


PrincipalDep = Annotated[CallerPrincipal, Depends(get_principal)]


def get_correlation_id() -> str:
    return correlation_id.get()


CorrelationDep = Annotated[str, Depends(get_correlation_id)]
