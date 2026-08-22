# 0005 — Azure AI Search as the vector store

**Status.** Accepted.

## Context

Retrieval needs a vector store that can filter by access control at query time. The
candidates were Azure AI Search, PostgreSQL with `pgvector`, and a dedicated vector
database.

## Decision

Azure AI Search, with the schema declared in `backend/scripts/create_index.py` and the
service provisioned in `infra/main.bicep`.

The decisive property is the filter. The ACL restriction has to be evaluated by the
search service *before* scoring, and Azure AI Search does that natively with an OData
expression over a filterable collection field. `pgvector` can do it too, but hybrid
search — vector plus BM25 plus a semantic reranker — would then be ours to build and
tune, and retrieval quality is where most of the answer quality comes from.

A dedicated vector database was rejected for a different reason: it adds a vendor, a
licence, an access review and a backup regime for a capability ILRI's existing Azure
subscription already provides.

## Consequences

Good:

- filtering, hybrid retrieval and semantic reranking come from one managed service;
- identity-based access with `disableLocalAuth`, so there is no admin key;
- the index schema is versioned in the repository and reviewable in a pull request
  rather than created by hand in the portal.

Costs:

- Azure AI Search has a floor price even when idle, unlike the scale-to-zero compute.
  For a corpus this size the basic tier is adequate and the cost is predictable;
- it is the least portable component. The `VectorIndex` protocol is the mitigation —
  the local SQLite implementation already proves a second backend is possible in about
  two hundred lines.

## Revisit if

The corpus stays small and cost matters more than retrieval quality. `pgvector` on the
PostgreSQL instance already deployed would remove a service, at the cost of writing
the hybrid ranking ourselves.
