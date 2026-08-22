"""The container — the one place where "which implementation" is decided.

Everything else in the codebase depends on a Protocol, and this module is where those
Protocols become objects. Two consequences worth stating, because they are the reason
the design is shaped this way:

* switching between the local fakes and the Azure services is one branch here, not a
  flag threaded through the call graph;
* a test constructs a container with whatever doubles it needs and passes it in. No
  monkey-patching, no import-time side effects, no "works unless the tests run in a
  different order".
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.agents.router import AgentRouter
from app.agents.tools.actions import action_tools
from app.agents.tools.base import ToolRegistry
from app.agents.tools.knowledge import knowledge_tools
from app.auth.entra import EntraTokenValidator, TokenValidator
from app.auth.groups import GroupResolver
from app.auth.obo import LocalOboExchange, MsalOboExchange, TokenExchange
from app.config import Settings
from app.guardrails.pipeline import GuardrailPipeline
from app.hitl.service import ApprovalService
from app.integrations.graph.protocol import GraphClient
from app.llm.protocol import ChatModel, EmbeddingModel
from app.observability.cost import CostMeter
from app.observability.logging import get_logger
from app.orchestration.orchestrator import Orchestrator
from app.persistence.db import create_engine, create_schema, create_session_factory
from app.rag.protocol import VectorIndex
from app.rag.retriever import PermissionAwareRetriever
from app.secrets.provider import (
    EnvironmentSecretProvider,
    KeyVaultSecretProvider,
    SecretProvider,
)

logger = get_logger(__name__)


@dataclass
class Services:
    """Everything a request needs, resolved once at startup."""

    settings: Settings
    http: httpx.AsyncClient
    validator: TokenValidator
    exchange: TokenExchange
    graph: GraphClient
    groups: GroupResolver
    chat_model: ChatModel
    embeddings: EmbeddingModel
    index: VectorIndex
    retriever: PermissionAwareRetriever
    router: AgentRouter
    tools: ToolRegistry
    guardrails: GuardrailPipeline
    costs: CostMeter
    secrets: SecretProvider
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    approvals: ApprovalService
    orchestrator: Orchestrator

    async def aclose(self) -> None:
        await self.graph.close()
        await self.index.close()
        await self.secrets.close()
        await self.http.aclose()
        await self.engine.dispose()


async def build_services(settings: Settings) -> Services:
    http = httpx.AsyncClient(timeout=30.0)

    validator: TokenValidator
    exchange: TokenExchange
    graph: GraphClient
    chat_model: ChatModel
    embeddings: EmbeddingModel
    index: VectorIndex
    secrets: SecretProvider

    if settings.is_local:
        from app.auth.devtokens import LocalTokenValidator
        from app.integrations.graph.local import LocalGraphClient
        from app.llm.local import LocalChatModel, LocalEmbeddingModel
        from app.rag.local_index import LocalVectorIndex

        validator = LocalTokenValidator(settings)
        exchange = LocalOboExchange()
        graph = LocalGraphClient()
        chat_model = LocalChatModel()
        embeddings = LocalEmbeddingModel()
        index = LocalVectorIndex(settings.local_index_path)
        secrets = EnvironmentSecretProvider()
    else:
        from app.integrations.graph.azure import AzureGraphClient
        from app.llm.azure_openai import AzureOpenAIChatModel, AzureOpenAIEmbeddingModel
        from app.rag.azure_search import AzureSearchIndex

        validator = EntraTokenValidator(settings, http)
        exchange = MsalOboExchange(settings)
        graph = AzureGraphClient(settings, exchange)
        chat_model = AzureOpenAIChatModel(settings)
        embeddings = AzureOpenAIEmbeddingModel(settings)
        index = AzureSearchIndex(settings)
        secrets = KeyVaultSecretProvider(str(settings.key_vault_uri))

    engine = create_engine(settings)
    sessions = create_session_factory(engine)

    retriever = PermissionAwareRetriever(settings, index, embeddings, graph)
    tools = ToolRegistry([*knowledge_tools(), *action_tools()])
    approvals = ApprovalService(sessions, graph)

    services = Services(
        settings=settings,
        http=http,
        validator=validator,
        exchange=exchange,
        graph=graph,
        groups=GroupResolver(settings, graph),
        chat_model=chat_model,
        embeddings=embeddings,
        index=index,
        retriever=retriever,
        router=AgentRouter(settings, chat_model),
        tools=tools,
        guardrails=GuardrailPipeline(),
        costs=CostMeter(settings),
        secrets=secrets,
        engine=engine,
        sessions=sessions,
        approvals=approvals,
        orchestrator=None,  # type: ignore[arg-type]
    )
    services.orchestrator = Orchestrator(settings, services)
    return services


async def prepare_local_data(services: Services) -> None:
    """Create the schema and load the fixture corpus. Local and test only."""
    from app.rag.ingest import ingest_fixture_corpus

    await create_schema(services.engine)
    if await services.index.count() == 0:
        report = await ingest_fixture_corpus(services.settings, services.index, services.embeddings)
        logger.info("startup.fixture_corpus_loaded", chunks=report.chunks)
