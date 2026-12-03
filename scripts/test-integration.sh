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
env APP_ENV=testing DATABASE_URL="$TEST_DATABASE_URL" MIGRATION_DATABASE_URL="$TEST_DATABASE_URL" \
    DATABASE_SSL_MODE=disable DB_USER= DB_PASSWORD= uv run --locked alembic upgrade head
uv run --locked pytest
