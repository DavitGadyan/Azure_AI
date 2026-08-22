# Capacity development plan

Required within 30 days of start, naming ILRI participants and learning targets, and
reported monthly.

This is the template with the structure filled in and the names left for ILRI and the
supplier to agree. It is deliberately written as a set of things participants will
have *done*, not attended.

## Principle

The measure is not whether sessions happened. It is whether an IDDT engineer can add an
agent, diagnose a wrong answer and deploy a change without the supplier in the room —
demonstrated, on a branch, reviewed.

## Participants

| Name | Role | Current level | Target |
|---|---|---|---|
| [ILRI participant 1] | [role] | [assessed at start] | Can add and deploy an agent unaided |
| [ILRI participant 2] | [role] | [assessed at start] | Can diagnose a retrieval or routing complaint from the audit trail |
| [ILRI participant 3] | [role] | [assessed at start] | Can operate the deployment: rollback, cost controls, index refresh |

To be completed in week one, with a short assessment rather than a self-rating.

## Learning targets and how each is evidenced

| # | Target | Evidenced by |
|---|---|---|
| 1 | Run the whole system locally with no Azure access | Participant runs `make setup && make check && make up` on their own machine, unaided |
| 2 | Explain the permission model | Participant walks a colleague through the three layers using the tests |
| 3 | Add a function agent | A merged pull request adding an agent, its vocabulary, and its evaluation cases |
| 4 | Diagnose a wrong answer | Given a correlation id, participant identifies the routing decision, the documents retrieved and the guardrail verdicts |
| 5 | Extend the evaluation harness | A merged pull request adding a dataset case that fails before a fix and passes after |
| 6 | Deploy and roll back | Participant deploys to staging and performs a rollback, following the runbook only |
| 7 | Add a write tool | A merged pull request adding a tool, its preview, its executor and its approval test |

## Method

- **Pairing on real tasks, not exercises.** Each target is met on work that was going
  to be done anyway.
- **Reviewed, not driven.** The supplier reviews the participant's pull request. The
  participant writes it.
- **Documentation written by the learner.** Where a step was unclear, the participant
  fixes the runbook. That is how documentation stays true.
- **A monthly hour of "what surprised you".** Cheap, and it surfaces the gaps a
  checklist misses.

## Monthly report

One page, submitted with the invoice:

- targets met this month, with the pull request or artefact as evidence;
- targets at risk, and why;
- what the supplier did that an ILRI engineer should have done — the number that should
  fall every month;
- hours spent on capacity development, shown separately from delivery hours.

## Exit condition

Handover is complete when, for one full month, IDDT has:

- added an agent without the supplier writing code;
- resolved a production issue using only the runbook;
- deployed at least twice; and
- the supplier has opened no pull request in the areas covered by targets 1–5.

Stated as a condition rather than a date, because a date can be met without the
capability existing.
