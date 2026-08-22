"""Token validation and the on-behalf-of exchange."""

from __future__ import annotations

import time

import httpx
import pytest
from jose import jwt

from app.auth.devtokens import DEV_ALGORITHM, DEV_SIGNING_KEY, LocalTokenValidator, mint_dev_token
from app.auth.entra import EntraTokenValidator
from app.auth.obo import LocalOboExchange, MsalOboExchange, OboError
from app.auth.principal import PrincipalError
from app.config import Settings


def _claims(settings: Settings, **overrides: object) -> dict[str, object]:
    now = int(time.time())
    claims: dict[str, object] = {
        "oid": "u-amina",
        "preferred_username": "a.wanjiru@example-institute.org",
        "name": "Amina Wanjiru",
        "tid": settings.tenant_id,
        "aud": settings.api_audience,
        "iss": settings.issuers[0],
        "scp": settings.required_scope,
        "iat": now,
        "nbf": now,
        "exp": now + 600,
    }
    claims.update(overrides)
    return claims


async def test_a_valid_development_token_produces_a_principal(settings):
    validator = LocalTokenValidator(settings)
    token = mint_dev_token(settings, oid="u-amina", upn="a@b.c", name="Amina")

    principal = await validator.validate(token)

    assert principal.oid == "u-amina"
    assert principal.tenant_id == settings.tenant_id
    assert settings.required_scope in principal.scopes


async def test_a_token_without_the_delegated_scope_is_refused(settings):
    """An application-only token has roles but no scp. It must not reach a user route."""
    validator = LocalTokenValidator(settings)
    token = jwt.encode(_claims(settings, scp=""), DEV_SIGNING_KEY, algorithm=DEV_ALGORITHM)

    with pytest.raises(PrincipalError, match="delegated scope"):
        await validator.validate(token)


async def test_an_expired_token_is_refused(settings):
    validator = LocalTokenValidator(settings)
    token = jwt.encode(
        _claims(settings, exp=int(time.time()) - 60), DEV_SIGNING_KEY, algorithm=DEV_ALGORITHM
    )

    with pytest.raises(PrincipalError):
        await validator.validate(token)


async def test_a_token_for_another_audience_is_refused(settings):
    validator = LocalTokenValidator(settings)
    token = jwt.encode(
        _claims(settings, aud="api://something-else"), DEV_SIGNING_KEY, algorithm=DEV_ALGORITHM
    )

    with pytest.raises(PrincipalError):
        await validator.validate(token)


def test_the_local_validator_refuses_to_run_outside_local_mode():
    """The development signing key must never be a valid path in a deployed service."""
    azure = Settings(
        app_env="azure",
        azure_openai_endpoint="https://example.openai.azure.com",
        search_endpoint="https://example.search.windows.net",
        key_vault_uri="https://example.vault.azure.net",
    )

    with pytest.raises(RuntimeError, match="never be used outside"):
        LocalTokenValidator(azure)


async def test_entra_validator_rejects_a_token_from_another_tenant(settings, monkeypatch):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"keys": []}))
    async with httpx.AsyncClient(transport=transport) as client:
        validator = EntraTokenValidator(settings, client)

        async def fake_key(_kid: str) -> dict[str, object]:
            return {"kid": "test"}

        monkeypatch.setattr(validator, "_key_for", fake_key)
        monkeypatch.setattr(
            "app.auth.entra.jwt.decode",
            lambda *_args, **_kwargs: _claims(settings, tid="another-tenant"),
        )
        monkeypatch.setattr(
            "app.auth.entra.jwt.get_unverified_header", lambda _token: {"kid": "test"}
        )

        with pytest.raises(PrincipalError, match="different tenant"):
            await validator.validate("token")


async def test_entra_validator_refuses_a_token_with_no_key_id(settings):
    async with httpx.AsyncClient() as client:
        validator = EntraTokenValidator(settings, client)
        unsigned = jwt.encode(_claims(settings), "k", algorithm="HS256")
        with pytest.raises(PrincipalError):
            await validator.validate(unsigned)


async def test_the_obo_exchange_surfaces_a_consent_failure(settings, monkeypatch):
    """A missing consent must be diagnosable, not a generic 500."""
    exchange = MsalOboExchange(settings)

    class FakeClient:
        @staticmethod
        def acquire_token_on_behalf_of(**_kwargs: object) -> dict[str, str]:
            return {
                "error": "invalid_grant",
                "error_description": "AADSTS65001: consent required",
                "correlation_id": "abc-123",
            }

    monkeypatch.setattr(exchange, "_confidential_client", lambda: FakeClient())

    with pytest.raises(OboError, match="invalid_grant"):
        await exchange.graph_token("user-token")


async def test_the_local_exchange_passes_the_token_through(settings):
    assert await LocalOboExchange().graph_token("abc") == "abc"


async def test_group_membership_comes_from_graph_not_the_token(services, token_for):
    """Token group claims are truncated above ~200 groups, so they are never trusted."""
    principal = await services.validator.validate(token_for("u-daniel"))
    assert principal.group_ids == frozenset()

    resolved = await services.groups.resolve(principal)
    assert "grp-hr" in resolved.group_ids
