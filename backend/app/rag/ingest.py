"""Ingestion: Microsoft 365 documents into the vector index, ACLs attached.

Run as a job rather than on the request path, because embedding a corporate document
set is minutes of work and a user asking a question should not wait for it. The job
is idempotent — chunk ids are derived from the document id and ordinal — so it can be
re-run after a failure without duplicating content.

The ACL is copied from the source at ingest time and re-checked at query time. Both
are needed: the copy makes the filter cheap, the re-check makes it correct.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.integrations.graph.protocol import DriveItem
from app.llm.protocol import EmbeddingModel
from app.observability.logging import get_logger
from app.rag.chunking import chunk_text
from app.rag.protocol import Chunk, VectorIndex

logger = get_logger(__name__)


def _contextualise(heading_path: str, text: str) -> str:
    """Put the heading back on the chunk.

    The splitter lifts headings into ``heading_path`` as metadata, which is right for
    display and wrong for search: the entity a section is *about* is usually only
    named in its heading. A chunk of the salary policy that never contains the words
    "Salary Bands 2026" cannot be found by someone asking for the salary bands. So the
    heading is prefixed back onto the indexed text, where both the embedding and the
    keyword pass can see it.
    """
    if not heading_path:
        return text
    return f"{heading_path}\n\n{text}"


@dataclass(frozen=True, slots=True)
class IngestReport:
    documents: int
    chunks: int
    skipped: int
    errors: list[str]


@dataclass(frozen=True, slots=True)
class SourceDocument:
    item: DriveItem
    body: str


class Ingestor:
    def __init__(self, settings: Settings, index: VectorIndex, embeddings: EmbeddingModel) -> None:
        self._settings = settings
        self._index = index
        self._embeddings = embeddings

    async def ingest(
        self, documents: list[SourceDocument], *, batch_size: int = 32
    ) -> IngestReport:
        chunks: list[Chunk] = []
        skipped = 0
        errors: list[str] = []

        for document in documents:
            if not document.item.acl_group_ids:
                # Refusing beats guessing. A document whose permissions we cannot
                # establish is left out of the index and reported.
                skipped += 1
                errors.append(f"{document.item.id}: no ACL on source item, not indexed")
                continue
            for piece in chunk_text(
                document.body,
                max_tokens=self._settings.chunk_tokens,
                overlap_tokens=self._settings.chunk_overlap_tokens,
            ):
                chunks.append(
                    Chunk(
                        id=f"{document.item.id}::{piece.ordinal}",
                        document_id=document.item.id,
                        document_name=document.item.name,
                        web_url=document.item.web_url,
                        site_id=document.item.site_id,
                        text=_contextualise(piece.heading_path, piece.text),
                        heading_path=piece.heading_path,
                        ordinal=piece.ordinal,
                        last_modified=document.item.last_modified,
                        acl_group_ids=document.item.acl_group_ids,
                    )
                )

        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            vectors = await self._embeddings.embed([c.text for c in batch])
            for chunk, vector in zip(batch, vectors, strict=True):
                chunk.embedding = vector
            await self._index.upsert(batch)

        logger.info(
            "ingest.complete",
            documents=len(documents) - skipped,
            chunks=len(chunks),
            skipped=skipped,
        )
        return IngestReport(
            documents=len(documents) - skipped,
            chunks=len(chunks),
            skipped=skipped,
            errors=errors,
        )


async def ingest_fixture_corpus(
    settings: Settings, index: VectorIndex, embeddings: EmbeddingModel
) -> IngestReport:
    """Load the local fixture tenant. Used by local startup, tests and evaluations."""
    from app.integrations.graph.fixtures import DOCUMENTS

    return await Ingestor(settings, index, embeddings).ingest(
        [SourceDocument(item=d.item, body=d.body) for d in DOCUMENTS]
    )
