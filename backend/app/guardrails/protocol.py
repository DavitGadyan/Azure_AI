"""Guardrail contracts.

A guardrail returns a verdict rather than raising, so the orchestrator can decide
what to do with it — block, redact, warn, or route to a human — and so every trip is
recorded with a reason a reviewer can read.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class Action(StrEnum):
    ALLOW = "allow"
    REDACT = "redact"
    BLOCK = "block"
    REVIEW = "review"


@dataclass(frozen=True, slots=True)
class Verdict:
    action: Action
    guardrail: str
    reason: str = ""
    text: str | None = None
    """Replacement text when the action is REDACT."""
    detail: dict[str, object] = field(default_factory=dict)

    @property
    def blocked(self) -> bool:
        return self.action is Action.BLOCK

    def as_dict(self) -> dict[str, object]:
        return {
            "guardrail": self.guardrail,
            "action": str(self.action),
            "reason": self.reason,
            "detail": self.detail,
        }


ALLOWED = Verdict(action=Action.ALLOW, guardrail="", reason="")


class InputGuardrail(Protocol):
    name: str

    async def check(self, text: str) -> Verdict: ...


class OutputGuardrail(Protocol):
    name: str

    async def check(self, answer: str, *, context: str, citations: int) -> Verdict: ...
