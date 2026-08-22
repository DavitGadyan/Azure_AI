# ILRI Corporate AI Architecture — reference implementation

A multi-agent corporate assistant over Microsoft 365 and Azure OpenAI, built to the
Terms of Reference for ILRI Workstream B.

Every answer is retrieved in the signed-in user's own permission context, cited to a
document they can open, and checked for grounding before it is shown. Nothing is
written to a system of record without a person approving the specific action.

```bash
git clone <this repo> && cd Azure_AI
docker compose up --build          # http://localhost:3000
```

No Azure subscription. No tenant. No secrets. No network egress.

Ports 3000 and 8000 must be free. Override with `BACKEND_PORT` / `FRONTEND_PORT` if
something else on the machine already has them.

---

## What it does

| | |
|---|---|
| **Asks** | A staff question is routed to the function that owns it — People & Culture, Finance & Procurement, Research, IDDT — and answered from institute documents with citations. |
| **Refuses** | If nothing the user may read supports an answer, it says so. It does not summarise the least-unrelated document. |
| **Protects** | Retrieval is filtered by the caller's Entra groups three separate times. The measured permission-leak rate is zero, and CI fails if it is anything else. |
| **Waits** | Anything that would send, book or file becomes a proposed action with a rendered preview, and waits for a human decision. |
| **Proves** | Traces, an append-only audit trail, cost per user and per function, and an evaluation harness that gates the merge. |

## Why it is built this way

Eight decisions are recorded in [`docs/architecture/adr/`](docs/architecture/adr/).
The four that matter most:

- **[Delegated access, not application permissions.](docs/architecture/adr/0002-on-behalf-of-not-app-permissions.md)**
  The service holds no application permissions on user data. Every Graph call is made
  as the user, so Microsoft 365 enforces their existing permissions server-side —
  a platform guarantee rather than a code review.
- **[Three-layer permission-aware retrieval.](docs/architecture/adr/0003-permission-aware-retrieval.md)**
  ACL pre-filter at the index, post-check in process, late-bind through Graph before
  anything is shown. No single piece of code has to be correct.
- **[The write gate is a type, not a prompt.](docs/architecture/adr/0004-human-in-the-loop-writes.md)**
  A prompt is a request; a type is a constraint — and a retrieved document cannot argue
  with a type.
- **[Evaluation gates the merge.](docs/architecture/adr/0007-evaluation-as-a-gate.md)**
  Golden datasets run against the real request path with thresholds that fail the
  build. This is what makes handover real.

## Try the three things that matter

With the stack running:

**Permissions.** Ask "what are the 2026 salary bands?" as Amina (Research) — nothing
found. Switch to Daniel (People & Culture) with the user picker and ask again — a cited
answer. Same question, same corpus, different entitlement.

**The write gate.** Ask "email my manager the leave carry-over rules". Nothing is sent.
Open **Review**, read the message exactly as it would arrive, approve it, and watch the
audit trail record both identities.

**The architecture.** Open **Architecture** and press *Guided tour*. Twenty-two stops
through the pipeline, each explaining what a component does, why it exists, what it
saves and what staff feel. It renders with the backend stopped.

## Verify it

```bash
make setup     # both toolchains
make check     # ruff, mypy --strict, 94 tests with a coverage gate, frontend types + tests
make eval      # 43 evaluation cases against the real request path, with thresholds
```

Current state on this machine:

```
93 backend tests passed · mypy strict clean · ruff clean
43 frontend tests passed (architecture invariants + SSE framing)
43 evaluation cases passed · permission_leak_rate 0.0 · write_gate_integrity 1.0
```

## Layout

```
backend/    FastAPI service — auth, Graph, retrieval, agents, guardrails, approvals, evaluation
frontend/   Next.js console — ask, review, operate, and the 3D architecture explorer
infra/      Bicep: resources, role assignments, no keys anywhere
docs/       architecture (ADRs, threat model, data protection), operations, handover, proposal
.github/    CI with the evaluation gate, nightly evaluation, OIDC deployment
```

Start with [`docs/architecture/overview.md`](docs/architecture/overview.md), then the
`/architecture` route, then
[`backend/app/orchestration/orchestrator.py`](backend/app/orchestration/orchestrator.py)
— one file, the whole run.

## Local and Azure

Every external dependency sits behind a Protocol with two implementations
([ADR 0001](docs/architecture/adr/0001-dual-mode-providers.md)):

| | `APP_ENV=local` | `APP_ENV=azure` |
|---|---|---|
| Identity | Development token, same validation path | Entra ID, on-behalf-of |
| Microsoft 365 | Fixture tenant, real ACL enforcement | Microsoft Graph, as the user |
| Model | Deterministic, extractive | Azure OpenAI |
| Index | SQLite + NumPy, same filter semantics | Azure AI Search |
| Secrets | Process environment | Key Vault via managed identity |

The local implementations are not stubs. The fake Graph enforces the fixture tenant's
permissions exactly as Microsoft 365 does, because a fake that returned everything
would make the permission tests pass here and fail in production.

## Requirements

Python 3.12 · Node 20.16+ · Docker · Azure CLI (for deployment only)

## Status, stated plainly

This is a reference implementation. It runs, it is tested, and the permission model is
measured. It has served no real users. The Teams surface is designed but not built, and
French and Swahili intake is implemented behind a flag that is deliberately off because
there is no evaluation dataset in those languages
([ADR 0008](docs/architecture/adr/0008-multilingual-intake.md)). All three are labelled
on the architecture page rather than left to be discovered.

## Licence

[Add before publishing.] Everything ILRI-specific under an engagement would be
delivered in editable form in an ILRI-approved repository, per ToR §10.
