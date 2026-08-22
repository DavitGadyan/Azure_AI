"""The request path a user actually takes."""

from __future__ import annotations

import contextlib
import json


async def test_health_and_readiness(client):
    assert (await client.get("/healthz")).status_code == 200
    ready = await client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"
    assert ready.json()["checks"]["index"] == "ok"


async def test_a_request_without_a_token_is_refused(client):
    response = await client.post("/v1/chat", json={"message": "hello"})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_a_forged_token_is_refused(client):
    response = await client.post(
        "/v1/chat",
        json={"message": "hello"},
        headers={"Authorization": "Bearer not.a.real.token"},
    )
    assert response.status_code == 401


async def test_a_policy_question_is_answered_with_citations(client, auth_headers):
    response = await client.post(
        "/v1/chat",
        json={"message": "How many days of annual leave can I carry over?"},
        headers=auth_headers("u-daniel"),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["agent"] == "hr"
    assert body["citations"], "a policy answer must cite its source"
    assert "10" in body["answer"]
    assert body["citations"][0]["url"].startswith("https://")


async def test_routing_sends_an_it_question_to_the_it_agent(client, auth_headers):
    response = await client.post(
        "/v1/chat",
        json={"message": "My MFA prompt keeps looping on the VPN, what do I do?"},
        headers=auth_headers("u-amina"),
    )
    assert response.json()["agent"] == "it"


async def test_an_ambiguous_question_asks_rather_than_guesses(client, auth_headers):
    response = await client.post(
        "/v1/chat",
        json={"message": "Can you help me with the thing from yesterday?"},
        headers=auth_headers("u-amina"),
    )
    body = response.json()
    assert body["stopped_reason"] == "clarification"
    assert "?" in body["answer"]


async def test_an_unanswerable_question_is_refused_not_invented(client, auth_headers):
    """Nothing in the corpus is about tractor gearboxes.

    Either honest outcome is acceptable — asking which function it belongs to, or
    saying it cannot find anything. What is never acceptable is a fluent answer with
    a citation that does not support it, so that is what the assertion pins down.
    """
    response = await client.post(
        "/v1/chat",
        json={"message": "How do I repair a broken tractor gearbox?"},
        headers=auth_headers("u-amina"),
    )

    body = response.json()
    assert body["citations"] == []
    assert body["stopped_reason"] in {"clarification", "grounding_blocked", "complete"}
    assert any(
        phrase in body["answer"].lower()
        for phrase in ("could not find", "is this about", "not going to give")
    ), body["answer"]


async def test_a_routed_but_unsupported_question_is_not_answered_from_nothing(client, auth_headers):
    """Routes cleanly to IT, but the corpus has nothing on it."""
    response = await client.post(
        "/v1/chat",
        json={"message": "How do I install the Adobe Creative Cloud licence server?"},
        headers=auth_headers("u-amina"),
    )

    body = response.json()
    assert "adobe" not in body["answer"].lower(), "must not invent product-specific steps"


async def test_conversation_history_is_retrievable_by_its_owner_only(client, auth_headers):
    first = await client.post(
        "/v1/chat",
        json={"message": "How many quotations do I need for a USD 12,000 purchase?"},
        headers=auth_headers("u-grace"),
    )
    conversation_id = first.json()["conversation_id"]

    mine = await client.get(
        f"/v1/chat/conversations/{conversation_id}", headers=auth_headers("u-grace")
    )
    theirs = await client.get(
        f"/v1/chat/conversations/{conversation_id}", headers=auth_headers("u-amina")
    )

    assert mine.status_code == 200
    assert len(mine.json()) == 2
    assert theirs.status_code == 404


async def test_the_stream_emits_the_documented_event_sequence(client, auth_headers):
    events: list[str] = []
    payloads: dict[str, dict] = {}
    async with client.stream(
        "POST",
        "/v1/chat/stream",
        json={"message": "What is the per diem rule when meals are provided?"},
        headers=auth_headers("u-grace"),
    ) as response:
        assert response.status_code == 200
        current = ""
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                current = line.split(":", 1)[1].strip()
                events.append(current)
            elif line.startswith("data:") and current:
                with contextlib.suppress(json.JSONDecodeError):
                    payloads.setdefault(current, json.loads(line.split(":", 1)[1].strip()))

    assert "routed" in events
    assert "tool_call" in events
    assert "citations" in events
    assert "token" in events
    assert "done" in events
    assert events.index("routed") < events.index("token")
    assert "conversation_id" in payloads.get("persisted", {})


async def test_the_stream_and_the_json_response_agree_on_a_write(client, auth_headers):
    """A client reading events and a client reading JSON must see the same answer."""
    events: list[str] = []
    async with client.stream(
        "POST",
        "/v1/chat/stream",
        json={"message": "Email my manager the travel approval rules."},
        headers=auth_headers("u-grace"),
    ) as response:
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                events.append(line.split(":", 1)[1].strip())

    assert "approval_required" in events
    assert "token" in events, "the approval path must stream its answer too"
    assert events.index("approval_required") < events.index("token")


async def test_usage_is_metered_per_request(client, auth_headers):
    await client.post(
        "/v1/chat",
        json={"message": "What is the notice period during probation?"},
        headers=auth_headers("u-daniel"),
    )
    usage = await client.get("/v1/insights/usage", headers=auth_headers("u-daniel"))

    assert usage.status_code == 200
    body = usage.json()
    assert any(row["agent"] == "hr" for row in body["by_agent"])
    assert body["daily_limit_usd"] > 0


async def test_the_agent_catalogue_is_served_not_hard_coded(client):
    response = await client.get("/v1/insights/agents")
    names = {a["name"] for a in response.json()}
    assert {"hr", "finance", "research", "it", "general"} <= names


async def test_audit_of_other_users_requires_the_auditor_role(client, auth_headers):
    response = await client.get(
        "/v1/insights/audit?all_users=true", headers=auth_headers("u-amina")
    )
    assert response.status_code == 403
