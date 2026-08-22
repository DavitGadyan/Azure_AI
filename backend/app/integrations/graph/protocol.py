"""The Microsoft Graph surface this system depends on.

Narrow on purpose. Every method here is one the agents actually call, so the fake is
small enough to be trustworthy and the real client is small enough to review. Write
operations are declared but never invoked directly by an agent — they run only after
a human approves the proposed action (see ``app.hitl``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class GraphUser:
    id: str
    display_name: str
    mail: str
    job_title: str = ""
    department: str = ""
    office_location: str = ""


@dataclass(frozen=True, slots=True)
class GraphGroup:
    id: str
    display_name: str


@dataclass(frozen=True, slots=True)
class MailMessage:
    id: str
    subject: str
    from_address: str
    received_at: datetime
    body_preview: str
    web_link: str = ""


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    id: str
    subject: str
    start: datetime
    end: datetime
    organizer: str
    attendees: list[str] = field(default_factory=list)
    location: str = ""


@dataclass(frozen=True, slots=True)
class DriveItem:
    """A file or SharePoint document the caller is allowed to see."""

    id: str
    name: str
    web_url: str
    site_id: str
    last_modified: datetime
    size: int = 0
    content_type: str = "text/plain"
    acl_group_ids: tuple[str, ...] = ()
    """Groups granted read access at the source. Copied onto every chunk at ingest."""


@dataclass(frozen=True, slots=True)
class SearchHit:
    item: DriveItem
    summary: str
    rank: float


@dataclass(frozen=True, slots=True)
class DraftMail:
    to: list[str]
    subject: str
    body: str
    cc: list[str] = field(default_factory=list)


@runtime_checkable
class GraphClient(Protocol):
    """Read and write access to Microsoft 365, always in the caller's own context."""

    async def me(self, user_token: str) -> GraphUser: ...

    async def transitive_group_ids(self, user_token: str) -> frozenset[str]:
        """Entra groups the caller belongs to, including nested membership."""
        ...

    async def manager(self, user_token: str) -> GraphUser | None: ...

    async def recent_messages(self, user_token: str, *, top: int = 10) -> list[MailMessage]: ...

    async def upcoming_events(self, user_token: str, *, top: int = 10) -> list[CalendarEvent]: ...

    async def search_files(
        self, user_token: str, query: str, *, top: int = 10
    ) -> list[SearchHit]: ...

    async def get_item(self, user_token: str, item_id: str) -> DriveItem | None:
        """Re-resolve an item as the caller. Returns None when they may not read it."""
        ...

    async def item_content(self, user_token: str, item_id: str) -> str: ...

    async def list_readable_items(self, user_token: str) -> list[DriveItem]:
        """Everything the caller can read. Used by the ingestion job, not by agents."""
        ...

    # ---- writes: reachable only through an approved human decision -----------
    async def send_mail(self, user_token: str, draft: DraftMail) -> str: ...

    async def create_event(
        self,
        user_token: str,
        *,
        subject: str,
        start: datetime,
        end: datetime,
        attendees: list[str],
        body: str = "",
    ) -> str: ...

    async def close(self) -> None: ...


class GraphError(Exception):
    """A Graph call failed in a way the caller needs to know about."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class GraphPermissionDenied(GraphError):
    """Microsoft 365 refused the request for this user. Never retried, never masked."""


def item_payload(item: DriveItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "web_url": item.web_url,
        "site_id": item.site_id,
        "last_modified": item.last_modified.isoformat(),
    }
