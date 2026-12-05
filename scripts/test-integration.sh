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

run_python() {
    if command -v uv >/dev/null 2>&1; then
        uv run --locked "$@"
    else
        program=$1
        shift
        ".venv/bin/$program" "$@"
    fi
}

# Alembic may read backend/.env. Replace both DSNs and turn off the development
# router, which cannot be enabled in the testing environment.
(
    export APP_ENV=testing DATABASE_URL="$TEST_DATABASE_URL" \
        MIGRATION_DATABASE_URL="$TEST_DATABASE_URL" DATABASE_SSL_MODE=disable \
        DEV_CATALOG_ENABLED=false
    run_python alembic upgrade head
    if [ "${1:-}" = "--migrations" ]; then
        export DB_USER="$POSTGRES_USER" DB_PASSWORD="$POSTGRES_PASSWORD" PYTHONPATH=tests:.
        run_python alembic heads
        run_python alembic check
        run_python alembic downgrade base
        run_python alembic upgrade 0012_bid_preparation
        run_python python -m release_migration_fixture seed
        run_python alembic upgrade 0013_alerts
        run_python python -m release_migration_fixture phase11
        run_python alembic upgrade head
        run_python python -m release_migration_fixture release
        run_python alembic check
        run_python alembic downgrade 0013_alerts
        run_python python -m release_migration_fixture rollback13
        run_python alembic downgrade 0012_bid_preparation
        run_python python -m release_migration_fixture rollback12
        run_python alembic upgrade head
        run_python python -m release_migration_fixture rebuilt
        run_python alembic check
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
