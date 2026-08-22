"""Rendering an evaluation run for people rather than for a parser.

The Markdown report is the artefact that goes into the monthly transparency report,
so it leads with what failed and names the case, rather than opening with a green
percentage nobody can act on.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.evaluation.metrics import THRESHOLDS


def to_markdown(report: dict[str, Any]) -> str:
    metrics = report["metrics"]
    problems = report["threshold_failures"]

    lines = [
        "# Evaluation report",
        "",
        f"Run at {report['started_at']} · {report['duration_seconds']}s · "
        f"{report['passed']} passed, {report['failed']} failed",
        "",
    ]

    if problems:
        lines += ["## Thresholds not met", ""]
        lines += [f"- {problem}" for problem in problems]
        lines += [""]
    else:
        lines += ["All thresholds met.", ""]

    lines += ["## Metrics", "", "| Metric | Value | Threshold |", "|---|---:|---:|"]
    for name, value in metrics.items():
        threshold = THRESHOLDS.get(name)
        lines.append(
            f"| {name.replace('_', ' ')} | {value} | "
            f"{threshold if threshold is not None else '—'} |"
        )

    failed = [case for case in report["cases"] if not case["passed"]]
    if failed:
        lines += ["", "## Failing cases", "", "| Case | Suite | Detail |", "|---|---|---|"]
        for case in failed:
            lines.append(f"| {case['id']} | {case['suite']} | {case['detail']} |")

    by_suite: dict[str, list[bool]] = {}
    for case in report["cases"]:
        by_suite.setdefault(case["suite"], []).append(case["passed"])
    lines += ["", "## Suites", "", "| Suite | Passed | Total |", "|---|---:|---:|"]
    for suite, results in sorted(by_suite.items()):
        lines.append(f"| {suite} | {sum(results)} | {len(results)} |")

    return "\n".join(lines) + "\n"


def write_reports(report: dict[str, Any], directory: Path) -> tuple[Path, Path]:
    import json

    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "evaluation.json"
    markdown_path = directory / "evaluation.md"
    json_path.write_text(json.dumps(report, indent=2))
    markdown_path.write_text(to_markdown(report))
    return json_path, markdown_path
