"""Microsoft Graph tokens via the OAuth2 On-Behalf-Of flow.

Every Graph call this service makes is made *as the signed-in user*. That is a
deliberate architectural choice, not a convenience: Microsoft 365 then enforces the
user's existing permissions server-side, so the service cannot read a mailbox, site
or file the caller could not open themselves. The alternative — application
permissions plus our own filtering — puts the entire confidentiality guarantee in
code we would have to prove correct. See docs/architecture/adr/0002.

The confidential client authenticates with a federated managed-identity credential in
Azure (no secret material anywhere in the repo or the container) and with a
development secret only when ``APP_ENV=local``.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Protocol

from app.config import Settings

_LEEWAY_SECONDS = 120


class OboError(Exception):
    """The user's token could not be exchanged for a Graph token."""


class TokenExchange(Protocol):
    async def graph_token(self, user_token: str, scopes: list[str] | None = None) -> str: ...


@dataclass(frozen=True, slots=True)
class _CachedToken:
    value: str
    expires_at: float

    @property
    def usable(self) -> bool:
        return time.time() < self.expires_at - _LEEWAY_SECONDS


class MsalOboExchange:
    """On-Behalf-Of exchange backed by MSAL's confidential client."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._cache: dict[tuple[str, tuple[str, ...]], _CachedToken] = {}
        self._lock = asyncio.Lock()
        self._client: Any | None = None

    def _confidential_client(self) -> Any:
        if self._client is not None:
            return self._client

        import msal  # imported lazily so local mode never needs it

        credential: Any
        if self._settings.is_local:
            if not self._settings.api_client_secret:
                raise OboError("API_CLIENT_SECRET is required for on-behalf-of in local mode")
            credential = self._settings.api_client_secret
        else:
            # Federated identity credential: the managed identity's token is presented
            # as a client assertion, so no secret is stored or rotated by us.
            from azure.identity import ManagedIdentityCredential

            mi = ManagedIdentityCredential()

            def _assertion() -> str:
                token = mi.get_token("api://AzureADTokenExchange/.default")
                return str(token.token)

            credential = {"client_assertion": _assertion}

        self._client = msal.ConfidentialClientApplication(
            client_id=self._settings.api_client_id,
            authority=self._settings.authority,
            client_credential=credential,
        )
        return self._client

    async def graph_token(self, user_token: str, scopes: list[str] | None = None) -> str:
        wanted = tuple(sorted(scopes or self._settings.graph_scopes))
        # The user token is only ever used as a cache discriminator via its hash; the
        # token itself is never written to a log or a store.
        key = (str(hash(user_token)), wanted)

        cached = self._cache.get(key)
        if cached and cached.usable:
            return cached.value

        async with self._lock:
            cached = self._cache.get(key)
            if cached and cached.usable:
                return cached.value

            client = self._confidential_client()
            result = await asyncio.to_thread(
                client.acquire_token_on_behalf_of,
                user_assertion=user_token,
                scopes=list(wanted),
            )

        if "access_token" not in result:
            # A missing consent shows up here as invalid_grant / interaction_required;
            # surfacing the correlation id makes it diagnosable in the Entra sign-in logs.
            raise OboError(
                f"on-behalf-of exchange failed: {result.get('error')} "
                f"{result.get('error_description', '')[:200]} "
                f"correlation_id={result.get('correlation_id')}"
            )

        token = _CachedToken(
            value=str(result["access_token"]),
            expires_at=time.time() + float(result.get("expires_in", 3600)),
        )
        self._cache[key] = token
        return token.value


class LocalOboExchange:
    """Local mode: the fake Graph accepts the user token directly."""

    async def graph_token(self, user_token: str, scopes: list[str] | None = None) -> str:
        return user_token
