# Everything a new engineer needs on their first morning.
#
#   make setup     install both toolchains
#   make check     lint, types and tests — what CI runs
#   make eval      the evaluation suites, with thresholds
#   make dev       backend and frontend, locally, no Azure
#
.DEFAULT_GOAL := help
PYTHON := backend/.venv/bin/python
VENV := backend/.venv

.PHONY: help
help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ---- setup ------------------------------------------------------------------
.PHONY: setup
setup: setup-backend setup-frontend ## Install both toolchains

.PHONY: setup-backend
setup-backend: ## Create the Python environment and install the backend
	cd backend && uv venv --python 3.12 .venv
	cd backend && VIRTUAL_ENV=$$PWD/.venv uv pip install -e ".[dev]"

.PHONY: setup-frontend
setup-frontend: ## Install the frontend
	cd frontend && npm install

# ---- quality ----------------------------------------------------------------
.PHONY: check
check: lint types test test-frontend ## Everything CI runs

.PHONY: lint
lint: ## Ruff lint and format check
	cd backend && .venv/bin/ruff check app tests scripts
	cd backend && .venv/bin/ruff format --check app tests scripts

.PHONY: format
format: ## Apply formatting
	cd backend && .venv/bin/ruff format app tests scripts
	cd backend && .venv/bin/ruff check app tests scripts --fix

.PHONY: types
types: ## mypy, strict
	cd backend && .venv/bin/mypy app

.PHONY: test
test: ## Backend tests with coverage gate
	cd backend && .venv/bin/python -m pytest

.PHONY: test-frontend
test-frontend: ## Frontend type check, lint and data invariants
	cd frontend && npm run typecheck && npm run lint && npm run test

.PHONY: eval
eval: ## Run the evaluation suites and write reports/
	cd backend && .venv/bin/python -m app.evaluation --output ../reports

# ---- running ----------------------------------------------------------------
.PHONY: dev
dev: ## Backend and frontend, locally (two terminals is easier: make dev-backend / make dev-frontend)
	@echo "run 'make dev-backend' and 'make dev-frontend' in separate terminals"

.PHONY: dev-backend
dev-backend: ## Backend with reload, APP_ENV=local
	cd backend && APP_ENV=local .venv/bin/uvicorn app.main:create_app --factory --reload --port 8000

.PHONY: dev-frontend
dev-frontend: ## Frontend with reload
	cd frontend && npm run dev

.PHONY: up
up: ## The whole stack in Docker, offline
	docker compose up --build

.PHONY: down
down:
	docker compose down -v

# ---- housekeeping -----------------------------------------------------------
.PHONY: openapi
openapi: ## Write the OpenAPI document the frontend client is generated from
	cd backend && .venv/bin/python -c "import json; from app.main import create_app; print(json.dumps(create_app().openapi(), indent=2))" > ../docs/architecture/openapi.json
	@echo "wrote docs/architecture/openapi.json"

.PHONY: clean
clean:
	rm -rf backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache backend/data
	find backend -name __pycache__ -type d -prune -exec rm -rf {} +
