FRONTEND := src/frontend
BIN := .venv/bin
.PHONY: setup sync install-ui api ui dev test lint build check deploy

setup: sync install-ui
	@test -f .env || cp .env.example .env

sync:
	uv sync --all-packages --locked --inexact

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
	npm --prefix $(FRONTEND) test

lint:
	$(BIN)/ruff check src/backend tests
	$(BIN)/ruff format --check src/backend tests

build:
	npm --prefix $(FRONTEND) run build

check: check-secrets lint test build

deploy:
	$(BIN)/modal deploy -m pricing_service.app

.PHONY: retrieval-setup data-download data-validate index-products index-status
retrieval-setup:
	uv sync --all-packages --extra local --locked

data-download data-validate index-products index-status:
	HF_HUB_DISABLE_XET=1 HF_HUB_DISABLE_TELEMETRY=1 $(BIN)/python -m retrieval $@ $(ARGS)

.PHONY: admin-setup
admin-setup:
	$(BIN)/python -m pricing_api.admin_setup

.PHONY: check-secrets install-hooks
check-secrets:
	@python3 .githooks/pre-commit

install-hooks:
	@set -eu; \
	if git config --get core.hooksPath >/dev/null; then echo "Custom hooks path configured. Chain the guard manually."; exit 1; fi; \
	hook="$$(git rev-parse --git-path hooks/pre-commit)"; \
	if [ "$$(readlink "$$hook" || true)" = "$$PWD/.githooks/pre-commit" ]; then exit 0; fi; \
	mkdir -p "$$(dirname "$$hook")"; \
	test ! -e "$$hook" && test ! -L "$$hook" || { echo "Existing hook preserved. Chain the guard manually."; exit 1; }; \
	ln -s "$$PWD/.githooks/pre-commit" "$$hook"

.PHONY: check-deals
check-deals:
	$(BIN)/pytest -q tests/test_deals.py
	npm --prefix $(FRONTEND) test -- tests/deals.test.tsx

.PHONY: admin-add
admin-add:
	$(BIN)/python -m pricing_api.admin_setup --add
