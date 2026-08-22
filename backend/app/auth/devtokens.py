"""Development tokens for local mode.

Same shape as an Entra ID access token — same claims, same validation path, same
principal — but signed with a local HMAC key that only exists when
``APP_ENV=local``. This keeps the authenticated request path honest in tests and
demos instead of bypassing authentication with a header.
"""

from __future__ import annotations

import time
from typing import Any

from jose import jwt
from jose.exceptions import JWTError

from app.auth.principal import CallerPrincipal, PrincipalError
from app.config import Settings

DEV_SIGNING_KEY = "local-development-only-not-a-secret"
DEV_ALGORITHM = "HS256"


def mint_dev_token(
    settings: Settings,
    *,
    oid: str,
    upn: str,
    name: str,
    scopes: str | None = None,
    roles: list[str] | None = None,
    lifetime_seconds: int = 3600,
) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "oid": oid,
        "preferred_username": upn,
        "name": name,
        "tid": settings.tenant_id,
        "aud": settings.api_audience,
        "iss": settings.issuers[0],
        "scp": scopes or settings.required_scope,
        "roles": roles or [],
        "iat": now,
        "nbf": now,
        "exp": now + lifetime_seconds,
    }
    return jwt.encode(claims, DEV_SIGNING_KEY, algorithm=DEV_ALGORITHM)


class LocalTokenValidator:
    """Validates development tokens. Refuses to run outside local mode."""

    def __init__(self, settings: Settings) -> None:
        if not settings.is_local:
            raise RuntimeError("LocalTokenValidator must never be used outside APP_ENV=local")
        self._settings = settings

    async def validate(self, token: str) -> CallerPrincipal:
        from app.auth.entra import _principal_from_claims

        try:
            claims = jwt.decode(
                token,
                DEV_SIGNING_KEY,
                algorithms=[DEV_ALGORITHM],
                audience=self._settings.api_audience,
            )
        except JWTError as exc:
            raise PrincipalError(f"development token rejected: {exc}") from exc

        principal = _principal_from_claims(claims, token)
        if self._settings.required_scope not in principal.scopes:
            raise PrincipalError(f"delegated scope '{self._settings.required_scope}' is required")
        return principal
