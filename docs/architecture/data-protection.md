# Data protection and AI governance notes

Prepared to support ILRI's own processes — the Data Protection Officer's review, the
AI Register entry, and a data protection impact assessment if one is required. It is
input to those processes, not a substitute for them.

## What personal data is processed

| Data | Source | Why | Retention |
|---|---|---|---|
| Entra object id, UPN, display name | Access token, Microsoft Graph | To act as the user and attribute actions | With the conversation record |
| Group membership | Graph `/me/transitiveMemberOf` | To filter retrieval to what the user may read | Cached 5 minutes, not persisted |
| Question text | The user | To answer it | Institute records schedule |
| Answer and citations | The system | So an answer can be revisited and checked | Institute records schedule |
| Mail and calendar excerpts | Graph, as the user | Only when a tool is invoked for that turn | Not persisted; identifiers only in the audit trail |
| Document identifiers accessed | Retrieval | Audit | Audit retention |
| Tokens and cost | The system | Budget control and the transparency report | Usage retention |

Document *content* is not written to the audit trail. Identifiers are. An access log
that quoted the passages would be a second copy of the corpus with different access
controls, which would create the problem it exists to detect.

## Lawful basis and purpose

Processing is for the legitimate interests of the institute in operating its own
systems, using content staff can already access with credentials they already hold.
The assistant grants no access; it retrieves within existing access. Confirming the
basis is ILRI's to do.

## Data minimisation

- Group membership is cached, not stored.
- Logs pass through a redaction processor that removes email addresses, bearer tokens
  and credential-shaped strings.
- The audit trail stores identifiers, not content.
- Input that looks like a credential or payment detail is refused, not processed.

## Data residency

All services are deployed in one Azure region chosen at deployment time
(`infra/main.bicep`, `location`). Azure OpenAI processes prompts in the region of the
deployment. No data is sent to any service outside the ILRI Azure subscription — there
are no third-party AI providers, analytics or telemetry endpoints in the dependency
list.

## Subject rights

- **Access.** A user's conversations and audit trail are retrievable by user id.
- **Erasure.** Conversations and messages cascade on delete. Audit events are
  deliberately append-only; ILRI's retention schedule governs them, and an erasure
  request affecting them is a records decision rather than an application feature.
- **Rectification.** Answers are generated, not asserted facts about a person. A wrong
  answer is corrected by correcting the source document, which is the right place.

## AI Register entry — draft content

| Field | Value |
|---|---|
| System | Corporate AI assistant (multi-agent, Microsoft 365 and Azure OpenAI) |
| Owner | ILRI IDDT |
| Purpose | Answering staff questions from institute policy and documentation |
| Models | Azure OpenAI `gpt-4o`, `gpt-4o-mini`, `text-embedding-3-large`, in ILRI's own subscription |
| Data | Microsoft 365 content the requesting user is already permitted to read |
| Human oversight | No write to a system of record without explicit human approval |
| Monitoring | Routing accuracy, retrieval recall, groundedness, guardrail accuracy, permission-leak rate — thresholds enforced in CI |
| Known limitations | English only at launch; extractive answers only in local mode; retrieval reflects the index as of the last ingestion run |
| Residual risks | Group cache TTL (5 min); prompt-injection patterns are evadable and not the primary control |

## Points a DPIA will want to probe

1. The group cache TTL and what the late-bind check does and does not cover.
2. Retention of prompts and answers as institute records, and who may read them.
3. Who holds the auditor role, and how that is reviewed.
4. What happens to the index when a document's permissions change but the document
   does not — the answer is layer 3 in [ADR 0003](adr/0003-permission-aware-retrieval.md).
