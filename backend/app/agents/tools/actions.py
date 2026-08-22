"""Write tools — which never write.

Each one returns a :class:`ProposedWrite`: a structured description of what would
happen, plus a rendered preview a person can read without knowing anything about the
system. The orchestrator turns that into an approval record and stops. The action is
performed later, by :mod:`app.hitl.executor`, only after someone approves it.

The preview matters more than it looks. An approval queue where the reviewer cannot
see exactly what will be sent, to whom, is a rubber stamp — which is worse than no
review at all, because it creates a record of oversight that did not happen.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.agents.tools.base import ProposedWrite, Tool, ToolContext

SEND_MAIL_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "to": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Recipient email addresses, or 'manager' for the user's line manager.",
        },
        "subject": {"type": "string"},
        "body": {"type": "string"},
        "cc": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["to", "subject", "body"],
    "additionalProperties": False,
}

CREATE_EVENT_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "start": {"type": "string", "description": "ISO 8601 start time."},
        "end": {"type": "string", "description": "ISO 8601 end time."},
        "attendees": {"type": "array", "items": {"type": "string"}},
        "body": {"type": "string"},
    },
    "required": ["subject", "start", "end"],
    "additionalProperties": False,
}


async def _resolve_recipients(context: ToolContext, recipients: list[str]) -> list[str]:
    resolved: list[str] = []
    for recipient in recipients:
        if recipient.strip().lower() in {"manager", "my manager", "line manager"}:
            manager = await context.services.graph.manager(context.principal.raw_token)
            if manager and manager.mail:
                resolved.append(manager.mail)
            continue
        resolved.append(recipient)
    return resolved


async def _draft_email(context: ToolContext, arguments: dict[str, Any]) -> ProposedWrite:
    to = await _resolve_recipients(context, list(arguments.get("to", [])))
    cc = await _resolve_recipients(context, list(arguments.get("cc", [])))
    subject = str(arguments.get("subject", "")).strip() or "(no subject)"
    body = str(arguments.get("body", "")).strip()

    preview = "\n".join(
        [
            f"From:    {context.principal.upn}",
            f"To:      {', '.join(to) or '(none)'}",
            f"Cc:      {', '.join(cc) or '(none)'}",
            f"Subject: {subject}",
            "",
            body,
        ]
    )
    return ProposedWrite(
        tool="draft_email",
        summary=f"Send an email to {', '.join(to) or 'nobody'} — {subject}",
        payload={"to": to, "cc": cc, "subject": subject, "body": body},
        preview=preview,
    )


async def _draft_meeting(context: ToolContext, arguments: dict[str, Any]) -> ProposedWrite:
    attendees = await _resolve_recipients(context, list(arguments.get("attendees", [])))
    subject = str(arguments.get("subject", "")).strip() or "(no subject)"
    start = str(arguments.get("start", ""))
    end = str(arguments.get("end", ""))

    def _readable(value: str) -> str:
        try:
            return datetime.fromisoformat(value).strftime("%A %d %B %Y, %H:%M")
        except ValueError:
            return value or "(unspecified)"

    preview = "\n".join(
        [
            f"Organiser: {context.principal.upn}",
            f"Subject:   {subject}",
            f"Start:     {_readable(start)}",
            f"End:       {_readable(end)}",
            f"Attendees: {', '.join(attendees) or '(none)'}",
            "",
            str(arguments.get("body", "")),
        ]
    )
    return ProposedWrite(
        tool="draft_meeting",
        summary=f"Create a calendar event '{subject}' with {len(attendees)} attendee(s)",
        payload={
            "subject": subject,
            "start": start,
            "end": end,
            "attendees": attendees,
            "body": str(arguments.get("body", "")),
        },
        preview=preview,
    )


def action_tools() -> list[Tool]:
    return [
        Tool(
            name="draft_email",
            description=(
                "Prepare an email for the user to review and approve. Use 'manager' as a "
                "recipient to address the user's line manager."
            ),
            parameters=SEND_MAIL_PARAMETERS,
            handler=_draft_email,
            writes=True,
        ),
        Tool(
            name="draft_meeting",
            description="Prepare a calendar invitation for the user to review and approve.",
            parameters=CREATE_EVENT_PARAMETERS,
            handler=_draft_meeting,
            writes=True,
        ),
    ]
