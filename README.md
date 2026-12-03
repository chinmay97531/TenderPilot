# TenderPilot

TenderPilot is the foundation for a government tender discovery and procurement
assistance platform for established businesses and first-time entrepreneurs.
This phase delivers the runtime, dependency checks, worker, and landing page.
Tender data, accounts, eligibility workflows, search, and AI processing belong
to future phases.

## Architecture

```mermaid
flowchart LR
    Browser --> Web["Next.js landing page"]
    Browser -->|"Versioned HTTP API"| API["FastAPI modular monolith"]
    API -->|"Async SQLAlchemy"| PG[("PostgreSQL + pgvector")]
    API -->|"Async Redis client"| Cache[("Valkey")]
    BrokerClient["Celery client"] -->|"JSON jobs"| Cache
    Worker["Celery worker"] <-->|"Jobs and results"| Cache
    Migration["Alembic release job"] --> PG
```

| Area | Direct dependencies |
| --- | --- |
| Backend runtime | FastAPI, Uvicorn with standard extras, SQLAlchemy with asyncio extras, asyncpg, Alembic, Pydantic, Pydantic Settings, pgvector, Pydantic AI Slim, redis-py, Celery with Redis extras, HTTPX |
| Backend development | Pytest, pytest-asyncio, Ruff, mypy, celery-types |
| Frontend runtime | Next.js App Router, React, React DOM, TanStack Query, Zod, Lucide React, next-themes, clsx, tailwind-merge |
| Frontend development | TypeScript, Tailwind CSS, Tailwind PostCSS plugin, ESLint, Next.js ESLint config, Prettier, Vitest, jsdom, Testing Library React and DOM, jest-dom, user-event, Node/React/React DOM types |

shadcn/ui uses checked-in component source and generator configuration.
Transitive dependencies and platform variants are recorded in the
[Python lockfile](backend/uv.lock) and [frontend lockfile](frontend/package-lock.json).

## Repository

```text
TenderPilot/
├── .github/workflows/       Backend and frontend CI
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/
│   │   ├── core/
│   │   ├── db/models/
│   │   ├── schemas/
│   │   ├── workers/
│   │   ├── integrations/, modules/, repositories/, services/, utils/
│   │   └── main.py
│   ├── alembic/versions/
│   ├── tests/
│   └── alembic.ini, pyproject.toml, uv.lock, requirements*.txt, Dockerfile, .env.example
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/{layout,ui}/
│   │   ├── features/status/
│   │   └── hooks/, lib/, providers/, services/, types/
│   ├── public/
│   └── package.json, package-lock.json, components.json, Dockerfile, .env.example
├── docs/{architecture,decisions}/
├── infrastructure/
├── scripts/
└── docker-compose.yml, .env.example, .gitignore, Makefile, AGENTS.md, README.md
```

## Prerequisites and startup

Install Docker Engine or Docker Desktop with Compose v2.24.0 or newer, Make,
OpenSSL, Python 3.12 and uv, plus Node.js 24 with npm. Use the Docker
and runtime distributions for your platform on Apple Silicon or Linux AMD64.

```sh
make setup
make infra-up
make migrate
```

In separate terminals, run `make backend`, `make frontend`, and optionally
`make worker`. Open the landing page at `http://localhost:3000` and Swagger UI
at `http://localhost:8000/docs`. ReDoc is served at `/redoc` and the OpenAPI
document at `/openapi.json`.

`make setup` preserves existing environment files. On a fresh setup it generates
a local PostgreSQL password and fills in the matching backend URL. If the root
environment already exists, configure any newly created backend environment
using the existing PostgreSQL settings before migrating. For manual setup, copy
the root and backend `.env.example` files to `.env` in their respective
directories and the frontend example to `frontend/.env.local`.

For local frontend dependency changes, run `npm install` from `frontend/` and
include the updated `package-lock.json` with any manifest changes. CI and the
frontend image built through Docker Compose use `npm ci` for reproducible installs.

## Backend dependency installation

Use Python 3.12. `backend/pyproject.toml` declares the dependencies and
`backend/uv.lock` is the source of the exact versions. The pip exports include
hashes and platform markers from that lockfile.

### With uv

Run from the repository root. Use `uv sync --locked` for development and tests,
or `uv sync --locked --no-dev` for a runtime-only environment.

```sh
cd backend
uv sync --locked
```

### With pip

Run from the repository root. For production, install `requirements.txt`.
For development and tests, install both files in the same environment.

```sh
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
# For development and tests:
python -m pip install --require-hashes -r requirements.txt -r requirements-dev.txt
```

Use the runtime export for AWS build workflows that install with pip. For a
future Vercel Python project rooted at `backend/`, the project metadata and
lockfile are the primary installation inputs. The runtime export is available
for builds that use `requirements.txt`. See the
[Vercel Python runtime documentation](https://vercel.com/docs/functions/runtimes/python).

After an intentional lockfile update, regenerate both exports from `backend/`.
Keep the generated files in sync with `uv.lock`.

```sh
uv export --locked --no-dev --no-emit-project --format requirements.txt --output-file requirements.txt
uv export --locked --only-group dev --no-emit-project --format requirements.txt --output-file requirements-dev.txt
```

## Configuration

| Location | Setting | Usage |
| --- | --- | --- |
| Root `.env` | `POSTGRES_PASSWORD` | Required for Compose. Use a unique local password. |
| Root `.env` | `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PORT`, `VALKEY_PORT` | Defaults are `tenderpilot`, `tenderpilot`, `5432`, and `6379`. |
| Root `.env` | `BACKEND_PORT`, `FRONTEND_PORT`, `NEXT_PUBLIC_API_BASE_URL`, `CORS_ORIGINS` | Optional app profile ports and browser settings. Change the last two when changing published ports. |
| `backend/.env` | `DATABASE_URL` | Required for FastAPI and, by default, Alembic. Format is `postgresql+asyncpg://USER:PASSWORD@HOST:PORT/DATABASE`. Percent-encode reserved characters in credentials. |
| `backend/.env` | `MIGRATION_DATABASE_URL`, `DATABASE_SSL_MODE`, `DATABASE_SSL_ROOT_CERT` | Optional direct migration connection, TLS mode override, and custom CA path for verified TLS. |
| `backend/.env` | `APP_ENV`, `APP_NAME`, `API_V1_PREFIX`, `LOG_LEVEL`, `CORS_ORIGINS` | Process environment, identity, versioned route prefix, log verbosity, and JSON array of exact allowed browser origins. |
| `backend/.env` | `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_CONNECT_TIMEOUT`, `DB_POOL_RECYCLE`, `READINESS_TIMEOUT` | Connection limits and timeouts in seconds. Pool limits apply per API process. |
| `backend/.env` | `REDIS_URL`, `CACHE_CONNECT_TIMEOUT`, `CACHE_MAX_CONNECTIONS`, `CACHE_DEFAULT_TTL` | Cache URL, socket timeout, connection limit, and TTL in seconds. |
| `backend/.env` | `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CELERY_QUEUE`, `CELERY_WORKER_CONCURRENCY`, `CELERY_TASK_SOFT_TIME_LIMIT`, `CELERY_TASK_TIME_LIMIT`, `CELERY_TASK_MAX_RETRIES`, `CELERY_TASK_RETRY_DELAY` | Worker queue, runtime, retries, and endpoints. Local Valkey uses DB 0 for cache, DB 1 for the broker, and DB 2 for results. |
| `backend/.env` | `AI_PROVIDER`, `LLM_MODEL`, `EMBEDDING_MODEL`, `AI_API_KEY`, `AI_REQUEST_TIMEOUT`, `AI_MAX_RETRIES` | Reserved AI configuration. Provider, models, and credentials may remain empty. |
| `backend/.env` | `STORAGE_BACKEND`, `AWS_REGION`, `AWS_S3_BUCKET` | Reserved storage configuration. |
| `frontend/.env.local` | `NEXT_PUBLIC_API_BASE_URL` | Browser-visible URL including the API version prefix. Required at production build time. |

Local environment files are Git-ignored. Use deployment secret injection for
credentials and never place secrets in `NEXT_PUBLIC_*` variables. Host-mode
services read their own files. Compose profiles inject internal database and
Valkey endpoints and pass database credentials separately through
`DB_USER` and `DB_PASSWORD`.

## Docker

```sh
docker compose up -d --wait
docker compose --profile api --profile worker --profile web up -d --build --wait
docker compose --profile api run --rm backend alembic upgrade head
make infra-logs
make infra-down
```

The first command starts PostgreSQL and Valkey. The profile command also starts
the API, worker, and web containers. `make infra-down` stops the stack and
preserves both named volumes. The app containers run as non-root users. The
frontend uses the browser-visible API URL baked into its build.

## API and migrations

| Route | Response |
| --- | --- |
| `GET /api/v1/health` | HTTP 200 and `{"status":"ok"}` |
| `GET /api/v1/ready` | HTTP 200 and `{"status":"ready"}` when PostgreSQL and Valkey respond, or HTTP 503 and `{"status":"not_ready"}` when either fails |

Both routes return an `X-Request-ID`. Readiness verifies connectivity.
Run migrations explicitly before releasing code that depends on their schema.

```sh
make migrate
make migration MESSAGE="describe the schema change"
cd backend
uv run --locked alembic current
uv run --locked alembic upgrade head --sql
```

Revision `0001_enable_pgvector` runs `CREATE EXTENSION IF NOT EXISTS vector`.
Downgrade preserves the extension so other users of the database can continue
to use it. Future models can use the supplied UUID and timestamp mixins. Check
constraints should have descriptive names for the SQLAlchemy naming convention.

With the worker running, submit the probe and wait for its result.

```sh
cd backend
uv run --locked python -c 'from app.workers.celery_app import celery_app; print(celery_app.send_task("tenderpilot.probe").get(timeout=15))'
```

For the Compose stack, run the probe inside the worker container.

```sh
docker compose --profile worker exec worker python -c \
  'from app.workers.celery_app import celery_app; print(celery_app.send_task("tenderpilot.probe").get(timeout=15))'
```

## Commands and tests

| Command | Purpose |
| --- | --- |
| `make setup` | Create missing local environment files and install locked dependencies. |
| `make infra-up` / `make infra-down` / `make infra-logs` | Start, stop, or follow local infrastructure. |
| `make backend` / `make frontend` / `make worker` | Run development processes on the host. |
| `make migrate` / `make migration MESSAGE="..."` | Apply or scaffold migrations for the configured database. |
| `make test` | Run backend and frontend tests. Backend live integration tests skip without their dedicated URLs. |
| `make test-integration` | Run backend tests against a disposable Docker project, migrate its test database, then remove the test project and volumes. |
| `make lint` / `make format` | Check lint and formatting or apply supported fixes and formatting. |
| `make typecheck` | Run mypy and strict TypeScript checks. |
| `make build` | Build the API, worker, and frontend images through Compose. |

The backend suite covers settings, health responses, failure handling, CORS,
and live PostgreSQL/Valkey checks. The frontend suite covers API behavior,
configuration, status rendering, and accessible loading and retry controls.
GitHub discovers the supplied workflows when TenderPilot is the repository root.
In a larger checkout, the hosting repository's root workflows need to reference
these paths and working directories.

## Troubleshooting

- For a port conflict, update `POSTGRES_PORT` or `VALKEY_PORT` in the root
  environment and update the host-mode backend URLs. Compose-profile applications
  continue using the container ports.
- For a 503 from readiness, inspect structured API logs and `docker compose ps`.
  Check the database name, login, TLS mode, and cache URL. Docker's initial
  PostgreSQL credentials apply when the named volume is first initialized.
- For a browser connection error, check the API URL and exact origin spelling
  in `CORS_ORIGINS`. Rebuild the frontend when its production API URL changes.
- If a restricted local environment blocks Turbopack's build subprocess from
  opening a loopback port, use `npm run build -- --webpack` from `frontend/` with
  `NEXT_PUBLIC_API_BASE_URL` set.
- For a migration permission error, use a deployment role permitted to enable
  `vector`, or have the database administrator enable it before migrating.
- For a timed-out worker probe, check the worker, queue name, broker URL, and
  result backend. The worker and the submitting client must use the same queue.

## Deployment and next phase

See the [deployment guide](docs/architecture/deployment.md) for Vercel, EC2,
ECS, RDS, Neon, ElastiCache, Valkey, and S3. Architectural decisions are recorded
in [docs/decisions](docs/decisions).

The next phase is to design the relational tender schema, including source
provenance, stable identifiers, deduplication, document references, and
eligibility data. Validate those decisions with representative tender records
before building ingestion and search.
