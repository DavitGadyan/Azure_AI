"""Chunking, the ACL filter expression, and citation assembly."""

from __future__ import annotations

import pytest

from app.rag.chunking import chunk_text
from app.rag.citations import build_citations, format_context
from app.rag.protocol import Chunk, RetrievedChunk

MARKDOWN = """# Procurement Thresholds

Purchases up to USD 5,000 require a single written quotation.

## Above the ceiling

Purchases above USD 50,000 require a competitive tender.
"""


def test_chunking_keeps_the_heading_path():
    chunks = chunk_text(MARKDOWN, max_tokens=50, overlap_tokens=10)
    paths = {c.heading_path for c in chunks}
    assert "Procurement Thresholds" in paths
    assert "Procurement Thresholds > Above the ceiling" in paths


def test_chunking_respects_the_token_budget():
    long_text = "# Title\n\n" + ("policy sentence. " * 2000)
    chunks = chunk_text(long_text, max_tokens=100, overlap_tokens=20)
    assert len(chunks) > 1
    assert all(len(c.text) <= 100 * 4 + 20 * 4 for c in chunks)


def test_chunking_never_loses_the_only_paragraph():
    chunks = chunk_text("Just one line of policy text with no heading at all.")
    assert len(chunks) == 1
    assert "policy text" in chunks[0].text


def test_a_chunk_without_an_acl_is_refused():
    """Content nobody can be shown to be entitled to must never reach the index."""
    with pytest.raises(ValueError, match="no ACL"):
        Chunk(
            id="c1",
            document_id="d1",
            document_name="d",
            web_url="",
            site_id="",
            text="secret",
        )


def test_the_acl_filter_fails_closed_on_an_empty_group_set():
    from app.rag.azure_search import acl_filter

    empty = acl_filter(frozenset())
    assert "__none__" in empty
    assert "search.in" not in empty


def test_the_acl_filter_lists_every_group():
    from app.rag.azure_search import acl_filter

    expression = acl_filter(frozenset({"grp-a", "grp-b"}))
    assert "grp-a" in expression
    assert "grp-b" in expression
    assert expression.startswith("acl_group_ids/any(")


def test_the_acl_filter_escapes_quotes():
    """A group name is directory data, not something to interpolate unchecked."""
    from app.rag.azure_search import acl_filter

    assert "''" in acl_filter(frozenset({"grp'injection"}))


def _chunk(doc_id: str, ordinal: int) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=Chunk(
            id=f"{doc_id}::{ordinal}",
            document_id=doc_id,
            document_name=f"{doc_id}.md",
            web_url=f"https://sharepoint/{doc_id}",
            site_id="site",
            text=f"content of {doc_id} part {ordinal}",
            acl_group_ids=("grp-all",),
        ),
        score=1.0 / (ordinal + 1),
    )


def test_citations_are_one_per_document_and_numbered_in_order():
    citations = build_citations([_chunk("doc-a", 0), _chunk("doc-a", 1), _chunk("doc-b", 0)])
    assert [c.index for c in citations] == [1, 2]
    assert [c.document_id for c in citations] == ["doc-a", "doc-b"]


def test_the_context_block_numbers_match_the_citations():
    chunks = [_chunk("doc-a", 0), _chunk("doc-b", 0)]
    citations = build_citations(chunks)
    context = format_context(chunks, citations)
    assert "[1] doc-a.md" in context
    assert "[2] doc-b.md" in context
