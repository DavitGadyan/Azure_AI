"""Secret resolution.

Key Vault in Azure, the process environment locally, one interface either way. The
point of the seam is that nothing else in the codebase ever reads a secret from a
file, a constant or a config default — so "no credentials in code, prompts or
workflow configuration" is a property of the architecture rather than a rule people
have to remember.
"""

from __future__ import annotations

import os
from typing import Any, Protocol

from app.observability.logging import get_logger

logger = get_logger(__name__)


class SecretProvider(Protocol):
    async def get(self, name: str) -> str | None: ...

    async def close(self) -> None: ...


class EnvironmentSecretProvider:
    """Local mode. Reads the process environment; never logs a value."""

    async def get(self, name: str) -> str | None:
        return os.environ.get(name.replace("-", "_").upper())

    async def close(self) -> None:
        return None


class KeyVaultSecretProvider:
    def __init__(self, vault_uri: str, client: Any | None = None) -> None:
        self._vault_uri = vault_uri
        self._client = client
        self._cache: dict[str, str] = {}

    def _ensure_client(self) -> Any:
        if self._client is None:
            from azure.identity.aio import DefaultAzureCredential
            from azure.keyvault.secrets.aio import SecretClient

            self._client = SecretClient(
                vault_url=self._vault_uri, credential=DefaultAzureCredential()
            )
        return self._client

    async def get(self, name: str) -> str | None:
        if name in self._cache:
            return self._cache[name]
        try:
            secret = await self._ensure_client().get_secret(name)
        except Exception:
            logger.warning("secrets.not_found", name=name)
            return None
        value = str(secret.value)
        self._cache[name] = value
        return value

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
