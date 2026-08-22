"""Request and response bodies.

Explicit models rather than dictionaries, so the OpenAPI document is accurate enough
for the frontend client to be generated from it and for IDDT to see the contract
without reading the handlers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, PlainSerializer

from app.persistence.models import as_utc_iso

# Serialised with an explicit timezone: naive UTC read as local time is how an
# approval created a moment ago was rendered as "4 h ago". See app.persistence.models.
UtcDateTime = Annotated[datetime, PlainSerializer(as_utc_iso, return_type=str)]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = None


class CitationModel(BaseModel):
    index: int
    document_id: str
    title: str
    url: str
    snippet: str
    heading_path: str = ""
    score: float = 0.0


class ChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    answer: str
    agent: str
    citations: list[CitationModel] = Field(default_factory=list)
    guardrails: list[dict[str, Any]] = Field(default_factory=list)
    approval_id: str | None = None
    stopped_reason: str = "complete"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0


class ConversationSummary(BaseModel):
    id: str
    title: str
    updated_at: UtcDateTime


class MessageModel(BaseModel):
    id: str
    role: str
    content: str
    agent: str = ""
    citations: list[dict[str, Any]] = Field(default_factory=list)
    created_at: UtcDateTime


class ApprovalModel(BaseModel):
    id: str
    conversation_id: str = ""
    agent: str
    tool: str
    summary: str
    preview: str
    status: str
    requested_by: str
    created_at: str
    expires_at: str
    decided_by: str | None = None
    decision_reason: str = ""
    result: str = ""


class DecisionRequest(BaseModel):
    reason: str = Field(default="", max_length=1000)


class AgentModel(BaseModel):
    name: str
    label: str
    description: str
    tools: list[str]
    examples: list[str]


class HealthResponse(BaseModel):
    status: str
    app_env: str
    version: str


class ReadinessResponse(BaseModel):
    status: str
    checks: dict[str, str]


class UsageSummary(BaseModel):
    by_agent: list[dict[str, Any]]
    by_department: list[dict[str, Any]]
    spent_today_usd: float
    daily_limit_usd: float


class AuditEventModel(BaseModel):
    correlation_id: str
    event: str
    actor_upn: str
    agent: str = ""
    resource_ids: list[str] = Field(default_factory=list)
    detail: dict[str, Any] = Field(default_factory=dict)
    created_at: UtcDateTime


class DevTokenRequest(BaseModel):
    """Local mode only — mints a development token for a fixture user."""

    user_id: str = "u-amina"
