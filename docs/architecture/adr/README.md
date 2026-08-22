# Architecture decision records

One file per decision that would be expensive to reverse, written when the decision
was made rather than reconstructed afterwards. Each states the choice, what was
rejected, and what would make us revisit it.

The point is not ceremony. It is that in eighteen months someone at ILRI will ask
"why is it done this way" about something that looks wrong until you know what it is
protecting against, and the answer should not depend on whether the person who made
the call is still available.

| # | Decision | Status |
|---|---|---|
| [0001](0001-dual-mode-providers.md) | Every external dependency behind a provider seam | Accepted |
| [0002](0002-on-behalf-of-not-app-permissions.md) | Microsoft Graph on-behalf-of, not application permissions | Accepted |
| [0003](0003-permission-aware-retrieval.md) | Three-layer permission-aware retrieval | Accepted |
| [0004](0004-human-in-the-loop-writes.md) | No write without a human decision | Accepted |
| [0005](0005-vector-store.md) | Azure AI Search as the vector store | Accepted |
| [0006](0006-no-agent-framework.md) | No multi-agent framework | Accepted |
| [0007](0007-evaluation-as-a-gate.md) | Evaluation as a merge gate | Accepted |
| [0008](0008-multilingual-intake.md) | English at launch; French and Swahili behind a flag | Accepted |
