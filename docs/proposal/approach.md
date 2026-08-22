# Proposed approach

## What ILRI is buying

Not a chatbot. A corporate AI architecture that ILRI's own IT function can operate and
extend: modular, auditable, permission-correct, and measurable — with the mechanisms
that make it stay correct after the supplier leaves.

The architecture below is not a proposal in the abstract. It exists, it runs, and every
claim in it is checkable against the repository accompanying this application.

## Architecture, in one paragraph

A staff member asks a question. Their Entra ID token is validated in full and exchanged
on-behalf-of for a Microsoft Graph token that carries their identity, so every read
happens as them and Microsoft 365 enforces their existing permissions. Retrieval filters
the index to their Entra groups, re-checks the results in process, and re-resolves each
cited document through Graph before showing it. A router — deterministic first, model
second — sends the question to the function agent that owns it, which runs a bounded
tool loop against Azure OpenAI. Guardrails check the input for injection and credentials
and the output for grounding and relevance. Anything that would change a system of
record becomes a proposed action with a rendered preview, and waits for a person.
Everything is traced, priced, audited and measured, and the measurements gate the
build.

The full request and write paths are in
[`docs/architecture/overview.md`](../architecture/overview.md), and explorable at the
`/architecture` route of the running frontend.

## The four decisions that matter, and why

**Delegated access, not application permissions.** The service holds no application
permissions on user data. The alternative is easier and leaves our filtering code as
the only thing between a member of staff and data they should not see. Recorded as
[ADR 0002](../architecture/adr/0002-on-behalf-of-not-app-permissions.md).

**Three independent permission layers.** Pre-filter at the index, post-check in
process, late-bind through Graph. No single piece of code has to be correct for the
guarantee to hold, and the evaluation harness measures a permission-leak rate with a
threshold of exactly zero.
[ADR 0003](../architecture/adr/0003-permission-aware-retrieval.md).

**The write gate is a type, not a prompt.** A tool that changes something in Microsoft
365 cannot execute inline. A prompt is a request; a type is a constraint — and a
retrieved document cannot argue with a type.
[ADR 0004](../architecture/adr/0004-human-in-the-loop-writes.md).

**Evaluation gates the merge.** Golden datasets run against the real request path, with
thresholds that fail the build. This is the mechanism that makes handover real: quality
stops depending on who is still around.
[ADR 0007](../architecture/adr/0007-evaluation-as-a-gate.md).

## How this is built to be handed over

- **Dual-mode from the first commit.** The whole system runs with no Azure
  subscription, no tenant and no secrets, so an ILRI engineer is productive on day one
  and CI is free and reproducible.
- **No agent framework.** The agent runtime is about 400 lines, fully typed, in one
  file an engineer can read in a sitting. Frameworks are how a security property ends
  up depending on someone else's minor version.
  [ADR 0006](../architecture/adr/0006-no-agent-framework.md).
- **Adding an agent is a recipe, not a project.** A registry entry, a vocabulary
  addition and an evaluation case —
  [`docs/operations/adding-an-agent.md`](../operations/adding-an-agent.md) is the
  capacity-development curriculum, written as a worked example.
- **Decisions are written down when made.** Eight ADRs, each stating what was rejected
  and what would make us revisit it.

## Ways of working

Task-based call-offs, as §5 sets out. For each task: the team, the effort, the rates,
the timeline, the deliverables, the dependencies and the acceptance criteria — agreed
before work starts, then locked.

Every task ships code merged through the CI gate, tests that would fail if the change
were reverted, and whichever of an ADR, a runbook entry or an evaluation case the
change warrants. Monthly: one consolidated invoice, a transparency report of who did
what for how long, and an artifact list.

## What we would do first

Assuming a start in [MONTH], the first three call-offs would be:

1. **Environment and identity (small).** App registrations, federated credentials,
   Bicep deployment into ILRI's subscription, index schema, CI running green against
   ILRI's repository. Ends with a deployed service ILRI can reach and roll back.
2. **One function, end to end (medium).** The single highest-volume question category —
   likely People & Culture or IDDT support — with its real corpus, real ACLs, an
   evaluation dataset built from real questions, and the approval queue in use. Ends
   with a working component and a measured baseline.
3. **Capacity development kick-off (small, in parallel).** Named ILRI participants, the
   assessment, and the first agent added by an ILRI engineer rather than by us.

Deliberately narrow. A second function is cheap once the first is real; three at once
before anything is measured is how these engagements produce a demo and no baseline.
