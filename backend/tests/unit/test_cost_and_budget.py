"""Cost accounting and the budget guard."""

from __future__ import annotations

import pytest

from app.config import ModelPrice, Settings
from app.llm.protocol import Usage
from app.observability.cost import BudgetExceeded, CostMeter, RunBudget, price_usd


def test_pricing_uses_the_configured_table():
    prices = {"gpt-4o": ModelPrice(prompt=2.5, completion=10.0)}
    cost = price_usd(prices, "gpt-4o", Usage(prompt_tokens=1_000_000, completion_tokens=100_000))
    assert cost == pytest.approx(2.5 + 1.0)


def test_an_unpriced_model_is_charged_conservatively_not_free():
    """A missing price must not silently disable the budget guard."""
    assert price_usd({}, "mystery-deployment", Usage(1_000_000, 0)) > 0


def test_a_run_budget_stops_when_the_cost_ceiling_is_reached():
    budget = RunBudget(max_tokens=100_000, max_cost_usd=0.10)
    prices = {"gpt-4o": ModelPrice(prompt=2.5, completion=10.0)}

    budget.record(prices, "gpt-4o", Usage(prompt_tokens=10_000, completion_tokens=1_000))
    assert not budget.exhausted

    budget.record(prices, "gpt-4o", Usage(prompt_tokens=1_000_000, completion_tokens=0))
    assert budget.exhausted


def test_a_run_budget_stops_when_the_token_ceiling_is_reached():
    budget = RunBudget(max_tokens=100, max_cost_usd=100.0)
    budget.record({}, "local-echo", Usage(prompt_tokens=200, completion_tokens=0))
    assert budget.exhausted


def test_the_daily_guard_degrades_before_it_refuses():
    settings = Settings(app_env="local", daily_user_cost_usd=1.0)
    meter = CostMeter(settings)
    day = "2026-08-19"

    assert meter.deployment_for(oid="u-1", day=day) == settings.chat_deployment

    meter.record(oid="u-1", day=day, model="gpt-4o", usage=Usage(prompt_tokens=320_000))
    assert meter.spent_today(oid="u-1", day=day) == pytest.approx(0.8)
    assert meter.deployment_for(oid="u-1", day=day) == settings.cheap_chat_deployment

    meter.record(oid="u-1", day=day, model="gpt-4o", usage=Usage(prompt_tokens=200_000))
    with pytest.raises(BudgetExceeded):
        meter.deployment_for(oid="u-1", day=day)


def test_spend_is_tracked_per_user_not_globally():
    meter = CostMeter(Settings(app_env="local"))
    meter.record(oid="u-1", day="2026-08-19", model="gpt-4o", usage=Usage(prompt_tokens=100_000))
    assert meter.spent_today(oid="u-2", day="2026-08-19") == 0.0
