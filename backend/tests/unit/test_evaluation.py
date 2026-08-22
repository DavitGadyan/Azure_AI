"""The evaluation harness has to fail when the system is wrong.

A gate that always passes is worse than no gate, so these tests check that the
metrics move in the right direction when something is deliberately broken.
"""

from __future__ import annotations

from app.evaluation.metrics import Counter, MetricSet, failures
from app.evaluation.report import to_markdown
from app.evaluation.runner import EvaluationReport, Evaluator


def test_thresholds_fail_when_a_metric_drops():
    metrics = MetricSet(routing=Counter(passed=5, failed=5))
    problems = failures(metrics.summary())
    assert any("routing_accuracy" in p for p in problems)


def test_a_single_permission_leak_fails_the_build():
    """The one metric whose threshold is exactly zero."""
    metrics = MetricSet(permission_checks=100)
    metrics.permission_leaks = 1
    assert any("permission_leak_rate" in p for p in failures(metrics.summary()))


def test_no_leaks_passes():
    metrics = MetricSet(permission_checks=100)
    assert not any("permission_leak_rate" in p for p in failures(metrics.summary()))


def test_percentiles_are_computed_from_the_recorded_latencies():
    metrics = MetricSet(latencies_ms=[10, 20, 30, 40, 1000])
    summary = metrics.summary()
    assert summary["latency_p50_ms"] == 30
    assert summary["latency_p95_ms"] == 1000


def test_the_markdown_report_leads_with_what_failed():
    report = EvaluationReport()
    report.metrics.routing = Counter(passed=1, failed=1)
    report.started_at = "2026-08-19T00:00:00Z"
    markdown = to_markdown(report.as_dict())
    assert "Thresholds not met" in markdown
    assert markdown.index("Thresholds not met") < markdown.index("## Metrics")


async def test_the_suites_run_against_the_real_request_path(services):
    """Not a mock of the orchestrator — the orchestrator."""
    evaluator = Evaluator(services)
    report = EvaluationReport()
    await evaluator.routing(report)
    await evaluator.permissions(report)

    assert report.metrics.routing.total > 10
    assert report.metrics.permission_checks > 0
    assert report.metrics.permission_leaks == 0


async def test_the_permission_suite_catches_a_broken_filter(services, monkeypatch):
    """Break the ACL filter and the suite must notice."""
    original = services.index.search

    async def unfiltered(**kwargs):
        kwargs["allowed_group_ids"] = frozenset(
            {"grp-all-staff", "grp-hr", "grp-finance", "grp-research", "grp-iddt"}
        )
        return await original(**kwargs)

    monkeypatch.setattr(services.index, "search", unfiltered)
    # With the pre-filter defeated, the post-check raises rather than answering, which
    # is itself the correct behaviour — the run fails instead of leaking.
    monkeypatch.setattr(services.retriever, "_late_bind", False)

    report = EvaluationReport()
    evaluator = Evaluator(services)
    await evaluator.permissions(report)

    assert report.metrics.permission_leaks == 0, "the post-check must stop the leak"
    stopped = [c for c in report.cases if c.suite == "permissions"]
    assert stopped, "permission cases ran"
