"""Retrieval and Microsoft 365 read tools.

Everything here runs in the caller's own permission context. There is no tool that
reads "as the service", by design — a tool that could would make every downstream
guarantee about permissions a matter of trust rather than mechanism.
"""

from __future__ import annotations

from typing import Any

from app.agents.tools.base import Tool, ToolContext, ToolResult

SEARCH_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "What to look for, in the user's own words.",
        }
    },
    "required": ["query"],
    "additionalProperties": False,
}


async def _search(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    query = str(arguments.get("query", "")).strip()
    if not query:
        return ToolResult(content="No query supplied.")

    result = await context.services.retriever.retrieve(context.principal, query)
    kept, _ = await context.services.guardrails.filter_retrieved(result.chunks)
    if not kept:
        return ToolResult(
            content=(
                "No documents you have access to matched that. Do not guess an answer; "
                "say that nothing was found."
            )
        )
    from app.rag.citations import build_citations, format_context

    citations = build_citations(kept)
    return ToolResult(
        content=format_context(kept, citations),
        citations=[c.as_dict() for c in citations],
        resource_ids=[c.document_id for c in citations],
    )


async def _my_profile(context: ToolContext, _arguments: dict[str, Any]) -> ToolResult:
    user = await context.services.graph.me(context.principal.raw_token)
    manager = await context.services.graph.manager(context.principal.raw_token)
    lines = [
        f"Name: {user.display_name}",
        f"Job title: {user.job_title or 'not set'}",
        f"Department: {user.department or 'not set'}",
        f"Office: {user.office_location or 'not set'}",
    ]
    if manager:
        lines.append(f"Line manager: {manager.display_name} ({manager.mail})")
    return ToolResult(content="\n".join(lines), resource_ids=[user.id])


async def _recent_mail(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    top = int(arguments.get("count", 5))
    messages = await context.services.graph.recent_messages(
        context.principal.raw_token, top=min(top, 20)
    )
    if not messages:
        return ToolResult(content="No recent messages.")
    lines = [
        f"- {m.received_at:%Y-%m-%d %H:%M} — {m.subject} (from {m.from_address}): {m.body_preview}"
        for m in messages
    ]
    return ToolResult(content="\n".join(lines), resource_ids=[m.id for m in messages])


async def _upcoming_events(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    top = int(arguments.get("count", 5))
    events = await context.services.graph.upcoming_events(
        context.principal.raw_token, top=min(top, 20)
    )
    if not events:
        return ToolResult(content="Nothing in the calendar.")
    lines = [
        f"- {e.start:%Y-%m-%d %H:%M}-{e.end:%H:%M} {e.subject} ({e.location or 'no location'})"
        for e in events
    ]
    return ToolResult(content="\n".join(lines), resource_ids=[e.id for e in events])


def knowledge_tools() -> list[Tool]:
    count_parameters: dict[str, Any] = {
        "type": "object",
        "properties": {"count": {"type": "integer", "minimum": 1, "maximum": 20}},
        "additionalProperties": False,
    }
    return [
        Tool(
            name="search_corporate_knowledge",
            description=(
                "Search institute policies, procedures and documents that this user is "
                "permitted to read. Use this before answering any question about how the "
                "institute does something."
            ),
            parameters=SEARCH_PARAMETERS,
            handler=_search,
        ),
        Tool(
            name="get_my_profile",
            description="The signed-in user's directory profile and line manager.",
            parameters={"type": "object", "properties": {}, "additionalProperties": False},
            handler=_my_profile,
        ),
        Tool(
            name="list_recent_mail",
            description="The user's most recent received messages.",
            parameters=count_parameters,
            handler=_recent_mail,
        ),
        Tool(
            name="list_upcoming_events",
            description="The user's next calendar events.",
            parameters=count_parameters,
            handler=_upcoming_events,
        ),
    ]
