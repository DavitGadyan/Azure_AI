"""Microsoft Graph over HTTPS, in the caller's delegated context.

The parts that matter operationally:

* every request carries a token obtained by on-behalf-of exchange, so Microsoft 365
  applies the caller's own permissions;
* 429 and 503 responses honour ``Retry-After`` rather than backing off blindly —
  Graph publishes the wait and ignoring it is how a service gets throttled harder;
* 403 becomes :class:`GraphPermissionDenied` and is never retried, because a
  permission failure is an answer, not a transient fault.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

import httpx

from app.auth.obo import TokenExchange
from app.config import Settings
from app.integrations.graph.protocol import (
    CalendarEvent,
    DraftMail,
    DriveItem,
    GraphError,
    GraphGroup,
    GraphPermissionDenied,
    GraphUser,
    MailMessage,
    SearchHit,
)
from app.observability.logging import get_logger

logger = get_logger(__name__)

_RETRYABLE = {429, 500, 502, 503, 504}


def _parse_dt(value: str | None) -> datetime:
    if not value:
        return datetime.fromtimestamp(0)
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class AzureGraphClient:
    def __init__(
        self,
        settings: Settings,
        exchange: TokenExchange,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._exchange = exchange
        self._client = client or httpx.AsyncClient(
            base_url=settings.graph_base_url,
            timeout=settings.graph_timeout_seconds,
        )

    async def close(self) -> None:
        await self._client.aclose()

    # ---- transport ---------------------------------------------------------
    async def _request(
        self,
        user_token: str,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        scopes: list[str] | None = None,
    ) -> httpx.Response:
        token = await self._exchange.graph_token(user_token, scopes)
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

        last_error: Exception | None = None
        for attempt in range(self._settings.graph_max_retries + 1):
            response = await self._client.request(
                method, path, params=params, json=json, headers=headers
            )
            if response.status_code == 403:
                raise GraphPermissionDenied(
                    f"Microsoft 365 denied {method} {path} for this user",
                    status_code=403,
                )
            if response.status_code == 404:
                raise GraphError(f"not found: {path}", status_code=404)
            if response.status_code in _RETRYABLE and attempt < self._settings.graph_max_retries:
                delay = float(response.headers.get("Retry-After", 2**attempt))
                logger.warning(
                    "graph.throttled",
                    path=path,
                    status=response.status_code,
                    retry_after=delay,
                    attempt=attempt,
                )
                await asyncio.sleep(delay)
                last_error = GraphError(f"{response.status_code} from {path}")
                continue
            if response.is_error:
                raise GraphError(
                    f"graph {method} {path} failed: {response.status_code}",
                    status_code=response.status_code,
                )
            return response

        raise GraphError(f"graph {method} {path} exhausted retries") from last_error

    async def _get_json(
        self, user_token: str, path: str, *, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        response = await self._request(user_token, "GET", path, params=params)
        return dict(response.json())

    # ---- people ------------------------------------------------------------
    async def me(self, user_token: str) -> GraphUser:
        data = await self._get_json(
            user_token,
            "/me",
            params={"$select": "id,displayName,mail,jobTitle,department,officeLocation"},
        )
        return GraphUser(
            id=str(data["id"]),
            display_name=str(data.get("displayName", "")),
            mail=str(data.get("mail") or data.get("userPrincipalName") or ""),
            job_title=str(data.get("jobTitle") or ""),
            department=str(data.get("department") or ""),
            office_location=str(data.get("officeLocation") or ""),
        )

    async def transitive_group_ids(self, user_token: str) -> frozenset[str]:
        ids: set[str] = set()
        path: str | None = "/me/transitiveMemberOf/microsoft.graph.group"
        params: dict[str, Any] | None = {"$select": "id,displayName", "$top": 999}
        while path:
            data = await self._get_json(user_token, path, params=params)
            for entry in data.get("value", []):
                ids.add(str(entry["id"]))
            next_link = data.get("@odata.nextLink")
            path = str(next_link) if next_link else None
            params = None
        return frozenset(ids)

    async def groups(self, user_token: str) -> list[GraphGroup]:
        data = await self._get_json(
            user_token,
            "/me/transitiveMemberOf/microsoft.graph.group",
            params={"$select": "id,displayName", "$top": 999},
        )
        return [
            GraphGroup(id=str(g["id"]), display_name=str(g.get("displayName", "")))
            for g in data.get("value", [])
        ]

    async def manager(self, user_token: str) -> GraphUser | None:
        try:
            data = await self._get_json(user_token, "/me/manager")
        except GraphError as exc:
            if exc.status_code == 404:
                return None
            raise
        return GraphUser(
            id=str(data["id"]),
            display_name=str(data.get("displayName", "")),
            mail=str(data.get("mail") or ""),
            job_title=str(data.get("jobTitle") or ""),
            department=str(data.get("department") or ""),
        )

    # ---- mail and calendar --------------------------------------------------
    async def recent_messages(self, user_token: str, *, top: int = 10) -> list[MailMessage]:
        data = await self._get_json(
            user_token,
            "/me/messages",
            params={
                "$top": top,
                "$orderby": "receivedDateTime desc",
                "$select": "id,subject,from,receivedDateTime,bodyPreview,webLink",
            },
        )
        return [
            MailMessage(
                id=str(m["id"]),
                subject=str(m.get("subject") or "(no subject)"),
                from_address=str((m.get("from") or {}).get("emailAddress", {}).get("address", "")),
                received_at=_parse_dt(m.get("receivedDateTime")),
                body_preview=str(m.get("bodyPreview") or ""),
                web_link=str(m.get("webLink") or ""),
            )
            for m in data.get("value", [])
        ]

    async def upcoming_events(self, user_token: str, *, top: int = 10) -> list[CalendarEvent]:
        data = await self._get_json(
            user_token,
            "/me/events",
            params={
                "$top": top,
                "$orderby": "start/dateTime",
                "$select": "id,subject,start,end,organizer,attendees,location",
            },
        )
        events = []
        for e in data.get("value", []):
            events.append(
                CalendarEvent(
                    id=str(e["id"]),
                    subject=str(e.get("subject") or "(no subject)"),
                    start=_parse_dt((e.get("start") or {}).get("dateTime")),
                    end=_parse_dt((e.get("end") or {}).get("dateTime")),
                    organizer=str(
                        (e.get("organizer") or {}).get("emailAddress", {}).get("address", "")
                    ),
                    attendees=[
                        str(a.get("emailAddress", {}).get("address", ""))
                        for a in e.get("attendees", [])
                    ],
                    location=str((e.get("location") or {}).get("displayName") or ""),
                )
            )
        return events

    # ---- files and SharePoint ----------------------------------------------
    async def search_files(self, user_token: str, query: str, *, top: int = 10) -> list[SearchHit]:
        payload = {
            "requests": [
                {
                    "entityTypes": ["driveItem"],
                    "query": {"queryString": query},
                    "from": 0,
                    "size": top,
                }
            ]
        }
        response = await self._request(user_token, "POST", "/search/query", json=payload)
        hits: list[SearchHit] = []
        for container in response.json().get("value", []):
            for hits_container in container.get("hitsContainers", []):
                for hit in hits_container.get("hits", []):
                    resource = hit.get("resource", {})
                    hits.append(
                        SearchHit(
                            item=DriveItem(
                                id=str(resource.get("id", "")),
                                name=str(resource.get("name", "")),
                                web_url=str(resource.get("webUrl", "")),
                                site_id=str(
                                    (resource.get("parentReference") or {}).get("siteId", "")
                                ),
                                last_modified=_parse_dt(resource.get("lastModifiedDateTime")),
                                size=int(resource.get("size") or 0),
                            ),
                            summary=str(hit.get("summary", "")),
                            rank=float(hit.get("rank", 0)),
                        )
                    )
        return hits

    async def get_item(self, user_token: str, item_id: str) -> DriveItem | None:
        try:
            data = await self._get_json(user_token, f"/me/drive/items/{item_id}")
        except GraphPermissionDenied:
            return None
        except GraphError as exc:
            if exc.status_code == 404:
                return None
            raise
        return DriveItem(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            web_url=str(data.get("webUrl", "")),
            site_id=str((data.get("parentReference") or {}).get("siteId", "")),
            last_modified=_parse_dt(data.get("lastModifiedDateTime")),
            size=int(data.get("size") or 0),
        )

    async def item_content(self, user_token: str, item_id: str) -> str:
        response = await self._request(user_token, "GET", f"/me/drive/items/{item_id}/content")
        return response.text

    async def list_readable_items(self, user_token: str) -> list[DriveItem]:
        data = await self._get_json(
            user_token, "/me/drive/root/delta", params={"$select": "id,name,webUrl,parentReference"}
        )
        return [
            DriveItem(
                id=str(item["id"]),
                name=str(item.get("name", "")),
                web_url=str(item.get("webUrl", "")),
                site_id=str((item.get("parentReference") or {}).get("siteId", "")),
                last_modified=_parse_dt(item.get("lastModifiedDateTime")),
            )
            for item in data.get("value", [])
            if "file" in item
        ]

    # ---- writes -------------------------------------------------------------
    async def send_mail(self, user_token: str, draft: DraftMail) -> str:
        payload = {
            "message": {
                "subject": draft.subject,
                "body": {"contentType": "Text", "content": draft.body},
                "toRecipients": [{"emailAddress": {"address": a}} for a in draft.to],
                "ccRecipients": [{"emailAddress": {"address": a}} for a in draft.cc],
            },
            "saveToSentItems": True,
        }
        await self._request(user_token, "POST", "/me/sendMail", json=payload)
        return "sent"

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
        payload = {
            "subject": subject,
            "body": {"contentType": "Text", "content": body},
            "start": {"dateTime": start.isoformat(), "timeZone": "UTC"},
            "end": {"dateTime": end.isoformat(), "timeZone": "UTC"},
            "attendees": [{"emailAddress": {"address": a}, "type": "required"} for a in attendees],
        }
        response = await self._request(user_token, "POST", "/me/events", json=payload)
        return str(response.json().get("id", ""))
