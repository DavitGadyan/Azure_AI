"""In-process Microsoft Graph, backed by the fixture tenant.

The value of this class is that it enforces the same rule the real Graph does: a
caller only ever sees what their group membership allows. A fake that returned
everything would make the permission tests meaningless — they would pass against the
fake and fail against production, which is the worst of both.

Writes are recorded rather than performed, and the recording is what the
human-in-the-loop tests assert against.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from app.auth.devtokens import DEV_ALGORITHM, DEV_SIGNING_KEY
from app.integrations.graph.fixtures import (
    DOCUMENTS,
    DOCUMENTS_BY_ID,
    EVENTS,
    MESSAGES,
    USERS,
    documents_visible_to,
)
from app.integrations.graph.protocol import (
    CalendarEvent,
    DraftMail,
    DriveItem,
    GraphError,
    GraphPermissionDenied,
    GraphUser,
    MailMessage,
    SearchHit,
)


@dataclass
class SentMail:
    user_id: str
    draft: DraftMail
    at: datetime


@dataclass
class CreatedEvent:
    user_id: str
    subject: str
    start: datetime
    end: datetime
    attendees: list[str]


class LocalGraphClient:
    """Fixture-backed Graph. Enforces fixture ACLs exactly as Microsoft 365 would."""

    def __init__(self) -> None:
        self.sent_mail: list[SentMail] = []
        self.created_events: list[CreatedEvent] = []

    # ---- identity ----------------------------------------------------------
    def _user_id(self, user_token: str) -> str:
        from jose import jwt
        from jose.exceptions import JWTError

        try:
            claims = jwt.decode(
                user_token,
                DEV_SIGNING_KEY,
                algorithms=[DEV_ALGORITHM],
                options={"verify_aud": False},
            )
        except JWTError as exc:  # pragma: no cover - defensive
            raise GraphError(f"local graph could not read the token: {exc}") from exc
        oid = str(claims.get("oid", ""))
        if oid not in USERS:
            raise GraphError(f"unknown fixture user: {oid}", status_code=404)
        return oid

    def _groups(self, user_token: str) -> frozenset[str]:
        return USERS[self._user_id(user_token)].group_ids

    async def me(self, user_token: str) -> GraphUser:
        return USERS[self._user_id(user_token)].user

    async def transitive_group_ids(self, user_token: str) -> frozenset[str]:
        return self._groups(user_token)

    async def manager(self, user_token: str) -> GraphUser | None:
        manager_id = USERS[self._user_id(user_token)].manager_id
        return USERS[manager_id].user if manager_id else None

    # ---- mail and calendar --------------------------------------------------
    async def recent_messages(self, user_token: str, *, top: int = 10) -> list[MailMessage]:
        return MESSAGES.get(self._user_id(user_token), [])[:top]

    async def upcoming_events(self, user_token: str, *, top: int = 10) -> list[CalendarEvent]:
        return EVENTS.get(self._user_id(user_token), [])[:top]

    # ---- files --------------------------------------------------------------
    async def search_files(self, user_token: str, query: str, *, top: int = 10) -> list[SearchHit]:
        groups = self._groups(user_token)
        terms = [t for t in query.lower().split() if len(t) > 2]
        scored: list[tuple[float, SearchHit]] = []
        for doc in documents_visible_to(groups):
            haystack = f"{doc.item.name}\n{doc.body}".lower()
            score = sum(haystack.count(term) for term in terms)
            if score:
                scored.append(
                    (
                        score,
                        SearchHit(
                            item=doc.item,
                            summary=doc.body.strip().splitlines()[0][:200],
                            rank=float(score),
                        ),
                    )
                )
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [hit for _, hit in scored[:top]]

    async def get_item(self, user_token: str, item_id: str) -> DriveItem | None:
        doc = DOCUMENTS_BY_ID.get(item_id)
        if doc is None:
            return None
        # The caller is told "not found", exactly as Microsoft 365 does for an item
        # outside their permissions — the existence of the file is itself information.
        if not self._groups(user_token) & set(doc.item.acl_group_ids):
            return None
        return doc.item

    async def item_content(self, user_token: str, item_id: str) -> str:
        doc = DOCUMENTS_BY_ID.get(item_id)
        if doc is None:
            raise GraphError(f"not found: {item_id}", status_code=404)
        if not self._groups(user_token) & set(doc.item.acl_group_ids):
            raise GraphPermissionDenied(f"user may not read {item_id}", status_code=403)
        return doc.body

    async def list_readable_items(self, user_token: str) -> list[DriveItem]:
        return [d.item for d in documents_visible_to(self._groups(user_token))]

    # ---- writes: recorded, never actually sent -------------------------------
    async def send_mail(self, user_token: str, draft: DraftMail) -> str:
        self.sent_mail.append(
            SentMail(user_id=self._user_id(user_token), draft=draft, at=datetime.now(UTC))
        )
        return f"local-sent-{len(self.sent_mail)}"

    async def create_event(
        self,
        user_token: str,
        *,
        subject: str,
        start: datetime,
        end: datetime,
        attendees: list[str],
        body: str = "",
    ) -> str:
        self.created_events.append(
            CreatedEvent(
                user_id=self._user_id(user_token),
                subject=subject,
                start=start,
                end=end,
                attendees=attendees,
            )
        )
        return f"local-event-{len(self.created_events)}"

    async def close(self) -> None:
        return None


def all_fixture_documents() -> list[DriveItem]:
    """Every document in the corpus, ACLs included — for the ingestion job only."""
    return [d.item for d in DOCUMENTS]
