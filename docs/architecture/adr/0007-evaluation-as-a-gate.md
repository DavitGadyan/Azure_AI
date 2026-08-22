# 0007 — Evaluation as a merge gate

**Status.** Accepted.

## Context

An AI system that is not measured drifts. A prompt is edited, a chunk size is tuned, a
model version rolls forward, and quality moves — usually without anyone noticing until
a member of staff acts on a wrong answer.

The common practice is an evaluation notebook run before a release. It is better than
nothing, and it stops being run within two months of the original engineers moving on.

## Decision

Golden datasets in `backend/app/evaluation/datasets/`, run against the real request
path by `python -m app.evaluation`, with thresholds that exit non-zero — wired into CI
so a failing suite blocks a merge.

Two design choices worth stating.

**It measures the system, not the model.** Routing accuracy, retrieval recall,
groundedness, guardrail accuracy, write-gate integrity and permission-leak rate are
all properties of this application. A model benchmark would not have caught any of the
regressions found while building it.

**The deterministic suites gate; the model-judged suites report.** Against the local
deterministic model the results are reproducible, so a failure means a real change. An
LLM-as-judge suite varies between runs, and a gate that fails randomly is a gate that
gets bypassed — so it runs nightly against Azure and opens an issue instead.

The permission-leak threshold is exactly zero, and a test deliberately breaks the ACL
pre-filter to prove the harness notices.

## Consequences

Good:

- quality is a trend with a gate rather than an opinion;
- the guarantee survives the people who built it, which is the actual handover
  requirement;
- the report is the artefact that goes into the monthly transparency report.

Costs:

- datasets need maintaining as the corpus grows; a stale dataset measures the past;
- thresholds are set where the system currently performs, so they need raising
  deliberately rather than left as a floor nobody revisits.

## Revisit if

The datasets stop reflecting what staff actually ask. The fix is to seed them from
real questions — with the appropriate data protection review first.
