# 0003 — Three-layer permission-aware retrieval

**Status.** Accepted.

## Context

Retrieval is where a corporate assistant is most likely to cause a real incident. Not
by being wrong — by being right about something the person asking was not supposed to
see. The corpus contains salary bands, a data centre runbook, and procurement detail
that is properly restricted to a function.

A single mechanism — "we filter the index by the caller's groups" — is one bug away
from a disclosure, and the bug can be as small as a schema change that drops a field.

## Decision

Three independent enforcement layers, each separately tested.

**1. Pre-filter, at the index.** Every chunk carries `acl_group_ids`, copied from the
source item at ingest. The query filter restricts results to the caller's transitive
Entra groups. Ordering is the point: forbidden content is excluded before scoring, so
it is never ranked, paged or returned. An empty group set matches nothing, never
everything.

**2. Post-check, in this process.** Every returned chunk is re-checked against the
caller's groups. A violation raises `PermissionLeak`, logs a security event and fails
the request. It is deliberately not a silent drop: a silent drop hides a broken filter
until the day it matters.

**3. Late bind, through Graph.** Before a passage is shown, its source item is
re-resolved as the user. If access was revoked since indexing, Graph returns nothing
and the passage is dropped. This is what stops a stale index outliving a permission
change.

## Consequences

Good:

- no single piece of code has to be correct for the guarantee to hold;
- layer 3 makes the answer to "does this reflect permissions as of right now" a yes;
- the evaluation harness measures a permission-leak rate with a threshold of exactly
  zero, and there is a test that deliberately breaks layer 1 to prove layer 2 catches
  it.

Costs:

- one Graph call per cited document per request, paid only for documents that survive
  ranking. That is the price of "Microsoft 365 confirms every citation" rather than
  "we filtered our copy";
- the group cache TTL means a permission removed in Entra can take up to
  `group_cache_seconds` to reach layer 1. Layer 3 closes the window for anything
  actually shown. The trade-off is stated here for the data protection review.

## Revisit if

Late binding becomes a latency problem at scale. The mitigation is to cache the
per-user, per-document check for a short window — not to remove the layer.
