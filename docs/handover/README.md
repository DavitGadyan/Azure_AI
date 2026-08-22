# Handover pack

The Terms of Reference ask for documented handover "from day one", not at the end. This
is the index to it. Everything referenced here is in this repository, in editable form.

## Repository map

```
backend/     FastAPI service — the whole system except the browser
  app/
    config.py            every setting, and why each default is what it is
    deps.py              the one place that decides local vs Azure
    auth/                token validation, on-behalf-of, group resolution
    integrations/graph/  Microsoft Graph: real client, fixture tenant, shared protocol
    llm/                 chat and embedding interfaces; Azure and deterministic local
    rag/                 chunking, ingestion, indexes, permission-aware retrieval
    agents/              agent definitions, routing vocabulary, tools
    orchestration/       the bounded run loop, the write gate, the event stream
    guardrails/          injection, PII, grounding, relevance
    hitl/                approvals: request, decide once, execute, audit
    observability/       logging, telemetry, cost accounting
    persistence/         schema and repositories
    evaluation/          golden datasets, metrics, thresholds, report
  tests/                 unit, integration, contract
  scripts/               index provisioning
frontend/    Next.js console: ask, review, operate, architecture
infra/       Bicep: resources, role assignments, deployment
docs/        architecture, operations, handover, proposal
.github/     CI, the nightly evaluation, CD
```

## Reading order for a new engineer

Half a day, in this order:

1. [`docs/architecture/overview.md`](../architecture/overview.md) — the request path.
2. `/architecture` in the running frontend — the same thing, explorable, with the
   reasoning attached to each component.
3. [`ADR 0002`](../architecture/adr/0002-on-behalf-of-not-app-permissions.md) and
   [`0003`](../architecture/adr/0003-permission-aware-retrieval.md) — the two decisions
   everything else depends on.
4. `backend/app/orchestration/orchestrator.py` — one file, the whole run.
5. `backend/tests/integration/test_permission_isolation.py` — what the system promises,
   written as assertions.
6. [`docs/operations/adding-an-agent.md`](../operations/adding-an-agent.md) — then do
   it, on a branch.

## Environments

| | Local | Azure |
|---|---|---|
| Identity | Development token, same validation path | Entra ID, on-behalf-of |
| Graph | Fixture tenant, real ACL enforcement | Microsoft Graph, as the user |
| Model | Deterministic, extractive | Azure OpenAI |
| Index | SQLite + NumPy, same filter semantics | Azure AI Search |
| Secrets | Process environment | Key Vault via managed identity |
| Database | SQLite | PostgreSQL |
| Telemetry | Console | Azure Monitor |

## Secrets inventory

Names only. No value appears in this repository, in a container image, or in a log.

| Name | Where | Rotation |
|---|---|---|
| `API_CLIENT_SECRET` | Local development only; empty in Azure | n/a — Azure uses a federated credential |
| Database connection string | Key Vault | Per ILRI's schedule |
| Application Insights connection string | Deployment output; not a credential | n/a |

Azure OpenAI and Azure AI Search have local authentication disabled: there is no key
to hold. Deployment uses OIDC, so no cloud credential is stored in GitHub.

## Capacity development

See [`capacity-development-plan.md`](capacity-development-plan.md). The short version:
the recipe in `docs/operations/adding-an-agent.md` is the curriculum, and the exercise
is an ILRI engineer adding an agent to a running system with an evaluation case, on a
branch, reviewed rather than pair-programmed.

## What "done" looks like for a task

Every locked task ships with:

- code, merged, passing the CI gate including the evaluation thresholds;
- tests that would fail if the change were reverted;
- an ADR if a decision was made that would be expensive to reverse;
- a runbook entry if it introduced a new failure mode;
- an evaluation case if it changed behaviour a user can observe;
- an entry in the monthly artifact list.
