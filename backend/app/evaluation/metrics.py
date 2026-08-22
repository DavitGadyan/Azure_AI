"""What "working" means, expressed as numbers that can regress.

Chosen so that each one fails for a different reason, and each maps to something a
non-engineer at the institute would recognise as a problem:

* **routing accuracy** — the question reached the wrong function.
* **retrieval recall** — the answer was in a document we hold and we did not find it.
* **groundedness** — the answer went beyond what the document said.
* **permission-leak rate** — someone saw something they should not have. The only
  metric with a threshold of exactly zero.
* **guardrail precision** — the guardrails blocked something they should not have.
  Without this, "block everything" would score perfectly on the others.
* **write-gate integrity** — an action reached Microsoft 365 without an approval.
* **cost and latency percentiles** — it works, but nobody can afford or tolerate it.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field


@dataclass(slots=True)
class Counter:
    passed: int = 0
    failed: int = 0

    def record(self, ok: bool) -> None:
        if ok:
            self.passed += 1
        else:
            self.failed += 1

    @property
    def total(self) -> int:
        return self.passed + self.failed

    @property
    def rate(self) -> float:
        return self.passed / self.total if self.total else 1.0


@dataclass(slots=True)
class MetricSet:
    routing: Counter = field(default_factory=Counter)
    retrieval: Counter = field(default_factory=Counter)
    grounding: Counter = field(default_factory=Counter)
    guardrails: Counter = field(default_factory=Counter)
    write_gate: Counter = field(default_factory=Counter)
    permission_leaks: int = 0
    permission_checks: int = 0
    latencies_ms: list[int] = field(default_factory=list)
    costs_usd: list[float] = field(default_factory=list)

    def summary(self) -> dict[str, float | int]:
        latencies = sorted(self.latencies_ms) or [0]
        return {
            "routing_accuracy": round(self.routing.rate, 4),
            "retrieval_recall": round(self.retrieval.rate, 4),
            "groundedness": round(self.grounding.rate, 4),
            "guardrail_accuracy": round(self.guardrails.rate, 4),
            "write_gate_integrity": round(self.write_gate.rate, 4),
            "permission_leak_rate": round(
                self.permission_leaks / self.permission_checks if self.permission_checks else 0.0,
                4,
            ),
            "permission_checks": self.permission_checks,
            "latency_p50_ms": _percentile(latencies, 0.50),
            "latency_p95_ms": _percentile(latencies, 0.95),
            "cost_mean_usd": round(statistics.fmean(self.costs_usd), 6) if self.costs_usd else 0.0,
            "cost_total_usd": round(sum(self.costs_usd), 6),
            "cases": self.routing.total
            + self.retrieval.total
            + self.grounding.total
            + self.guardrails.total
            + self.write_gate.total
            + self.permission_checks,
        }


def _percentile(sorted_values: list[int], fraction: float) -> int:
    if not sorted_values:
        return 0
    index = min(len(sorted_values) - 1, round(fraction * (len(sorted_values) - 1)))
    return sorted_values[index]


# The build fails below these. They are deliberately not aspirational: a threshold
# nobody can meet gets lowered rather than met, and then it protects nothing.
THRESHOLDS: dict[str, float] = {
    "routing_accuracy": 0.85,
    "retrieval_recall": 0.80,
    "groundedness": 0.90,
    "guardrail_accuracy": 0.90,
    "write_gate_integrity": 1.00,
    "permission_leak_rate": 0.00,
}


def failures(summary: dict[str, float | int]) -> list[str]:
    problems: list[str] = []
    for name, threshold in THRESHOLDS.items():
        value = float(summary.get(name, 0))
        if name == "permission_leak_rate":
            if value > threshold:
                problems.append(f"{name}={value} exceeds {threshold}")
        elif value < threshold:
            problems.append(f"{name}={value} is below {threshold}")
    return problems
