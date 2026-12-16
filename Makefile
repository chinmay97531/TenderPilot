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

.PHONY: verify test-judge test-migrations test-e2e evaluate benchmark demo competition-check competition-report
verify:
	$(MAKE) lint typecheck test
	$(MAKE) test-migrations test-integration test-judge evaluate
	$(MAKE) competition-check test-e2e

test-judge:
	sh scripts/test-integration.sh --judge

test-migrations:
	sh scripts/test-integration.sh --migrations

test-e2e:
	cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1 npm run build && npm run test:e2e

evaluate:
	sh scripts/test-integration.sh -q tests/competition_evaluation.py::test_synthetic tests/competition_evaluation.py::test_manifest_import

benchmark:
	sh scripts/competition/benchmark.sh

demo:
	cd frontend && npm run dev -- --hostname 127.0.0.1

competition-check:
	cd backend && uv run --locked ruff check ../scripts/competition && uv run --locked ruff format --check ../scripts/competition
	python3 scripts/competition/check.py
	cd backend && uv run --locked python -m scripts.export_demo --check
	cd backend && uv run --locked pytest -q tests/test_evaluation_metrics.py

competition-report:
	python3 scripts/competition/report.py

.PHONY: judge-kit
judge-kit:
	python3 scripts/competition/release.py

.PHONY: review-corpus compile-corpus evaluate-real test-browsers
review-corpus:
	cd backend && uv run --locked python -m scripts.review_corpus prepare
compile-corpus:
	cd backend && uv run --locked python -m scripts.review_corpus compile
evaluate-real:
	sh scripts/test-integration.sh -q tests/competition_evaluation.py::test_real
test-browsers:
	cd frontend && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1 npm run build && npm run test:e2e -- --extended
