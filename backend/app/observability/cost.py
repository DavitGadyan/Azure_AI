"""Token and cost accounting.

The Terms of Reference ask for usage monitoring and cost controls, which means three
distinct things and this module does all three:

* **measure** — every model call is priced from a table in configuration, attributed
  to a user and a function, and recorded;
* **cap a run** — a single conversation cannot spend more than ``max_run_cost_usd``;
  the orchestrator checks the budget between steps and stops cleanly rather than
  looping until something times out;
* **cap a day** — a user's daily spend is capped too, and the guard degrades to the
  cheaper deployment before it refuses, because a slower answer beats no answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.config import ModelPrice, Settings
from app.llm.protocol import Usage


def price_usd(prices: dict[str, ModelPrice], model: str, usage: Usage) -> float:
    price = prices.get(model)
    if price is None:
        # An unpriced deployment is a configuration error, not a free one. Charging a
        # conservative default keeps the budget guard honest until the table is fixed.
        price = ModelPrice(prompt=5.0, completion=15.0)
    return (
        usage.prompt_tokens * price.prompt + usage.completion_tokens * price.completion
    ) / 1_000_000


@dataclass(slots=True)
class RunBudget:
    """The spend envelope for a single conversation turn."""

    max_tokens: int
    max_cost_usd: float
    usage: Usage = field(default_factory=Usage)
    cost_usd: float = 0.0
    degraded: bool = False

    def record(self, prices: dict[str, ModelPrice], model: str, usage: Usage) -> float:
        cost = price_usd(prices, model, usage)
        self.usage = self.usage + usage
        self.cost_usd += cost
        return cost

    @property
    def exhausted(self) -> bool:
        return self.usage.total >= self.max_tokens or self.cost_usd >= self.max_cost_usd

    @property
    def nearly_exhausted(self) -> bool:
        return self.cost_usd >= self.max_cost_usd * 0.6

    def remaining_usd(self) -> float:
        return max(0.0, self.max_cost_usd - self.cost_usd)


class CostMeter:
    """Per-user daily spend. In Azure the rollup is persisted; this is the live view."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._daily: dict[tuple[str, str], float] = {}

    def new_run(self) -> RunBudget:
        return RunBudget(
            max_tokens=self._settings.max_run_tokens,
            max_cost_usd=self._settings.max_run_cost_usd,
        )

    def record(self, *, oid: str, day: str, model: str, usage: Usage) -> float:
        cost = price_usd(self._settings.prices, model, usage)
        self._daily[(oid, day)] = self._daily.get((oid, day), 0.0) + cost
        return cost

    def spent_today(self, *, oid: str, day: str) -> float:
        return self._daily.get((oid, day), 0.0)

    def deployment_for(self, *, oid: str, day: str) -> str:
        """Degrade before refusing: a cheaper model, then a hard stop."""
        spent = self.spent_today(oid=oid, day=day)
        if spent >= self._settings.daily_user_cost_usd:
            raise BudgetExceeded(
                f"daily budget of ${self._settings.daily_user_cost_usd:.2f} reached"
            )
        if spent >= self._settings.daily_user_cost_usd * 0.75:
            return self._settings.cheap_chat_deployment
        return self._settings.chat_deployment


class BudgetExceeded(Exception):
    """The caller has spent their allowance. Surfaced to the user, not swallowed."""
