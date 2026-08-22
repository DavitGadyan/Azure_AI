"""Resolving a caller's Entra group membership.

Group claims inside an access token are truncated once a user belongs to more than
roughly 200 groups — Entra replaces them with a "you must query Graph" hint. A system
that reads groups from the token therefore works in testing and silently
over-restricts, or worse under-restricts, for exactly the senior staff who belong to
the most groups. So membership is always resolved through Graph, cached briefly, and
never inferred.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from app.auth.principal import CallerPrincipal
from app.config import Settings
from app.integrations.graph.protocol import GraphClient


@dataclass(frozen=True, slots=True)
class _Entry:
    groups: frozenset[str]
    fetched_at: float


class GroupResolver:
    """Short-TTL cache over ``/me/transitiveMemberOf``.

    The TTL is a deliberate trade-off, documented for the data protection review: a
    permission removed in Entra takes up to ``group_cache_seconds`` to take effect in
    retrieval. The late-bind check in the retriever closes that window for anything
    actually shown to the user.
    """

    def __init__(self, settings: Settings, graph: GraphClient) -> None:
        self._settings = settings
        self._graph = graph
        self._cache: dict[str, _Entry] = {}

    async def resolve(self, principal: CallerPrincipal) -> CallerPrincipal:
        if principal.group_ids:
            return principal
        cached = self._cache.get(principal.oid)
        if cached and time.monotonic() - cached.fetched_at < self._settings.group_cache_seconds:
            return principal.with_groups(cached.groups)

        groups = await self._graph.transitive_group_ids(principal.raw_token)
        self._cache[principal.oid] = _Entry(groups=groups, fetched_at=time.monotonic())
        return principal.with_groups(groups)

    def invalidate(self, oid: str) -> None:
        self._cache.pop(oid, None)
