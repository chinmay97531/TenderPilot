#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

command -v uv >/dev/null
command -v pnpm >/dev/null
umask 077
password=

if [ ! -e .env ]; then
    password=$(openssl rand -hex 24)
    sed "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$password/" .env.example > .env
fi

if [ ! -e backend/.env ]; then
    if [ -n "$password" ]; then
        sed "s|^DATABASE_URL=$|DATABASE_URL=postgresql+asyncpg://tenderpilot:$password@localhost:5432/tenderpilot|" \
            backend/.env.example > backend/.env
    else
        cp backend/.env.example backend/.env
        printf '%s\n' 'Configure DATABASE_URL in backend/.env using the matching root Compose credentials.'
    fi
fi

if [ ! -e frontend/.env.local ]; then
    cp frontend/.env.example frontend/.env.local
fi

(cd backend && uv sync --locked)
(cd frontend && pnpm install --frozen-lockfile)
