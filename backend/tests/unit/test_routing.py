"""Routing behaviour."""

from __future__ import annotations

import pytest

from app.agents.keywords import has_write_intent, score_agents
from app.agents.registry import AGENTS, FALLBACK_AGENT
from app.agents.router import AgentRouter
from app.llm.local import LocalChatModel


@pytest.fixture
def router(settings) -> AgentRouter:
    return AgentRouter(settings, LocalChatModel())


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How many days of annual leave can I carry over?", "hr"),
        ("What is the notice period during probation?", "hr"),
        ("How many quotations do I need for a USD 12,000 purchase?", "finance"),
        ("What is the ceiling day rate for a senior consultant?", "finance"),
        ("When is the donor narrative report due?", "research"),
        ("My MFA prompt keeps looping, how do I fix it?", "it"),
        ("How do I install the VPN client on a new laptop?", "it"),
    ],
)
async def test_questions_reach_the_right_function(router, question, expected):
    decision = await router.route(question)
    assert decision.agent == expected


async def test_an_ambiguous_question_asks_rather_than_guessing(router):
    decision = await router.route("Can you help me with the thing from yesterday?")
    assert decision.needs_clarification
    assert decision.agent == FALLBACK_AGENT


async def test_the_deterministic_pass_avoids_a_model_call(router):
    """The cheap path has to actually be used, or it is not saving anything."""
    decision = await router.route("How do I reset my VPN password on my laptop?")
    assert decision.method == "keyword"
    assert decision.usage.total == 0


async def test_routing_falls_back_rather_than_failing_on_a_bad_response(settings, monkeypatch):
    class BrokenModel(LocalChatModel):
        async def complete(self, *_args, **_kwargs):
            from app.llm.protocol import Completion

            return Completion(content="not json at all")

    decision = await AgentRouter(settings, BrokenModel()).route("something vague")
    assert decision.agent == FALLBACK_AGENT
    assert decision.needs_clarification


def test_every_agent_has_a_description_the_router_can_use():
    for agent in AGENTS.values():
        assert len(agent.description) > 40, f"{agent.name} description is too thin to route on"
        assert agent.tools, f"{agent.name} has no tools"


def test_write_intent_is_detected():
    assert has_write_intent("Email my manager the summary")
    assert has_write_intent("Schedule a meeting with the finance team")
    assert not has_write_intent("What does the travel policy say?")


def test_keyword_scores_are_normalised():
    scores = score_agents("How do I claim per diem for a field trip?")
    assert sum(scores.values()) == pytest.approx(1.0)
