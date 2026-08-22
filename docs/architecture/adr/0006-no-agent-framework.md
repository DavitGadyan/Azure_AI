# 0006 — No multi-agent framework

**Status.** Accepted.

## Context

There are frameworks for this — LangGraph, AutoGen, Semantic Kernel, CrewAI. Each
provides agent abstractions, routing, tool calling and state management, and each
would have removed a few hundred lines from this repository.

The Terms of Reference note that "frameworks are tools, not the skill itself", and
require an architecture that is "modular, maintainable and portable, with no
unnecessary dependency on the service provider or proprietary components".

## Decision

No framework. An agent is a dataclass — a name, a description the router reads, a
system prompt and a list of permitted tool names. The orchestrator is one file with an
explicit loop.

The reasoning is specific to what this system has to guarantee, not a general
preference:

- **the write gate.** Every guarantee about not touching a system of record depends on
  the orchestrator refusing to execute a tool. Inside a framework's agent loop, that
  interception is a hook whose semantics can change under a minor version;
- **the budget.** Steps, tokens, wall clock and cost are checked between steps. Most
  frameworks expose some of these; the four together, enforced at one place, are ours;
- **legibility.** `app/orchestration/orchestrator.py` is a file an ILRI engineer can
  read in one sitting and modify with confidence. That is the handover requirement,
  and a framework's control flow — spread across a graph definition, its runtime and
  its callbacks — is harder to hand over than a loop;
- **the churn.** These libraries have made breaking changes at a rate no institutional
  system should be exposed to for the sake of a few hundred lines.

## Consequences

Good:

- no dependency whose upgrade could weaken a security property;
- the whole agent runtime is roughly 400 lines and fully typed;
- adding an agent is a registry entry, which is what makes the capacity-development
  recipe short.

Costs:

- features frameworks give for free — a graph DSL, checkpointing, replay — would each
  be work here. None is currently needed;
- pattern discovery is on us rather than inherited from a community.

## Revisit if

Agent topology becomes genuinely complex — long-running workflows needing durable
checkpointing and replay. Even then the write gate and the budget must stay in code we
control.
