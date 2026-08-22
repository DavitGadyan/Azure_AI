"""The vector index interface, and the chunk that travels through it.

The ACL fields are not metadata bolted on afterwards. ``acl_group_ids`` is part of
the chunk's identity: a chunk that arrives at the index without one is a chunk nobody
can prove is safe to return, so ingestion rejects it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, runtime_checkable


@dataclass(slots=True)
class Chunk:
    id: str
    document_id: str
    document_name: str
    web_url: str
    site_id: str
    text: str
    heading_path: str = ""
    ordinal: int = 0
    last_modified: datetime | None = None
    acl_group_ids: tuple[str, ...] = ()
    sensitivity: str = "internal"
    embedding: list[float] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if not self.acl_group_ids:
            raise ValueError(
                f"chunk {self.id} has no ACL; refusing to index content nobody can be "
                "shown to be entitled to"
            )


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk: Chunk
    score: float
    vector_score: float = 0.0
    keyword_score: float = 0.0


@runtime_checkable
class VectorIndex(Protocol):
    async def upsert(self, chunks: list[Chunk]) -> int: ...

    async def search(
        self,
        *,
        query: str,
        embedding: list[float],
        allowed_group_ids: frozenset[str],
        top_k: int,
        candidate_k: int,
    ) -> list[RetrievedChunk]:
        """Return only chunks whose ACL intersects ``allowed_group_ids``.

        The filter is applied by the index, not by the caller. Filtering after the
        fact would mean the forbidden content had already been ranked, paged and
        possibly logged.
        """
        ...

    async def delete_document(self, document_id: str) -> int: ...

    async def count(self) -> int: ...

    async def close(self) -> None: ...
