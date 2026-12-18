.PHONY: help bootstrap lint test-unit test-int test up down migrate seed-demo seed-e2e api-client e2e api-dev

.DEFAULT_GOAL := help

help:
	@echo "Targets:"
	@echo "  bootstrap"
	@echo "  lint"
	@echo "  test-unit"
	@echo "  test-int"
	@echo "  test"
	@echo "  up"
	@echo "  down"
	@echo "  migrate"
	@echo "  seed-demo"
	@echo "  seed-e2e"
	@echo "  api-client"
	@echo "  e2e"
	@echo "  api-dev"

bootstrap:
	cd backend && uv sync

lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy anometrics && uv run lint-imports

test-unit:
	cd backend && uv run pytest -m "not integration" --cov=anometrics --cov-report=term-missing

test-int:
	@echo "test-int: not available yet (added in a later PR)"

test: test-unit

up:
	@echo "up: not available yet (added in a later PR)"

down:
	@echo "down: not available yet (added in a later PR)"

migrate:
	@echo "migrate: not available yet (added in a later PR)"

seed-demo:
	@echo "seed-demo: not available yet (added in a later PR)"

seed-e2e:
	@echo "seed-e2e: not available yet (added in a later PR)"

api-client:
	@echo "api-client: not available yet (added in a later PR)"

e2e:
	@echo "e2e: not available yet (added in a later PR)"

api-dev:
	cd backend && uv run uvicorn anometrics.main:create_app --factory --reload --port 8000
