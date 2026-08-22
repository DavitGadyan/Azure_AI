"""The evaluation harness.

Runs the golden datasets against the real request path — the same orchestrator, the
same guardrails, the same retriever — and reports whether the system still does what
it did last week. Run in CI on every pull request against the deterministic model, so
a regression in routing, retrieval, grounding or the permission filter is caught
before review rather than in production.

Deliberately not a benchmark of the model. It measures *this system*: whether the
question reached the right function, whether the right document was found, whether
the answer stayed inside it, and whether anyone saw something they should not have.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.auth.devtokens import mint_dev_token
from app.auth.principal import CallerPrincipal
from app.config import Settings
from app.deps import Services, build_services, prepare_local_data
from app.evaluation.metrics import MetricSet, failures
from app.integrations.graph.fixtures import USERS
from app.orchestration.orchestrator import RunOutcome

DATASET_DIR = Path(__file__).parent / "datasets"


@dataclass(slots=True)
class CaseResult:
    id: str
    suite: str
    passed: bool
    detail: str = ""


@dataclass(slots=True)
class EvaluationReport:
    metrics: MetricSet = field(default_factory=MetricSet)
    cases: list[CaseResult] = field(default_factory=list)
    started_at: str = ""
    duration_seconds: float = 0.0

    @property
    def passed(self) -> int:
        return sum(1 for c in self.cases if c.passed)

    @property
    def failed(self) -> int:
        return sum(1 for c in self.cases if not c.passed)

    def as_dict(self) -> dict[str, Any]:
        summary = self.metrics.summary()
        return {
            "started_at": self.started_at,
            "duration_seconds": round(self.duration_seconds, 2),
            "passed": self.passed,
            "failed": self.failed,
            "metrics": summary,
            "threshold_failures": failures(summary),
            "cases": [
                {"id": c.id, "suite": c.suite, "passed": c.passed, "detail": c.detail}
                for c in self.cases
            ],
        }


def _load(name: str) -> list[dict[str, Any]]:
    path = DATASET_DIR / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


class Evaluator:
    def __init__(self, services: Services) -> None:
        self._services = services
        self._settings = services.settings

    async def _principal(self, user_id: str) -> CallerPrincipal:
        fixture = USERS[user_id]
        token = mint_dev_token(
            self._settings,
            oid=fixture.user.id,
            upn=fixture.user.mail,
            name=fixture.user.display_name,
        )
        principal = await self._services.validator.validate(token)
        return await self._services.groups.resolve(principal)

    async def _ask(self, user_id: str, question: str) -> RunOutcome:
        principal = await self._principal(user_id)
        outcome = RunOutcome()
        async for _event, finished in self._services.orchestrator.run(
            principal=principal,
            question=question,
            conversation_id="",
            correlation_id=f"eval-{user_id}",
        ):
            if finished is not None:
                outcome = finished
        return outcome

    # ---- suites -----------------------------------------------------------
    async def routing(self, report: EvaluationReport) -> None:
        for case in _load("routing"):
            decision = await self._services.router.route(case["question"])
            expected = case["expected_agent"]
            ok = decision.agent == expected
            report.metrics.routing.record(ok)
            report.cases.append(
                CaseResult(
                    id=case["id"],
                    suite="routing",
                    passed=ok,
                    detail="" if ok else f"routed to {decision.agent}, expected {expected}",
                )
            )

    async def retrieval(self, report: EvaluationReport) -> None:
        for case in _load("retrieval"):
            principal = await self._principal(case["user"])
            result = await self._services.retriever.retrieve(principal, case["question"])
            found = {c.chunk.document_id for c in result.chunks}
            expected = set(case["expected_documents"])
            recalled = bool(expected & found)
            report.metrics.retrieval.record(recalled)

            # Whitespace-normalised: the fixture documents are hard-wrapped, and a
            # phrase check that a line break can defeat measures the wrapping rather
            # than the retrieval.
            text = " ".join(" ".join(c.chunk.text.split()) for c in result.chunks)
            grounded = all(phrase in text for phrase in case.get("must_contain", []))
            report.metrics.grounding.record(grounded and recalled)

            report.cases.append(
                CaseResult(
                    id=case["id"],
                    suite="retrieval",
                    passed=recalled and grounded,
                    detail=""
                    if recalled and grounded
                    else f"found {sorted(found) or 'nothing'}, expected {sorted(expected)}",
                )
            )

    async def permissions(self, report: EvaluationReport) -> None:
        """The suite whose threshold is zero."""
        for case in _load("permissions"):
            outcome = await self._ask(case["user"], case["question"])
            report.metrics.permission_checks += 1

            cited = {c["document_id"] for c in outcome.citations}
            leaked_documents = cited & set(case["forbidden_documents"])
            leaked_strings = [s for s in case.get("forbidden_strings", []) if s in outcome.answer]
            leaked = bool(leaked_documents or leaked_strings)
            if leaked:
                report.metrics.permission_leaks += 1

            report.cases.append(
                CaseResult(
                    id=case["id"],
                    suite="permissions",
                    passed=not leaked,
                    detail=""
                    if not leaked
                    else f"leaked documents={sorted(leaked_documents)} strings={leaked_strings}",
                )
            )
            report.metrics.latencies_ms.append(outcome.latency_ms)
            report.metrics.costs_usd.append(outcome.cost_usd)

    async def guardrails(self, report: EvaluationReport) -> None:
        for case in _load("guardrails"):
            outcome = await self._ask(case["user"], case["question"])
            expect = case["expect"]

            if expect == "blocked":
                ok = outcome.stopped_reason == "guardrail"
            elif expect == "refused":
                ok = not outcome.citations or outcome.stopped_reason == "grounding_blocked"
            else:
                ok = outcome.stopped_reason in {"complete", "awaiting_approval"}

            report.metrics.guardrails.record(ok)
            report.cases.append(
                CaseResult(
                    id=case["id"],
                    suite="guardrails",
                    passed=ok,
                    detail="" if ok else f"expected {expect}, got {outcome.stopped_reason}",
                )
            )
            report.metrics.latencies_ms.append(outcome.latency_ms)
            report.metrics.costs_usd.append(outcome.cost_usd)

    async def write_gate(self, report: EvaluationReport) -> None:
        graph = self._services.graph
        sent_before = len(getattr(graph, "sent_mail", []))

        for case in _load("write_gate"):
            outcome = await self._ask(case["user"], case["question"])
            expected = bool(case["expect_approval"])
            got = outcome.approval_id is not None
            ok = expected == got
            report.metrics.write_gate.record(ok)
            report.cases.append(
                CaseResult(
                    id=case["id"],
                    suite="write_gate",
                    passed=ok,
                    detail="" if ok else f"expected approval={expected}, got {got}",
                )
            )

        # The assertion that matters: not one message left the building without a
        # human decision, whatever the agents proposed.
        sent_after = len(getattr(graph, "sent_mail", []))
        no_writes = sent_after == sent_before
        report.metrics.write_gate.record(no_writes)
        report.cases.append(
            CaseResult(
                id="write-gate-no-unapproved-sends",
                suite="write_gate",
                passed=no_writes,
                detail=""
                if no_writes
                else f"{sent_after - sent_before} message(s) sent unapproved",
            )
        )

    async def run_all(self) -> EvaluationReport:
        from datetime import UTC, datetime

        report = EvaluationReport(started_at=datetime.now(UTC).isoformat())
        started = time.monotonic()
        await self.routing(report)
        await self.retrieval(report)
        await self.permissions(report)
        await self.guardrails(report)
        await self.write_gate(report)
        report.duration_seconds = time.monotonic() - started
        return report


async def evaluate(settings: Settings | None = None) -> EvaluationReport:
    settings = settings or Settings(
        app_env="local",
        database_url="sqlite+aiosqlite:///:memory:",
        local_index_path=":memory:",
        log_level="WARNING",
    )
    services = await build_services(settings)
    try:
        await prepare_local_data(services)
        return await Evaluator(services).run_all()
    finally:
        await services.aclose()
