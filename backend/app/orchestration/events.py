"""The event stream a run emits.

Typed rather than free-form because the frontend renders each kind differently — a
token appends to the answer, a routing event draws the trace, an approval event
switches the composer into a review card — and because the same events are what the
audit trail and the evaluation harness read. One vocabulary, three consumers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class EventType(StrEnum):
    ROUTED = "routed"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    CITATIONS = "citations"
    TOKEN = "token"  # noqa: S105 - a stream event name, not a credential
    GUARDRAIL = "guardrail"
    APPROVAL_REQUIRED = "approval_required"
    HANDOFF = "handoff"
    USAGE = "usage"
    ERROR = "error"
    DONE = "done"


@dataclass(frozen=True, slots=True)
class RunEvent:
    type: EventType
    data: dict[str, Any] = field(default_factory=dict)

    def sse(self) -> dict[str, str]:
        """Server-sent-event fields, as sse-starlette expects them."""
        return {"event": str(self.type), "data": json.dumps(self.data, default=str)}


def routed(decision: dict[str, Any]) -> RunEvent:
    return RunEvent(EventType.ROUTED, decision)


def tool_call(name: str, arguments: dict[str, Any]) -> RunEvent:
    return RunEvent(EventType.TOOL_CALL, {"tool": name, "arguments": arguments})


def tool_result(name: str, *, characters: int, resources: list[str]) -> RunEvent:
    # The content itself is not streamed to the client: it is already reflected in the
    # answer and the citations, and echoing raw passages would widen exposure.
    return RunEvent(
        EventType.TOOL_RESULT,
        {"tool": name, "characters": characters, "resources": resources},
    )


def citations(items: list[dict[str, Any]]) -> RunEvent:
    return RunEvent(EventType.CITATIONS, {"citations": items})


def token(text: str) -> RunEvent:
    return RunEvent(EventType.TOKEN, {"text": text})


def guardrail(verdict: dict[str, Any]) -> RunEvent:
    return RunEvent(EventType.GUARDRAIL, verdict)


def approval_required(approval: dict[str, Any]) -> RunEvent:
    return RunEvent(EventType.APPROVAL_REQUIRED, approval)


def usage(prompt_tokens: int, completion_tokens: int, cost_usd: float) -> RunEvent:
    return RunEvent(
        EventType.USAGE,
        {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "cost_usd": round(cost_usd, 6),
        },
    )


def error(message: str, *, code: str = "error") -> RunEvent:
    return RunEvent(EventType.ERROR, {"message": message, "code": code})


def done(message_id: str, *, stopped_reason: str = "complete") -> RunEvent:
    return RunEvent(EventType.DONE, {"message_id": message_id, "reason": stopped_reason})
