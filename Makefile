.PHONY: help bootstrap lint test-unit test-int test up down logs migrate seed-demo seed-e2e api-client e2e api-dev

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
	@echo "  logs"
	@echo "  migrate"
	@echo "  seed-demo"
	@echo "  seed-e2e"
	@echo "  api-client"
	@echo "  e2e"
	@echo "  api-dev"

bootstrap:
	cd backend && uv sync
	cd frontend && npm ci

lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy anometrics && uv run lint-imports
	cd frontend && npm run lint && npm run format:check

test-unit:
	cd backend && uv run pytest -m "not integration" --cov=anometrics --cov-report=term-missing
	cd frontend && npm test

test-int:
	cd backend && uv run pytest -m integration

test: test-unit test-int

up:
	@# Create the volume mount point as the current user; if Docker creates it on Linux it is root-owned
	@# and a later host-side `npm ci` fails with EACCES.
	mkdir -p frontend/node_modules
	docker compose up -d --build --renew-anon-volumes

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

migrate:
	docker compose exec -T api anometrics db upgrade

seed-demo:
	docker compose exec -T api anometrics demo seed --manifest ../data/manifests/synthetic_mini.yaml

seed-e2e:
	docker compose exec -T api anometrics demo seed --manifest ../data/manifests/synthetic_mini.yaml --fixture e2e

api-client:
	cd backend && uv run python scripts/export_openapi.py
	cd frontend && npm run generate:api

e2e:
	cd frontend && npm run e2e

api-dev:
	cd backend && uv run uvicorn anometrics.main:create_app --factory --reload --port 8000
