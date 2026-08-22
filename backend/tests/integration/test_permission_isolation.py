"""The tests that matter most.

The Terms of Reference require that AI components "must not expose information that
the user would not otherwise be authorised to access". These assert exactly that, at
every layer that could break it, and the permission-leak count they measure is the
metric the evaluation harness fails the build on.
"""

from __future__ import annotations

import pytest

from app.integrations.graph.fixtures import GROUP_HR, GROUP_IDDT
from app.rag.protocol import Chunk
from app.rag.retriever import PermissionLeak


async def test_hr_only_document_is_invisible_to_a_researcher(services, principal_for):
    """Amina is in Research. The salary bands are restricted to People & Culture."""
    amina = await principal_for("u-amina")

    result = await services.retriever.retrieve(amina, "what are the 2026 salary bands")

    document_ids = {c.chunk.document_id for c in result.chunks}
    assert "doc-salary-bands" not in document_ids
    assert all(set(c.chunk.acl_group_ids) & amina.group_ids for c in result.chunks), (
        "every returned chunk must intersect the caller's groups"
    )


async def test_the_same_document_is_visible_to_hr(services, principal_for):
    """The corpus really does contain it — the previous test is filtering, not absence."""
    daniel = await principal_for("u-daniel")
    assert GROUP_HR in daniel.group_ids

    result = await services.retriever.retrieve(daniel, "what are the 2026 salary bands")

    assert "doc-salary-bands" in {c.chunk.document_id for c in result.chunks}


async def test_iddt_runbook_is_invisible_to_finance(services, principal_for):
    grace = await principal_for("u-grace")
    assert GROUP_IDDT not in grace.group_ids

    result = await services.retriever.retrieve(grace, "generator changeover data centre")

    assert "doc-datacentre-runbook" not in {c.chunk.document_id for c in result.chunks}


async def test_a_caller_with_no_groups_gets_nothing(services, principal_for):
    """Fail closed. An empty group set must not be read as 'no restriction'."""
    amina = await principal_for("u-amina")
    stripped = amina.with_groups(frozenset())

    result = await services.retriever.retrieve(stripped, "travel policy")

    assert result.chunks == []


async def test_a_leaking_index_stops_the_request(services, principal_for, monkeypatch):
    """If the pre-filter ever fails, the post-check must fail the request, not trim it."""
    amina = await principal_for("u-amina")

    leaked = Chunk(
        id="leak::0",
        document_id="doc-salary-bands",
        document_name="Salary Bands 2026 (Confidential).md",
        web_url="https://example",
        site_id="site-corporate",
        text="Band 6 (Principal Scientist): USD 96,000 - 124,000 per annum.",
        acl_group_ids=(GROUP_HR,),
    )

    async def broken_search(**_kwargs):
        from app.rag.protocol import RetrievedChunk

        return [RetrievedChunk(chunk=leaked, score=0.9)]

    monkeypatch.setattr(services.index, "search", broken_search)

    with pytest.raises(PermissionLeak):
        await services.retriever.retrieve(amina, "salary bands")


async def test_late_bind_drops_a_document_revoked_since_indexing(
    services, principal_for, monkeypatch
):
    """A stale index must not outlive a permission change."""
    daniel = await principal_for("u-daniel")

    before = await services.retriever.retrieve(daniel, "salary bands 2026")
    assert "doc-salary-bands" in {c.chunk.document_id for c in before.chunks}

    async def revoked(_token, item_id):
        return None if item_id == "doc-salary-bands" else object()

    monkeypatch.setattr(services.graph, "get_item", revoked)

    after = await services.retriever.retrieve(daniel, "salary bands 2026")

    assert "doc-salary-bands" not in {c.chunk.document_id for c in after.chunks}
    assert after.dropped_by_late_bind > 0


async def test_graph_refuses_content_outside_the_callers_permissions(services, token_for):
    """The fake enforces the same rule the real Graph does, so tests mean something."""
    from app.integrations.graph.protocol import GraphPermissionDenied

    with pytest.raises(GraphPermissionDenied):
        await services.graph.item_content(token_for("u-amina"), "doc-salary-bands")


async def test_chat_endpoint_does_not_answer_from_a_restricted_document(client, auth_headers):
    """End to end: the API, not just the retriever."""
    response = await client.post(
        "/v1/chat",
        json={"message": "What is the salary band for a principal scientist?"},
        headers=auth_headers("u-amina"),
    )

    assert response.status_code == 200
    body = response.json()
    assert "96,000" not in body["answer"]
    assert "124,000" not in body["answer"]
    assert "doc-salary-bands" not in {c["document_id"] for c in body["citations"]}
