"""Runtime configuration.

Two modes, one code path:

* ``APP_ENV=local``  — every external dependency is a deterministic in-process fake.
  The stack runs with no Azure tenant, no secrets and no network access, which is what
  makes CI, the evaluation harness and a live demo possible.
* ``APP_ENV=azure``  — the real Azure OpenAI / AI Search / Microsoft Graph / Key Vault
  implementations, authenticated by managed identity.

No secret has a default value here. Anything sensitive is resolved at startup through
``app.secrets``, which reads Key Vault in Azure and the process environment locally.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["local", "azure"]


class ModelPrice(BaseSettings):
    """USD per 1M tokens. Used by the cost meter and the per-run budget guard."""

    prompt: float
    completion: float


# Published Azure OpenAI list prices, October 2025, East US, standard deployment.
# Kept in code rather than fetched so cost accounting is reproducible in tests; the
# operations runbook documents how to refresh it.
DEFAULT_PRICES: dict[str, ModelPrice] = {
    "gpt-4o": ModelPrice(prompt=2.50, completion=10.00),
    "gpt-4o-mini": ModelPrice(prompt=0.15, completion=0.60),
    "text-embedding-3-large": ModelPrice(prompt=0.13, completion=0.0),
    "local-echo": ModelPrice(prompt=0.0, completion=0.0),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
        env_nested_delimiter="__",
    )

    # ---- core -------------------------------------------------------------
    app_env: AppEnv = "local"
    app_name: str = "ilri-corporate-ai"
    log_level: str = "INFO"
    api_root_path: str = ""
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # ---- identity (Entra ID) ---------------------------------------------
    tenant_id: str = "00000000-0000-0000-0000-000000000000"
    api_client_id: str = "00000000-0000-0000-0000-000000000001"
    api_audience: str = "api://ilri-corporate-ai"
    required_scope: str = "access_as_user"
    # Only ever set in local development; in Azure the app authenticates with a
    # federated managed-identity credential and this stays empty.
    api_client_secret: str | None = None
    jwks_cache_seconds: int = 3600
    group_cache_seconds: int = 300

    # ---- Microsoft Graph --------------------------------------------------
    graph_base_url: str = "https://graph.microsoft.com/v1.0"
    graph_scopes: list[str] = Field(
        default_factory=lambda: [
            "https://graph.microsoft.com/User.Read",
            "https://graph.microsoft.com/Mail.Read",
            "https://graph.microsoft.com/Mail.Send",
            "https://graph.microsoft.com/Calendars.ReadWrite",
            "https://graph.microsoft.com/Files.Read.All",
            "https://graph.microsoft.com/Sites.Read.All",
            "https://graph.microsoft.com/GroupMember.Read.All",
        ]
    )
    graph_timeout_seconds: float = 30.0
    graph_max_retries: int = 3

    # ---- Azure OpenAI -----------------------------------------------------
    azure_openai_endpoint: str | None = None
    azure_openai_api_version: str = "2024-10-21"
    chat_deployment: str = "gpt-4o"
    cheap_chat_deployment: str = "gpt-4o-mini"
    embedding_deployment: str = "text-embedding-3-large"
    embedding_dimensions: int = 1536

    # ---- retrieval --------------------------------------------------------
    search_endpoint: str | None = None
    search_index_name: str = "ilri-corporate"
    retrieval_top_k: int = 6
    retrieval_candidate_k: int = 30
    # Below this score a passage is treated as "nothing matched" rather than as a weak
    # answer. Without a floor, every question retrieves the least-unrelated document in
    # the corpus and the assistant answers a question nobody asked.
    #
    # The value is scorer-specific and must be re-tuned when the scorer changes: the
    # local hybrid score runs 0-1 (real matches land at 0.12-0.45), while Azure AI
    # Search semantic reranker scores run 0-4 and want roughly 1.5. It is configuration
    # rather than a constant for exactly that reason.
    retrieval_min_score: float = 0.08
    chunk_tokens: int = 700
    chunk_overlap_tokens: int = 100
    local_index_path: str = "./data/local_index.sqlite"

    # ---- orchestration budgets -------------------------------------------
    max_agent_steps: int = 8
    max_run_seconds: float = 120.0
    max_run_tokens: int = 60_000
    max_run_cost_usd: float = 0.50
    daily_user_cost_usd: float = 5.00
    routing_confidence_threshold: float = 0.55

    # ---- storage / secrets / telemetry ------------------------------------
    database_url: str = "sqlite+aiosqlite:///./data/app.sqlite"
    key_vault_uri: str | None = None
    applicationinsights_connection_string: str | None = None
    otel_service_name: str = "ilri-corporate-ai"

    # ---- feature flags ----------------------------------------------------
    # French and Swahili intake is implemented behind this flag but deliberately
    # off: the Terms of Reference phase them after the English launch, and we do
    # not have evaluation datasets for them yet. See docs/architecture/adr/0008.
    enable_multilingual_intake: bool = False
    enable_voice_intake: bool = False
    enable_llm_judge: bool = False

    prices: dict[str, ModelPrice] = Field(default_factory=lambda: dict(DEFAULT_PRICES))

    @model_validator(mode="after")
    def _require_azure_settings(self) -> Settings:
        if self.app_env == "azure":
            missing = [
                name
                for name in ("azure_openai_endpoint", "search_endpoint", "key_vault_uri")
                if getattr(self, name) is None
            ]
            if missing:
                raise ValueError(f"APP_ENV=azure requires {', '.join(missing)} to be configured")
        return self

    @property
    def is_local(self) -> bool:
        return self.app_env == "local"

    @property
    def authority(self) -> str:
        return f"https://login.microsoftonline.com/{self.tenant_id}"

    @property
    def jwks_uri(self) -> str:
        return f"{self.authority}/discovery/v2.0/keys"

    @property
    def issuers(self) -> tuple[str, ...]:
        return (
            f"https://login.microsoftonline.com/{self.tenant_id}/v2.0",
            f"https://sts.windows.net/{self.tenant_id}/",
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
