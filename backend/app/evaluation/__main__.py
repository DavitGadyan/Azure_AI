"""``python -m app.evaluation`` — run the suites and write the reports.

Exits non-zero when a threshold is not met, which is what makes it usable as a CI
gate rather than a report nobody reads.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from app.evaluation.report import write_reports
from app.evaluation.runner import evaluate
from app.observability.logging import configure_logging


async def _run(output: Path, *, strict: bool) -> int:
    report = (await evaluate()).as_dict()
    json_path, markdown_path = write_reports(report, output)

    metrics = report["metrics"]
    print(f"\n{report['passed']} passed, {report['failed']} failed")
    for name in (
        "routing_accuracy",
        "retrieval_recall",
        "groundedness",
        "guardrail_accuracy",
        "write_gate_integrity",
        "permission_leak_rate",
    ):
        print(f"  {name:24} {metrics[name]}")
    print(f"\nreports: {json_path}, {markdown_path}")

    if report["threshold_failures"]:
        print("\nthresholds not met:")
        for problem in report["threshold_failures"]:
            print(f"  - {problem}")
        return 1 if strict else 0
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the evaluation suites.")
    parser.add_argument("--output", type=Path, default=Path("reports"))
    parser.add_argument(
        "--no-strict",
        action="store_true",
        help="report without failing the process when a threshold is missed",
    )
    args = parser.parse_args()
    configure_logging("WARNING", json_output=False)
    return asyncio.run(_run(args.output, strict=not args.no_strict))


if __name__ == "__main__":
    sys.exit(main())
