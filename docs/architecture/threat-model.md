# Threat model

Scoped to what is specific about an AI system over corporate data. Ordinary web
application risks are covered by ILRI's existing standards and are not restated here.

Method: STRIDE, applied to the trust boundaries in
[the overview](overview.md), with each threat carrying the control that addresses it
and — where relevant — the residual risk that remains.

## Trust boundaries

1. Browser → API. Crossed by an Entra ID access token.
2. API → Microsoft Graph. Crossed by an on-behalf-of token carrying the user.
3. Retrieved document → model prompt. **The boundary most people miss.**
4. Model output → Microsoft 365. Crossed only by an approved action.

## Threats

### T1 — A user reads a document they are not entitled to

*Spoofing / information disclosure. The highest-impact threat in the system.*

Controls: reads happen as the user (ADR 0002); retrieval filters at the index, checks
again in process, and re-resolves through Graph before showing a passage (ADR 0003);
an empty group set matches nothing; the evaluation harness measures a permission-leak
rate with a threshold of zero, and a test breaks the pre-filter to prove the
post-check catches it.

Residual: the group cache TTL (default 300s) means a permission removed in Entra can
take up to five minutes to reach the pre-filter. Late binding closes the window for
anything actually shown. Accepted, and stated here for the data protection review.

### T2 — A document instructs the assistant

*Elevation of privilege via prompt injection. The realistic version of the "jailbreak"
threat: anyone in the institute can upload a file to SharePoint.*

Controls, in depth and in this order: instruction-shaped text in retrieved passages is
detected and the passage quarantined; retrieval is permission-aware, so a planted
document only reaches people who could already read it; no write executes without
human approval, so the worst outcome of a successful injection is a draft the user
declines. Azure AI Content Safety Prompt Shields runs alongside the patterns in Azure
mode.

Residual: pattern matching is evadable. It is the weakest of the three controls and is
deliberately not the one the guarantee rests on.

### T3 — The assistant sends something the user did not intend

*Tampering with a system of record.*

Controls: write tools cannot execute inline (ADR 0004); the reviewer sees the rendered
artefact, not a summary; an approval can be decided once, so a replayed request cannot
send twice; execution runs in the approver's context and the audit record names both
identities.

### T4 — A confident wrong answer

*Not a STRIDE category, and the most likely to actually happen.*

Controls: answers must cite retrieved passages; the support check verifies the answer's
substantive words appear in what it cited; the relevance check verifies the question's
distinctive words appear in what was retrieved at all; below a score floor, retrieval
reports nothing found rather than returning the least-unrelated document; below a
routing confidence threshold the assistant asks instead of guessing.

Residual: an answer can be grounded in a passage that is out of date. Citations link to
the source so the user can see the modification date.

### T5 — Credentials leak

*Information disclosure.*

Controls: no API keys — Azure OpenAI and AI Search have local authentication disabled
and are reached with a managed identity holding a data-plane role; the on-behalf-of
client uses a federated credential; deployment uses OIDC, so no cloud secret is stored
in GitHub; logs pass through a redaction processor that strips bearer tokens,
credential-shaped strings and email addresses; input containing a credential is
refused rather than processed.

### T6 — Runaway cost

*Denial of service, against the budget rather than the service.*

Controls: per-run caps on steps, tokens, wall clock and dollars; per-user daily caps
that degrade to a cheaper deployment before refusing; an unpriced model is charged a
conservative default so a configuration gap cannot silently disable the guard; usage
is attributed per user and per function.

### T7 — The audit trail is incomplete or itself a disclosure

*Repudiation, and the disclosure risk created by fixing it badly.*

Controls: audit records are append-only by construction — the repository exposes no
update and no delete; every answered request and every approval decision writes an
event; the trail stores document identifiers, never document content; reading another
user's trail requires an application role.

## Not addressed here

- Availability and disaster recovery — covered by the Container Apps configuration and
  `docs/operations/runbook.md`.
- Model provider risk (an Azure OpenAI change altering behaviour) — mitigated by the
  evaluation harness, which measures behaviour rather than assuming it.
