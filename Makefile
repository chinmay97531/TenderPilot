.PHONY: setup infra-up infra-down infra-logs backend frontend worker scheduler migrate migration test test-integration lint format typecheck build

setup:
	./scripts/setup.sh

infra-up:
	docker compose up -d --wait

infra-down:
	docker compose --profile api --profile web --profile worker --profile scheduler down

infra-logs:
	docker compose logs -f postgres valkey

backend:
	cd backend && uv run --locked uvicorn app.main:create_app --factory --reload --no-access-log

frontend:
	cd frontend && npm run dev

worker:
	cd backend && uv run --locked celery -A app.workers.celery_app:celery_app worker --loglevel=INFO

scheduler:
	mkdir -p local-data
	cd backend && uv run --locked celery -A app.workers.celery_app:celery_app beat --loglevel=INFO --schedule=../local-data/tenderpilot-beat

migrate:
	cd backend && uv run --locked alembic upgrade head

migration:
	@test -n "$$MESSAGE" || (echo 'Usage: make migration MESSAGE="describe the change"' && exit 1)
	cd backend && uv run --locked alembic revision --autogenerate -m "$$MESSAGE"

test:
	cd backend && uv run --locked pytest
	cd frontend && npm test

test-integration:
	./scripts/test-integration.sh

lint:
	cd backend && uv run --locked ruff check . && uv run --locked ruff format --check .
	cd frontend && npm run lint && npm run format:check

format:
	cd backend && uv run --locked ruff check --fix . && uv run --locked ruff format .
	cd frontend && npm run format

typecheck:
	cd backend && uv run --locked mypy app
	cd frontend && npm run typecheck

build:
	docker compose --profile api --profile web --profile worker --profile scheduler build
