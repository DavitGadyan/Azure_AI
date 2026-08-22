"""SQLite + NumPy vector index.

Implements exactly the same contract as the Azure AI Search index, including the ACL
filter and the hybrid vector/keyword scoring, so a test that proves permission
isolation here is testing the same logic that runs in production rather than a
convenient simplification.

Brute-force cosine over a few thousand chunks is milliseconds. It is not the design
for a million; the Azure implementation is, and the seam is the point.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

from app.rag.protocol import Chunk, RetrievedChunk
from app.textutils import content_tokens

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    document_name TEXT NOT NULL,
    web_url TEXT NOT NULL,
    site_id TEXT NOT NULL,
    text TEXT NOT NULL,
    heading_path TEXT NOT NULL DEFAULT '',
    ordinal INTEGER NOT NULL DEFAULT 0,
    last_modified TEXT,
    acl_group_ids TEXT NOT NULL,
    sensitivity TEXT NOT NULL DEFAULT 'internal',
    embedding BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);
"""


class LocalVectorIndex:
    def __init__(self, path: str) -> None:
        self._path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # ---- writes ------------------------------------------------------------
    async def upsert(self, chunks: list[Chunk]) -> int:
        rows = [
            (
                chunk.id,
                chunk.document_id,
                chunk.document_name,
                chunk.web_url,
                chunk.site_id,
                chunk.text,
                chunk.heading_path,
                chunk.ordinal,
                chunk.last_modified.isoformat() if chunk.last_modified else None,
                json.dumps(list(chunk.acl_group_ids)),
                chunk.sensitivity,
                np.asarray(chunk.embedding, dtype=np.float32).tobytes(),
            )
            for chunk in chunks
        ]
        self._conn.executemany(
            "INSERT OR REPLACE INTO chunks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows
        )
        self._conn.commit()
        return len(rows)

    async def delete_document(self, document_id: str) -> int:
        cursor = self._conn.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
        self._conn.commit()
        return int(cursor.rowcount)

    async def count(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])

    # ---- reads -------------------------------------------------------------
    async def search(
        self,
        *,
        query: str,
        embedding: list[float],
        allowed_group_ids: frozenset[str],
        top_k: int,
        candidate_k: int,
    ) -> list[RetrievedChunk]:
        if not allowed_group_ids:
            # A caller with no group membership sees nothing. Failing closed here is
            # the difference between a bug and a disclosure.
            return []

        rows = self._conn.execute("SELECT * FROM chunks").fetchall()
        if not rows:
            return []

        query_vector = np.asarray(embedding, dtype=np.float32)
        query_terms = Counter(content_tokens(query))

        # Document frequency for the keyword half of the hybrid score.
        doc_frequency: Counter[str] = Counter()
        row_tokens: dict[str, Counter[str]] = {}
        permitted: list[sqlite3.Row] = []
        for row in rows:
            acl = set(json.loads(row["acl_group_ids"]))
            if not acl & allowed_group_ids:
                continue  # the ACL filter — applied before anything is ranked
            permitted.append(row)
            counts = Counter(content_tokens(row["text"]))
            row_tokens[row["id"]] = counts
            for term in counts:
                doc_frequency[term] += 1

        if not permitted:
            return []

        total_docs = len(permitted)
        results: list[RetrievedChunk] = []
        for row in permitted:
            stored = np.frombuffer(row["embedding"], dtype=np.float32)
            denominator = float(np.linalg.norm(stored) * np.linalg.norm(query_vector))
            vector_score = float(np.dot(stored, query_vector) / denominator) if denominator else 0.0

            counts = row_tokens[row["id"]]
            length = sum(counts.values()) or 1
            keyword_score = 0.0
            for term, query_count in query_terms.items():
                if term not in counts:
                    continue
                idf = math.log(1 + total_docs / (1 + doc_frequency[term]))
                keyword_score += query_count * (counts[term] / length) * idf

            # Reciprocal-style blend: the vector half finds paraphrase, the keyword
            # half keeps exact policy terms ("per diem", "Band 5") from being lost.
            combined = 0.65 * vector_score + 0.35 * min(keyword_score, 1.0)
            if combined <= 0:
                continue
            results.append(
                RetrievedChunk(
                    chunk=_row_to_chunk(row),
                    score=combined,
                    vector_score=vector_score,
                    keyword_score=keyword_score,
                )
            )

        results.sort(key=lambda item: item.score, reverse=True)
        return results[: min(top_k, candidate_k)]

    async def close(self) -> None:
        self._conn.close()


def _row_to_chunk(row: sqlite3.Row) -> Chunk:
    return Chunk(
        id=row["id"],
        document_id=row["document_id"],
        document_name=row["document_name"],
        web_url=row["web_url"],
        site_id=row["site_id"],
        text=row["text"],
        heading_path=row["heading_path"],
        ordinal=row["ordinal"],
        last_modified=(
            datetime.fromisoformat(row["last_modified"]) if row["last_modified"] else None
        ),
        acl_group_ids=tuple(json.loads(row["acl_group_ids"])),
        sensitivity=row["sensitivity"],
        embedding=[],
    )
