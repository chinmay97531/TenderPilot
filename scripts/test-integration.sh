#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

export POSTGRES_DB=tenderpilot_test POSTGRES_USER=tenderpilot_test POSTGRES_PORT=0 VALKEY_PORT=0
if [ "${1:-}" = "--judge" ]; then
    # The service-backed smoke fixture accepts only dedicated loopback ports.
    export POSTGRES_PORT=18433 VALKEY_PORT=18680
fi
POSTGRES_PASSWORD=$(openssl rand -hex 24)
export POSTGRES_PASSWORD
project="tenderpilot-test-$(openssl rand -hex 8)"
compose_file="$PWD/docker-compose.yml"

compose() {
    docker compose -f "$compose_file" --env-file /dev/null -p "$project" "$@"
}
cleanup() {
    compose down --volumes
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
compose up -d --wait --wait-timeout 90 postgres valkey
db_address=$(compose port postgres 5432)
cache_address=$(compose port valkey 6379)

export TEST_DATABASE_URL="postgresql+asyncpg://$POSTGRES_USER:$POSTGRES_PASSWORD@$db_address/$POSTGRES_DB"
export TEST_REDIS_URL="redis://$cache_address/0"
cd backend
export_cache="${UV_CACHE_DIR:-$HOME/.cache/uv}"

(
    export PYTHONPATH=tests:.
    fixture() {
        if command -v uv >/dev/null 2>&1; then
            set -- uv run --locked python -m release_migration_fixture "$@"
        else
            set -- .venv/bin/python -m release_migration_fixture "$@"
        fi
        env -i UV_CACHE_DIR="$export_cache" PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" \
            PYTHONPATH="$PYTHONPATH" TEST_DATABASE_URL="$TEST_DATABASE_URL" "$@"
    }
    migrate() {
        fixture alembic "$@"
    }
    migrate upgrade head
    if [ "${1:-}" = "--migrations" ]; then
        migrate heads
        migrate check
        migrate downgrade base
        migrate upgrade 0012_bid_preparation
        fixture seed
        migrate upgrade 0013_alerts
        fixture phase11
        migrate upgrade head
        fixture release
        migrate check
        migrate downgrade 0013_alerts
        fixture rollback13
        migrate downgrade 0012_bid_preparation
        fixture rollback12
        migrate upgrade head
        fixture rebuilt
        migrate check
        printf '%s\n' "Empty and populated migration rehearsals passed."
    fi
)
[ "${1:-}" != "--migrations" ] || exit 0

if [ "${1:-}" = "--judge" ]; then
    # The previous migration step ran with the standard disposable name guard.
    compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
        -c 'ALTER DATABASE tenderpilot_test RENAME TO tenderpilot_demo_smoke'
    env -i UV_CACHE_DIR="$export_cache" PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" \
        TEST_DEMO_DATABASE_URL="${TEST_DATABASE_URL%/*}/tenderpilot_demo_smoke" \
        TEST_DEMO_REDIS_URL="$TEST_REDIS_URL" \
        uv run --locked pytest -q tests/test_judge_demo.py::test_seed_to_reconciled_owner_report
    exit 0
fi

# Do not inherit host provider flags, CORS or rate-limit defaults in the suite.
if command -v uv >/dev/null 2>&1; then
    set -- uv run --locked pytest "$@"
else
    set -- .venv/bin/pytest "$@"
fi
env -i UV_CACHE_DIR="$export_cache" PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" \
    TEST_DATABASE_URL="$TEST_DATABASE_URL" TEST_REDIS_URL="$TEST_REDIS_URL" "$@"
