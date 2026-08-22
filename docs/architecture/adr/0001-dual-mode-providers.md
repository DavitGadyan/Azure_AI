# 0001 — Every external dependency behind a provider seam

**Status.** Accepted.

## Context

The system depends on Microsoft Graph, Azure OpenAI, Azure AI Search, Key Vault and
Azure Monitor. Written directly against those SDKs, three things become true and all
three are expensive:

- no test can run without a tenant and a subscription, so CI needs live credentials
  and the test suite costs money to run;
- no developer can work offline, and onboarding starts with a provisioning request;
- no demonstration can be given without the environment being warm, which is a demo
  that can fail for reasons unrelated to the software.

## Decision

Every external dependency sits behind a `Protocol` with two implementations: the real
Azure one and a deterministic in-process one. `app/deps.py` chooses between them from
`APP_ENV` and nothing else in the codebase knows which is in use.

The local implementations are not stubs that return empty results. The fake Microsoft
Graph enforces the fixture tenant's permissions exactly as Microsoft 365 does; the
local vector index implements the same ACL filter semantics as Azure AI Search; the
local chat model routes and answers deterministically. A fake that returned everything
would make the permission tests pass against the fake and fail against production,
which is worse than having no tests.

## Consequences

Good:

- the whole system runs under `docker compose` with no Azure account and no secrets;
- CI runs the full test suite and the evaluation harness on every pull request, free
  and reproducibly;
- tests construct a container with the doubles they need instead of monkey-patching;
- the architecture is portable in the sense the Terms of Reference ask for — replacing
  a provider is a new implementation of an existing interface.

Costs:

- two implementations to maintain per dependency, and a real risk that they drift.
  Mitigated by contract tests that assert both satisfy the same behavioural rules, and
  by keeping the interfaces deliberately narrow.

## Revisit if

The fakes stop being trustworthy — if a bug reaches production that the local mode
should have caught, the fake was wrong and the contract tests need extending before
anything else is done.
