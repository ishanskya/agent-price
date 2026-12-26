FRONTEND := src/frontend
BIN := .venv/bin
.PHONY: setup sync install-ui api ui dev test lint build check deploy

setup: sync install-ui
	@test -f .env || cp .env.example .env

sync:
	uv sync --all-packages --locked

install-ui:
	npm --prefix $(FRONTEND) ci --no-audit --no-fund

api:
	$(BIN)/uvicorn pricing_api.main:app --reload --reload-dir src/backend

ui:
	npm --prefix $(FRONTEND) run dev -- --strictPort

dev:
	@$(BIN)/uvicorn pricing_api.main:app --reload --reload-dir src/backend & api=$$!; \
	trap 'kill $$api 2>/dev/null || true' EXIT; $(MAKE) ui

test:
	$(BIN)/pytest -q

lint:
	$(BIN)/ruff check src/backend tests
	$(BIN)/ruff format --check src/backend tests

build:
	npm --prefix $(FRONTEND) run build

check: lint test build

deploy:
	$(BIN)/modal deploy -m pricing_service.app
