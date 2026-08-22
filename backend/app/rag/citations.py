"""Citations, and the rule that an answer without one is not an answer.

Every claim the assistant makes about institute policy has to be traceable to a
document the user can open. The citation carries the SharePoint URL so they can check
it in one click — which is what turns "the assistant said" into "the policy says".
"""

from __future__ import annotations

from dataclasses import dataclass

from app.rag.protocol import RetrievedChunk


@dataclass(frozen=True, slots=True)
class Citation:
    index: int
    document_id: str
    title: str
    url: str
    snippet: str
    heading_path: str = ""
    score: float = 0.0

    def as_dict(self) -> dict[str, object]:
        return {
            "index": self.index,
            "document_id": self.document_id,
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "heading_path": self.heading_path,
            "score": round(self.score, 4),
        }


def build_citations(chunks: list[RetrievedChunk], *, snippet_chars: int = 320) -> list[Citation]:
    """One citation per source document, numbered in the order the model sees them."""
    citations: list[Citation] = []
    seen: dict[str, int] = {}
    for retrieved in chunks:
        chunk = retrieved.chunk
        if chunk.document_id in seen:
            continue
        index = len(citations) + 1
        seen[chunk.document_id] = index
        citations.append(
            Citation(
                index=index,
                document_id=chunk.document_id,
                title=chunk.document_name,
                url=chunk.web_url,
                snippet=chunk.text.strip()[:snippet_chars],
                heading_path=chunk.heading_path,
                score=retrieved.score,
            )
        )
    return citations


def format_context(chunks: list[RetrievedChunk], citations: list[Citation]) -> str:
    """The passage block handed to the model, numbered to match the citations."""
    by_document = {c.document_id: c.index for c in citations}
    blocks: list[str] = []
    for retrieved in chunks:
        chunk = retrieved.chunk
        index = by_document.get(chunk.document_id, 0)
        # The heading is already the first line of the chunk text (see rag.ingest), so
        # repeating it here would duplicate it in the passage the model reads.
        blocks.append(f"[{index}] {chunk.document_name}\n{chunk.text.strip()}")
    return "\n\n".join(blocks)
