# Backend

FastAPI service: identity, Microsoft Graph, permission-aware retrieval, the agent
runtime, guardrails, approvals, and the evaluation harness.

```bash
uv venv --python 3.12 .venv
VIRTUAL_ENV=$PWD/.venv uv pip install -e ".[dev]"

APP_ENV=local .venv/bin/uvicorn app.main:create_app --factory --reload
```

`--factory` is deliberate: importing `app.main` must not build a container or touch the
network, so the app is constructed by a call rather than at import time.

## Checks

```bash
.venv/bin/ruff check app tests scripts && .venv/bin/ruff format --check app tests scripts
.venv/bin/mypy app                      # strict
.venv/bin/python -m pytest              # with a coverage gate
.venv/bin/python -m app.evaluation --output ../reports
```

## Where to start reading

1. `app/deps.py` — the one place that decides local versus Azure.
2. `app/orchestration/orchestrator.py` — one turn of conversation, start to finish.
3. `app/rag/retriever.py` — the three permission layers.
4. `tests/integration/test_permission_isolation.py` — the promises, as assertions.

Architecture and decisions: [`../docs/architecture/`](../docs/architecture/).
