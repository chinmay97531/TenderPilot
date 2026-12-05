#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

export POSTGRES_DB=tenderpilot_test POSTGRES_USER=tenderpilot_test POSTGRES_PORT=0 VALKEY_PORT=0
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

(
    export PYTHONPATH=tests:.
    fixture() {
        if command -v uv >/dev/null 2>&1; then
            set -- uv run --locked python -m release_migration_fixture "$@"
        else
            set -- .venv/bin/python -m release_migration_fixture "$@"
        fi
        env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" \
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

# Do not inherit host provider flags, CORS or rate-limit defaults in the suite.
if command -v uv >/dev/null 2>&1; then
    set -- uv run --locked pytest "$@"
else
    set -- .venv/bin/pytest "$@"
fi
env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" \
    TEST_DATABASE_URL="$TEST_DATABASE_URL" TEST_REDIS_URL="$TEST_REDIS_URL" "$@"
