# 0008 — English at launch; French and Swahili behind a flag

**Status.** Accepted.

## Context

ILRI works across West, Central and East Africa. The Terms of Reference ask for
multilingual intake — English at launch, French and Swahili in a subsequent phase,
subject to prioritisation — and voice-to-text intake alongside it.

## Decision

The code path and configuration exist. `ENABLE_MULTILINGUAL_INTAKE` and
`ENABLE_VOICE_INTAKE` are `false` by default, and the architecture explorer says so on
the node rather than implying the capability is there.

The reason is not effort. It is that there is no evaluation dataset in French or
Swahili. Every quality guarantee this system makes — grounding, routing accuracy,
refusal correctness — is measured against datasets that exist only in English.
Enabling the other languages would mean shipping an unmeasured system to the staff
least able to challenge a wrong answer in their second or third working language.

## Consequences

Good:

- the claim made about the system is the claim that can be evidenced;
- turning the flags on is a scoped, estimable task: build the datasets, extend the
  guardrail patterns, wire Azure Speech, measure, then enable.

Costs:

- the capability is not available at launch, which has to be said plainly in any
  demonstration rather than discovered by a user.

## Revisit if

The evaluation datasets exist and the metrics hold in those languages. That is the
condition — not a deadline.
