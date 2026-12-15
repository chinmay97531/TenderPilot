#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export BENCHMARK_BACKEND_IMAGE="${BENCHMARK_BACKEND_IMAGE:-tenderpilot-backend:latest}"
mkdir -p .verification/performance
for size in 1000 10000 50000; do
    project=tenderpilot-perf-$(openssl rand -hex 8)
    compose() {
        docker compose --env-file /dev/null -p "$project" -f backend/benchmarks/compose.yml "$@"
    }
    trap 'compose down' EXIT
    compose up -d --wait postgres valkey
    compose run --rm -T runner alembic upgrade head
    compose run --rm -T runner python -m app.modules.benchmark_production --tenders "$size" --samples 30 > ".verification/performance/catalog-$size.jsonl"
    compose down
    trap - EXIT
done
python3 scripts/competition/performance.py
