"""Application factory.

Startup order matters and is explicit here: logging first so failures after it are
legible, then telemetry, then the container, then — locally — the fixture corpus.
Shutdown reverses it, closing the HTTP client, the index and the database pool so a
rolling deployment does not leave sockets open.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.middleware import RequestContextMiddleware
from app.api.v1 import chat, dev, health, insights, review
from app.config import Settings, get_settings
from app.deps import build_services, prepare_local_data
from app.observability.logging import configure_logging, get_logger
from app.observability.telemetry import configure_telemetry

logger = get_logger(__name__)

DESCRIPTION = """
Multi-agent corporate assistant over Microsoft 365 and Azure OpenAI.

Every answer is retrieved in the signed-in user's own permission context, cited to a
document they can open, and checked for grounding before it is returned. Nothing is
written to a system of record without a person approving the specific action.
""".strip()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_output=not settings.is_local)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info("startup.begin", app_env=settings.app_env, version=__version__)
        services = await build_services(settings)
        app.state.services = services
        if settings.is_local:
            await prepare_local_data(services)
        logger.info("startup.complete", app_env=settings.app_env)
        try:
            yield
        finally:
            await services.aclose()
            logger.info("shutdown.complete")

    app = FastAPI(
        title="ILRI Corporate AI",
        description=DESCRIPTION,
        version=__version__,
        root_path=settings.api_root_path,
        lifespan=lifespan,
    )

    configure_telemetry(settings, app)

    app.add_middleware(RequestContextMiddleware)
    # In local mode any localhost port is allowed, because a developer whose port
    # 3000 is taken should not have to debug CORS to find that out. In Azure the
    # origin list is explicit and the regex is not applied.
    cors: dict[str, object] = {
        "allow_origins": settings.cors_origins,
        "allow_credentials": True,
        "allow_methods": ["GET", "POST"],
        "allow_headers": ["Authorization", "Content-Type", "x-correlation-id"],
        "expose_headers": ["x-correlation-id"],
    }
    if settings.is_local:
        cors["allow_origin_regex"] = r"http://(localhost|127\.0\.0\.1):\d+"
    app.add_middleware(CORSMiddleware, **cors)  # type: ignore[arg-type]

    app.include_router(health.router)
    app.include_router(chat.router, prefix="/v1")
    app.include_router(review.router, prefix="/v1")
    app.include_router(insights.router, prefix="/v1")
    if settings.is_local:
        # Development token minting exists only in local mode. See app/api/v1/dev.py.
        app.include_router(dev.router, prefix="/v1")

    return app


# No module-level app: importing this module must not build a container or touch the
# network. Uvicorn is pointed at the factory instead (``--factory``), which also lets
# tests build an app per case with their own settings.
