# Adding an agent

The capacity-development artefact. Follow it end to end and you will have added a
function agent to a running system, with tests and an evaluation case, without
touching the orchestrator.

Worked example: a **Legal & Contracts** agent.

Time: about an hour, most of it writing the evaluation cases — which is the right
proportion.

## 1. Give the router the vocabulary

`backend/app/agents/keywords.py`:

```python
AGENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    ...
    "legal": (
        "contract", "agreement", "mou", "memorandum of understanding",
        "liability", "indemnity", "intellectual property", "licence",
        "data sharing agreement", "nda", "non-disclosure", "legal",
    ),
}
```

Terms should be ones a colleague would actually type. The deterministic pass settles a
question when one function's share of matched terms dominates, so a term that appears
in two functions' lists weakens both.

## 2. Define the agent

`backend/app/agents/registry.py`:

```python
LEGAL = AgentDefinition(
    name="legal",
    label="Legal & Contracts",
    description=(
        "Contracts and agreements, memoranda of understanding, data sharing "
        "agreements, intellectual property and licensing, liability and indemnity, "
        "legal review process."
    ),
    instructions=(
        "Say what the document requires and who must sign it. Never give legal "
        "advice or an opinion on whether a clause is acceptable — say which review "
        "step covers that and who owns it."
    ),
    tools=[*READ_TOOLS, "draft_email"],
    examples=[
        "Who signs a data sharing agreement with a university partner?",
        "What is the review process for an MoU?",
    ],
)

AGENTS: dict[str, AgentDefinition] = {
    agent.name: agent for agent in (HR, FINANCE, RESEARCH, IT, LEGAL, GENERAL)
}
```

Two things carry weight here.

The **description** is what the router reads. Describe the questions the agent should
receive, not the capabilities it has: a router given "handles legal matters" has to
infer what a legal matter is.

The **tool list** is an allow-list. Give the smallest set that does the job. A legal
agent has no reason to be able to create calendar invitations on someone's behalf.

## 3. Make sure the content is indexed with the right ACL

Retrieval only finds what is in the index, and only returns what the caller's Entra
groups permit. Confirm the SharePoint site is in the ingestion scope and that the
groups on it are the ones intended. A document indexed with the wrong ACL is either
invisible or too visible, and both are your problem, not the model's.

## 4. Add evaluation cases — before you consider it done

`backend/app/evaluation/datasets/routing.jsonl`:

```json
{"id": "route-legal-1", "question": "Who signs a data sharing agreement with a university partner?", "expected_agent": "legal"}
{"id": "route-legal-2", "question": "What is the review process for an MoU?", "expected_agent": "legal"}
```

`backend/app/evaluation/datasets/retrieval.jsonl`:

```json
{"id": "ret-legal-1", "user": "u-peter", "question": "Who signs a data sharing agreement?", "expected_documents": ["doc-legal-dsa"], "must_contain": ["Director"]}
```

If the content is restricted, add a case to `permissions.jsonl` asserting that a user
outside the group cannot reach it. That file is the one with a threshold of zero.

## 5. Run it

```bash
make check     # lint, types, tests
make eval      # the suites, with thresholds
```

A routing accuracy below 0.85 usually means the new vocabulary overlaps an existing
agent's. Look at which case failed and which agent won — the fix is almost always to
remove a shared term rather than to add more.

## 6. Check it by hand

```bash
make dev-backend
# in another terminal, as a fixture user
curl -s -X POST localhost:8000/v1/dev/token -H 'Content-Type: application/json' \
  -d '{"user_id":"u-peter"}'
```

Ask the two example questions. Confirm the trace shows `legal`, the citations point at
the documents you expect, and a question that should go elsewhere still does.

## What you did not have to touch

The orchestrator, the guardrails, the write gate, the retriever, the API and the
frontend. That is the design working: an agent is configuration plus a prompt, and the
guarantees live below it where they cannot be weakened by adding one.

## Adding a write tool — the extra step

A tool that changes something in Microsoft 365 must:

1. be defined with `writes=True`, and return a `ProposedWrite` rather than acting;
2. render a preview a reviewer can check without knowing the system;
3. have an executor registered in `app/hitl/service.py::_execute`.

The test `test_no_tool_reaches_graph_write_methods_directly` reads every tool's source
and fails if it calls a Graph write directly. If you are fighting that test, the design
is telling you something.
