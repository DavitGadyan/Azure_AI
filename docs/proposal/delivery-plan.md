# What is realistically deliverable to 31 December 2026

Required by §13. Written against the structure ILRI actually uses: modular call-offs
within an approved ceiling of USD 50,000, indicatively up to two days per week (§6).

## The arithmetic first

The panel is scoring value for money against a fixed ceiling, so the division should be
theirs to check rather than to do.

| | |
|---|---|
| Ceiling to 31 Dec 2026 | USD 50,000 |
| Blended rate | [RATE] USD/hour |
| Total hours | [50,000 ÷ RATE] |
| Indicative rate of work | up to 2 days/week ≈ 16 hours/week |
| Weeks of engagement | [hours ÷ 16] |
| Start date | [DATE] |

Two things the panel will look for and should be said explicitly:

- the ceiling is not a commitment to spend (§6), so this plan is ordered by value, not
  padded to fit;
- capacity development hours are inside this envelope, not additional to it.

## Sequenced call-offs

Each is a candidate task under §5 — the provider proposes team, effort, rates,
timeline, deliverables, dependencies and acceptance criteria, and the task is locked
before work starts. Sizes are indicative until scoped with IDDT.

### 1. Foundation — environment and identity · [S]

App registrations and delegated scopes with admin consent; federated credentials for
both the on-behalf-of exchange and the deployment pipeline; Bicep deployment into
ILRI's subscription; search index schema; CI running green in ILRI's repository.

**Accepted when** an authenticated request reaches a deployed service in ILRI's tenant,
returns a Graph result in the caller's own context, and IDDT has performed a rollback.

### 2. First function, end to end · [M]

The highest-volume question category — likely People & Culture or IDDT support — with
its real corpus. Ingestion with real ACLs; the evaluation dataset built from real
questions IDDT has actually received; the approval queue in use by real reviewers.

**Accepted when** staff in a pilot group get cited answers, the permission suite passes
against the real corpus with a leak rate of zero, and there is a measured baseline for
routing accuracy and retrieval recall.

### 3. Capacity development kick-off · [S, in parallel]

Named participants, the assessment, and target 1 met: every participant runs the whole
system locally, unaided.

**Accepted when** the plan is signed off and the first monthly report is submitted.

### 4. Second and third functions · [M]

The recipe applied twice more, the second time by an ILRI engineer with us reviewing.

**Accepted when** an agent added by ILRI is merged through the CI gate, including its
evaluation cases.

### 5. Operations hardening · [S–M]

Ingestion on a schedule with change detection; alerting on the permission-leak event,
error rate, latency and cost; cost reporting shaped to the monthly transparency report;
the runbook exercised by IDDT in a live drill rather than read.

**Accepted when** IDDT resolves a seeded incident using the runbook alone.

### 6. Microsoft 365 surface · [M]

A Teams entry point over the same API. Sequenced late deliberately: it is an
integration on a proven foundation, and doing it early would mean building a second
front end onto something not yet measured.

**Accepted when** staff can ask from Teams and receive the same cited answer, with
approvals still flowing through the review queue.

### 7. Contingency and handover consolidation · [S]

Reserved. Something in 1–6 will take longer than scoped; this is where that is absorbed
rather than by cutting the evaluation work. Whatever remains goes to the final handover
review and the quarterly demonstration to leadership.

## Not in this plan, and why

- **French and Swahili intake.** The Terms of Reference phase it after the English
  launch (§3), and it should not be enabled until there are evaluation datasets in
  those languages —
  [ADR 0008](../architecture/adr/0008-multilingual-intake.md). Scoped as a 2027
  candidate.
- **Voice intake.** Same reasoning; the Azure Speech integration is small, the
  evaluation is not.
- **Power Platform integration.** Desirable rather than required (§4), and it should
  follow a measured baseline rather than compete with it.

## Quarterly demonstrations (§7)

Two fall inside this period. Both are demonstrations of the working architecture, not
slides: the live system, the evaluation report for the quarter, and the artifact list.
The `/architecture` explorer exists precisely so that a demonstration to leadership can
show *why* each component is there without requiring the audience to read code.
