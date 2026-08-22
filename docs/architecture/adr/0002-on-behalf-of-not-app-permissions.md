# 0002 — Microsoft Graph on-behalf-of, not application permissions

**Status.** Accepted. This is the decision the confidentiality argument rests on.

## Context

The assistant reads mail, calendars, SharePoint documents and directory data. There
are two ways to authorise that.

**Application permissions.** The service holds its own consent — `Files.Read.All`,
`Mail.Read` — and reads anything in the tenant. It then filters results down to what
the asking user should see.

**Delegated permissions with the On-Behalf-Of flow.** The user's access token is
exchanged for a Graph token that carries their identity, and every call is made as
them.

The first is markedly easier: one token, cached indefinitely, no consent complexity,
no per-user token cache.

## Decision

On-Behalf-Of, always. The service holds no application permissions on user data.

The reason is what happens when our filtering code is wrong. Under application
permissions, a bug in the filter is a disclosure — the data was already in the
process. Under OBO, Microsoft 365 refuses the request before anything is read: the
guarantee is enforced by the platform, on every call, and our code cannot weaken it.

The Terms of Reference require that AI components "must not expose information that
the user would not otherwise be authorised to access". Under OBO that is true by
construction. Under application permissions it is true only for as long as every line
of filtering code is correct.

## Consequences

Good:

- confidentiality is a platform property, not a code-review property;
- there is no service account with tenant-wide read to over-scope, review annually or
  explain in a data protection impact review;
- revoking a user's access in Entra revokes the assistant's access to that data for
  that user immediately.

Costs:

- a per-user, per-scope token cache with expiry handling (`app/auth/obo.py`);
- ingestion cannot read everything, so indexing runs with a documented service context
  and ACLs are captured at ingest — which is why the retrieval design in
  [0003](0003-permission-aware-retrieval.md) re-checks through Graph at query time;
- admin consent is required for the delegated scopes, and a missing consent surfaces
  as `invalid_grant`. The error message includes the Entra correlation id for exactly
  that reason.

## Revisit if

A required capability genuinely cannot be expressed in a delegated context. Even then,
the application permission should be added for that capability alone, with its own app
registration, rather than broadening this one.
