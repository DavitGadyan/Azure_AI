# Architecture overview

The system answers a staff question from ILRI's own Microsoft 365 content, in the
asking user's permission context, and refuses to change anything without a person
approving the specific action.

The interactive version of this document is the `/architecture` route in the frontend,
which is the same content as a pipeline you can explore. This file is the version that
survives being pasted into an email.

## Context

```mermaid
graph LR
    staff["ILRI staff"] --> app["Console / Teams"]
    app --> api["Corporate AI API<br/>Azure Container Apps"]
    api --> entra["Microsoft Entra ID"]
    api --> graph["Microsoft Graph<br/>mail · calendar · SharePoint"]
    api --> aoai["Azure OpenAI"]
    api --> search["Azure AI Search"]
    api --> store[("PostgreSQL<br/>conversations · approvals · audit")]
    api --> monitor["Azure Monitor"]
```

## The request path

```mermaid
sequenceDiagram
    autonumber
    actor U as Staff member
    participant F as Console
    participant A as API
    participant E as Entra ID
    participant G as Microsoft Graph
    participant S as Azure AI Search
    participant M as Azure OpenAI

    U->>F: asks a question
    F->>A: POST /v1/chat/stream (access token)
    A->>E: validate token (JWKS, aud, iss, tid, scope)
    A->>E: on-behalf-of exchange
    E-->>A: Graph token, as the user
    A->>G: /me/transitiveMemberOf
    G-->>A: Entra group ids

    Note over A: guardrails: injection, credentials

    A->>M: route (structured output, small model)
    M-->>A: {agent, confidence}

    A->>S: search, filtered to the caller's groups
    S-->>A: chunks the caller may read
    Note over A: post-check, then late-bind through Graph

    A->>M: answer, with the passages
    M-->>A: answer with citations

    Note over A: grounding and relevance checks

    A-->>F: SSE: routed, tool_call, citations, tokens, usage, done
    A->>A: persist conversation, usage, audit event
```

## The write path

```mermaid
sequenceDiagram
    autonumber
    actor U as Staff member
    participant A as API
    participant D as Approvals
    participant G as Microsoft Graph

    U->>A: "email my manager the leave rules"
    A->>A: agent calls draft_email (writes = true)
    Note over A: the orchestrator refuses to execute it
    A->>D: record a proposed action with a rendered preview
    A-->>U: approval_required — nothing has been sent

    U->>A: POST /v1/review/{id}/approve
    A->>D: decide once (a replay returns 409)
    A->>G: sendMail, in the approver's delegated context
    A->>D: audit: requested by, approved by, executed
```

## Where things live

| Concern | Module |
|---|---|
| Provider wiring, both modes | `backend/app/deps.py` |
| Token validation, on-behalf-of, groups | `backend/app/auth/` |
| Microsoft Graph, real and fixture | `backend/app/integrations/graph/` |
| Chunking, indexing, permission-aware retrieval | `backend/app/rag/` |
| Agents, routing vocabulary, tools | `backend/app/agents/` |
| The bounded run loop and the write gate | `backend/app/orchestration/` |
| Injection, PII, grounding, relevance | `backend/app/guardrails/` |
| The approval queue and its executor | `backend/app/hitl/` |
| Traces, logs, audit, cost | `backend/app/observability/` |
| Golden datasets, metrics, thresholds | `backend/app/evaluation/` |
| Console, review queue, operations, explorer | `frontend/app/` |
| Azure resources and role assignments | `infra/main.bicep` |

## The four properties worth remembering

1. **Every read happens as the user.** The service holds no application permissions on
   user data ([ADR 0002](adr/0002-on-behalf-of-not-app-permissions.md)).
2. **Retrieval is filtered three times, independently.** Pre-filter, post-check, late
   bind ([ADR 0003](adr/0003-permission-aware-retrieval.md)).
3. **Nothing is written without a person deciding.** Enforced by the type system, not
   by a prompt ([ADR 0004](adr/0004-human-in-the-loop-writes.md)).
4. **Quality regressions fail the build.** Including any permission leak at all
   ([ADR 0007](adr/0007-evaluation-as-a-gate.md)).
