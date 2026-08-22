"""Tool definitions.

The important field is ``writes``. A tool that changes something in Microsoft 365 —
sends mail, creates an event, files a document — is declared as such, and the
orchestrator refuses to execute it inline. It becomes a proposal a person approves.

That rule lives in the type, not in a prompt, because a prompt is a request and a
type is a constraint. It is also what the Terms of Reference require: "AI components
must not write to systems of record without appropriate human review and approval."
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.auth.principal import CallerPrincipal
from app.llm.protocol import ToolSpec


@dataclass(slots=True)
class ToolContext:
    """Everything a tool is allowed to know about the caller and the run."""

    principal: CallerPrincipal
    correlation_id: str
    conversation_id: str
    services: Any
    """The container. Tools reach dependencies through it rather than importing them."""


@dataclass(frozen=True, slots=True)
class ToolResult:
    content: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    resource_ids: list[str] = field(default_factory=list)
    """Identifiers touched, for the audit trail. Never the content itself."""


@dataclass(frozen=True, slots=True)
class ProposedWrite:
    """What a write tool returns instead of performing the write."""

    tool: str
    summary: str
    payload: dict[str, Any]
    preview: str


ToolHandler = Callable[[ToolContext, dict[str, Any]], Awaitable[ToolResult | ProposedWrite]]


@dataclass(frozen=True, slots=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: ToolHandler
    writes: bool = False
    """True if invoking this changes a system of record. Gated behind human approval."""

    def spec(self) -> ToolSpec:
        description = self.description
        if self.writes:
            description += (
                " This prepares a draft for the user to approve; it does not perform the action."
            )
        return ToolSpec(name=self.name, description=description, parameters=self.parameters)


class ToolRegistry:
    def __init__(self, tools: list[Tool] | None = None) -> None:
        self._tools: dict[str, Tool] = {t.name: t for t in (tools or [])}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"tool {tool.name} is already registered")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def subset(self, names: list[str]) -> list[Tool]:
        missing = [n for n in names if n not in self._tools]
        if missing:
            raise KeyError(f"unknown tools: {', '.join(missing)}")
        return [self._tools[n] for n in names]

    def all(self) -> list[Tool]:
        return list(self._tools.values())
