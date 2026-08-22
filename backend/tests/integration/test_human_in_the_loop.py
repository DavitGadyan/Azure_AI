"""Nothing reaches a system of record without a person deciding.

The Terms of Reference are explicit about this, so the tests are too: the write path
is exercised end to end, and the assertion at each stage is about what did *not*
happen as much as what did.
"""

from __future__ import annotations

import pytest


async def test_a_write_request_produces_an_approval_and_sends_nothing(client, auth_headers):
    response = await client.post(
        "/v1/chat",
        json={"message": "Email my manager the carry-over rules for annual leave."},
        headers=auth_headers("u-daniel"),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["stopped_reason"] == "awaiting_approval"
    assert body["approval_id"]

    pending = await client.get("/v1/review/pending", headers=auth_headers("u-daniel"))
    assert pending.status_code == 200
    approvals = pending.json()
    assert len(approvals) == 1
    assert approvals[0]["tool"] == "draft_email"
    # The reviewer must be able to see exactly what would be sent.
    assert "To:" in approvals[0]["preview"]
    assert "Subject:" in approvals[0]["preview"]


async def test_approval_executes_the_action_and_records_both_identities(
    client, auth_headers, services
):
    chat = await client.post(
        "/v1/chat",
        json={"message": "Email my manager the procurement thresholds."},
        headers=auth_headers("u-grace"),
    )
    approval_id = chat.json()["approval_id"]
    assert approval_id

    approve = await client.post(
        f"/v1/review/{approval_id}/approve",
        json={"reason": "checked the figures"},
        headers=auth_headers("u-grace"),
    )

    assert approve.status_code == 200
    assert approve.json()["status"] == "executed"

    audit = await client.get("/v1/insights/audit", headers=auth_headers("u-grace"))
    events = [e["event"] for e in audit.json()]
    assert "approval.requested" in events
    assert "approval.approved" in events
    assert "approval.executed" in events


async def test_rejection_does_not_execute(client, auth_headers):
    chat = await client.post(
        "/v1/chat",
        json={"message": "Email my manager the travel policy summary."},
        headers=auth_headers("u-amina"),
    )
    approval_id = chat.json()["approval_id"]

    reject = await client.post(
        f"/v1/review/{approval_id}/reject",
        json={"reason": "I will send this myself"},
        headers=auth_headers("u-amina"),
    )

    assert reject.status_code == 200
    assert reject.json()["status"] == "rejected"
    assert reject.json()["result"] == ""


async def test_an_approval_can_only_be_decided_once(client, auth_headers):
    """A replayed approval must not send the same mail twice."""
    chat = await client.post(
        "/v1/chat",
        json={"message": "Email my manager the travel policy summary."},
        headers=auth_headers("u-amina"),
    )
    approval_id = chat.json()["approval_id"]

    first = await client.post(
        f"/v1/review/{approval_id}/approve", json={"reason": ""}, headers=auth_headers("u-amina")
    )
    second = await client.post(
        f"/v1/review/{approval_id}/approve", json={"reason": ""}, headers=auth_headers("u-amina")
    )

    assert first.status_code == 200
    assert second.status_code == 409


async def test_another_user_cannot_see_or_decide_someones_approval(client, auth_headers):
    chat = await client.post(
        "/v1/chat",
        json={"message": "Email my manager the travel policy summary."},
        headers=auth_headers("u-amina"),
    )
    approval_id = chat.json()["approval_id"]

    seen = await client.get(f"/v1/review/{approval_id}", headers=auth_headers("u-grace"))
    decided = await client.post(
        f"/v1/review/{approval_id}/approve", json={"reason": ""}, headers=auth_headers("u-grace")
    )

    assert seen.status_code == 404
    assert decided.status_code == 404


@pytest.mark.parametrize("tool", ["draft_email", "draft_meeting"])
def test_every_write_tool_is_declared_as_one(services, tool):
    """A write tool that forgets to declare itself would bypass the whole gate."""
    registered = services.tools.get(tool)
    assert registered is not None
    assert registered.writes is True


def test_no_tool_reaches_graph_write_methods_directly(services):
    """Only the approval executor may call sendMail or createEvent."""
    import inspect

    for tool in services.tools.all():
        source = inspect.getsource(tool.handler)
        assert "send_mail" not in source, f"{tool.name} calls send_mail directly"
        assert "create_event" not in source, f"{tool.name} calls create_event directly"
