# 0004 — No write without a human decision

**Status.** Accepted.

## Context

The Terms of Reference are explicit: "AI components must not write to systems of
record without appropriate human review and approval." The assistant can draft an
email to a line manager or a calendar invitation, and both are writes to Microsoft
365.

The usual implementation is a prompt instruction — "always ask the user before
sending". A prompt is a request. It is subject to the model's judgement, and to
whatever a retrieved document might say to it.

## Decision

The rule lives in the type system, not the prompt.

Each tool declares `writes: bool`. The orchestrator refuses to execute a tool with
`writes=True` inline. Instead it calls the handler, which returns a `ProposedWrite`
rather than performing anything, records an approval with a rendered preview, and ends
the turn.

The action is executed later by `app/hitl/service.py`, only after a person approves
it, in the approver's own delegated context, with both identities written to the audit
trail.

Three supporting properties:

- the preview is the artefact itself — the email as it would arrive — because an
  approval queue where the reviewer cannot see exactly what will be sent is a rubber
  stamp, which is worse than no review because it creates a record of oversight that
  did not happen;
- an approval can be decided once. A replayed approval returns 409, so the same
  message cannot be sent twice;
- a test reads the source of every registered tool and fails if any of them calls a
  Graph write method directly.

## Consequences

Good:

- the guarantee does not depend on the model's behaviour, on prompt wording, or on a
  retrieved document not containing an instruction;
- the evaluation harness asserts across every run that no message left the building
  without a decision.

Costs:

- every write is a two-step interaction. That is the intended cost;
- an executor must be registered for each write tool, so adding one is two changes
  rather than one. The recipe is in `docs/operations/adding-an-agent.md`.

## Revisit if

A category of write is genuinely low-risk and high-volume enough to warrant standing
authorisation. Even then it should be a per-tool, per-user opt-in with an audit entry,
not a global setting.
