"""Test fixtures.

Everything runs against the local container: in-memory database, in-memory vector
index, fixture tenant, deterministic model. That is not a shortcut — it is the same
code path the deployed service takes, with the outermost adapters swapped, so a test
that proves permission isolation here proves it about the production logic too.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

os.environ.setdefault("APP_ENV", "local")

from app.auth.devtokens import mint_dev_token
from app.config import Settings
from app.deps import Services, build_services, prepare_local_data
from app.integrations.graph.fixtures import USERS
from app.main import create_app


@pytest.fixture
def settings() -> Settings:
    return Settings(
        app_env="local",
        database_url="sqlite+aiosqlite:///:memory:",
        local_index_path=":memory:",
        log_level="WARNING",
    )


@pytest_asyncio.fixture
async def services(settings: Settings) -> AsyncIterator[Services]:
    container = await build_services(settings)
    await prepare_local_data(container)
    try:
        yield container
    finally:
        await container.aclose()


@pytest_asyncio.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    # The lifespan is what builds the container and loads the fixture corpus.
    async with (
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http_client,
        app.router.lifespan_context(app),
    ):
        yield http_client


@pytest.fixture
def token_for(settings: Settings):
    def _mint(user_id: str) -> str:
        fixture = USERS[user_id]
        return mint_dev_token(
            settings,
            oid=fixture.user.id,
            upn=fixture.user.mail,
            name=fixture.user.display_name,
        )

    return _mint


@pytest.fixture
def auth_headers(token_for):
    def _headers(user_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token_for(user_id)}"}

    return _headers


@pytest_asyncio.fixture
async def principal_for(services: Services, token_for):
    async def _principal(user_id: str):
        principal = await services.validator.validate(token_for(user_id))
        return await services.groups.resolve(principal)

    return _principal
