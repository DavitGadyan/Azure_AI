"""Structure-aware chunking.

Splitting on a fixed character count severs a policy clause from the threshold it
governs, and a retrieved half-clause is how a confident wrong answer gets produced.
This splitter breaks on Markdown headings first, packs paragraphs up to a token
budget within each section, and records the heading path so a citation can say which
part of which document it came from.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")

# The tokeniser is only needed for budgeting, so the four-characters-per-token
# approximation is used rather than pulling in a model-specific vocabulary.
CHARS_PER_TOKEN = 4


@dataclass(frozen=True, slots=True)
class TextChunk:
    text: str
    heading_path: str
    ordinal: int


def _sections(markdown: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    path: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            sections.append((" > ".join(path), body))
        buffer.clear()

    for line in markdown.splitlines():
        match = _HEADING.match(line)
        if match:
            flush()
            depth = len(match.group(1))
            path = path[: depth - 1]
            path.append(match.group(2).strip())
        else:
            buffer.append(line)
    flush()
    return sections or [("", markdown.strip())]


def chunk_text(
    markdown: str, *, max_tokens: int = 700, overlap_tokens: int = 100
) -> list[TextChunk]:
    max_chars = max_tokens * CHARS_PER_TOKEN
    overlap_chars = overlap_tokens * CHARS_PER_TOKEN
    chunks: list[TextChunk] = []
    ordinal = 0

    for heading_path, body in _sections(markdown):
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        current = ""
        for paragraph in paragraphs:
            candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
            if len(candidate) <= max_chars:
                current = candidate
                continue
            if current:
                chunks.append(TextChunk(current, heading_path, ordinal))
                ordinal += 1
                # Carry the tail forward so a clause split across the boundary is
                # still retrievable from the following chunk.
                current = (current[-overlap_chars:] + "\n\n" + paragraph).strip()
            else:
                current = paragraph
            while len(current) > max_chars:
                chunks.append(TextChunk(current[:max_chars], heading_path, ordinal))
                ordinal += 1
                current = current[max_chars - overlap_chars :]
        if current:
            chunks.append(TextChunk(current, heading_path, ordinal))
            ordinal += 1

    return chunks
