# Runbook

For whoever is on duty. Ordered by how likely you are to need it.

## Health

| Check | Endpoint | Meaning |
|---|---|---|
| Liveness | `GET /healthz` | The process is up. Container Apps restarts on failure. |
| Readiness | `GET /readyz` | The database and index are reachable. Traffic is withheld on failure. |

`/readyz` returning `"index": "empty"` means the corpus has not been ingested — the
service is running and will refuse to answer rather than invent.

## Common incidents

### Users report "the assistant says it cannot find anything"

1. `GET /readyz` — if the index is empty, run the ingestion job.
2. Check `retrieval_min_score`. The floor is scorer-specific: roughly 0.08 for the
   local hybrid score, roughly 1.5 for Azure semantic reranker scores. A floor
   configured for the wrong scorer rejects everything.
3. Check the user's group membership — `GET /v1/insights/audit` shows their requests.
   No groups means no results, by design.

### "It answered the wrong thing" / a routing complaint

1. Find the correlation id from the user, or the request in the audit trail.
2. The routing decision is on the span and in the log: agent, method, confidence.
3. If routing was wrong, add the vocabulary to `app/agents/keywords.py` **and** add the
   case to `app/evaluation/datasets/routing.jsonl`. A fix without a case is a fix that
   regresses.

### A permission leak alert (`security.permission_leak`)

This is the highest-severity alert in the system and it means layer 1 failed and layer
2 caught it. It is not a false alarm.

1. Treat as a security incident. Notify the Head of IDDT and the Data Protection
   Officer.
2. The log carries the chunk id, document id and user object id. Nothing was shown to
   the user — the request failed.
3. Most likely causes: an index schema change that dropped or renamed
   `acl_group_ids`; an ingestion run that wrote chunks without ACLs; a filter
   expression change.
4. Do not deploy a fix without an evaluation run: the permission suite threshold is
   zero and it is the gate.

### Costs are higher than expected

1. `GET /v1/insights/usage` — cost by function and by user.
2. Check whether runs are hitting the step limit (`stopped_reason: step_limit` in the
   audit detail). A loop that repeatedly hits the cap usually means a tool is returning
   something the model cannot use.
3. Lower `max_run_cost_usd` or `daily_user_cost_usd` — both are configuration, no
   deployment needed beyond a revision restart.

### Microsoft Graph throttling

The client honours `Retry-After` and logs `graph.throttled`. Sustained throttling means
too many Graph calls per request — usually late binding across many cited documents.
Reduce `retrieval_top_k` before considering anything else.

### On-behalf-of failures (`OboError`, `invalid_grant`)

Almost always missing admin consent for a delegated scope. The error includes the Entra
correlation id; find it in the Entra sign-in logs, and grant consent for the scope
listed in `graph_scopes`.

## Routine tasks

| Task | Command | When |
|---|---|---|
| Re-ingest the corpus | `python -m app.rag.ingest` (Azure: the ingestion job) | After bulk document changes |
| Update the index schema | `python -m scripts.create_index` | After a schema change; the CD workflow does it |
| Run the evaluation | `make eval` | Before any prompt or retrieval change |
| Refresh model prices | edit `DEFAULT_PRICES` in `app/config.py` | When Azure list prices change |
| Rotate a secret | Key Vault; no code change | Per ILRI's schedule |

## Rollback

Container Apps keeps previous revisions. Roll back by shifting traffic:

```bash
az containerapp revision list -n ilri-ai-api -g <rg> -o table
az containerapp ingress traffic set -n ilri-ai-api -g <rg> \
  --revision-weight <previous-revision>=100
```

Roll back first, diagnose second. If the failure involves the permission filter, roll
back immediately and treat it as an incident.
