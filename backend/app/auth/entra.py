"""Entra ID access-token validation.

Deliberately does the whole job rather than trusting a gateway:

* JWKS fetched from the tenant's discovery endpoint and cached, with a forced
  refresh when an unknown ``kid`` appears so key rotation is not an outage;
* signature, ``exp``/``nbf``, ``aud``, ``iss`` and ``tid`` all verified;
* the delegated scope is required, so an application-only token (which carries no
  user and therefore no permission context) cannot reach a user route.

Locally, ``LocalTokenValidator`` accepts a signed development token minted by
``app.auth.devtokens`` so the full request path — including the principal, the ACL
filter and the audit trail — can be exercised without a tenant.
"""

from __future__ import annotations

import time
from typing import Any, Protocol

import httpx
from jose import jwt
from jose.exceptions import JWTError

from app.auth.principal import CallerPrincipal, PrincipalError
from app.config import Settings


class TokenValidator(Protocol):
    async def validate(self, token: str) -> CallerPrincipal: ...


def _principal_from_claims(claims: dict[str, Any], token: str) -> CallerPrincipal:
    oid = claims.get("oid") or claims.get("sub")
    if not oid:
        raise PrincipalError("token carries no object id")
    scopes = frozenset(str(claims.get("scp", "")).split()) - {""}
    roles = frozenset(claims.get("roles", []) or [])
    return CallerPrincipal(
        oid=str(oid),
        upn=str(claims.get("preferred_username") or claims.get("upn") or ""),
        display_name=str(claims.get("name") or ""),
        tenant_id=str(claims.get("tid") or ""),
        scopes=scopes,
        roles=roles,
        # Group claims in the token are truncated above ~200 groups, so membership is
        # resolved through Graph instead. See app.auth.groups.
        group_ids=frozenset(),
        raw_token=token,
    )


class EntraTokenValidator:
    """Validates real Entra ID v2.0 access tokens."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self._settings = settings
        self._client = client
        self._jwks: dict[str, Any] | None = None
        self._fetched_at = 0.0

    async def _keys(self, *, force: bool = False) -> dict[str, Any]:
        age = time.monotonic() - self._fetched_at
        if force or self._jwks is None or age > self._settings.jwks_cache_seconds:
            response = await self._client.get(self._settings.jwks_uri, timeout=10.0)
            response.raise_for_status()
            self._jwks = response.json()
            self._fetched_at = time.monotonic()
        assert self._jwks is not None
        return self._jwks

    async def _key_for(self, kid: str) -> dict[str, Any]:
        for force in (False, True):
            jwks = await self._keys(force=force)
            for key in jwks.get("keys", []):
                if key.get("kid") == kid:
                    return dict(key)
        raise PrincipalError("signing key not found for token")

    async def validate(self, token: str) -> CallerPrincipal:
        try:
            header = jwt.get_unverified_header(token)
        except JWTError as exc:
            raise PrincipalError("malformed token") from exc

        kid = header.get("kid")
        if not kid:
            raise PrincipalError("token header carries no key id")
        key = await self._key_for(str(kid))

        # The token may be addressed either by the API's application id URI or by its
        # client id, depending on how the client requested the scope. Both are this
        # API; anything else is not, so each is tried explicitly rather than skipping
        # audience validation.
        claims: dict[str, Any] | None = None
        last_error: JWTError | None = None
        for audience in (self._settings.api_audience, self._settings.api_client_id):
            try:
                claims = jwt.decode(
                    token,
                    key,
                    algorithms=["RS256"],
                    audience=audience,
                    options={"verify_aud": True, "verify_signature": True},
                )
                break
            except JWTError as exc:
                last_error = exc
        if claims is None:
            raise PrincipalError(f"token rejected: {last_error}")

        if claims.get("iss") not in self._settings.issuers:
            raise PrincipalError("token issued by an unexpected authority")
        if claims.get("tid") != self._settings.tenant_id:
            raise PrincipalError("token issued for a different tenant")

        principal = _principal_from_claims(claims, token)
        if self._settings.required_scope not in principal.scopes:
            # An app-only token has roles but no scp; rejecting it here is what keeps
            # a daemon identity from reading user data through a user route.
            raise PrincipalError(f"delegated scope '{self._settings.required_scope}' is required")
        return principal
