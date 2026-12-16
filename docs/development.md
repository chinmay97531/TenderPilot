# TenderPilot

TenderPilot is a free government tender discovery and bid preparation platform
for Indian businesses and first-time applicants. The public catalog currently
supports keyword and reference search, filters, and details for GeM notices
published by NICSI. The [implementation roadmap](IMPLEMENTATION_PLAN.md)
tracks accounts, document intelligence, eligibility, and bid workflows.

## Architecture

```mermaid
flowchart LR
    Browser --> Web["Next.js public tender catalog"]
    Web -->|"Catalog requests"| API
    Browser -->|"Versioned HTTP API"| API["FastAPI modular monolith"]
    API -->|"Async SQLAlchemy"| PG[("PostgreSQL + pgvector")]
    API -->|"Async Redis client"| Cache[("Valkey")]
    BrokerClient["Celery client"] -->|"JSON jobs"| Cache
    Worker["Celery worker"] <-->|"Jobs and results"| Cache
    Worker -->|"Snapshot imports"| PG
    Migration["Alembic release job"] --> PG
```

See the [backend manifest](../backend/pyproject.toml) and [frontend manifest](../frontend/package.json) for direct runtime and development dependencies.

shadcn/ui uses checked-in component source and generator configuration.
Transitive dependencies and platform variants are recorded in the
[Python lockfile](../backend/uv.lock) and [frontend lockfile](../frontend/package-lock.json).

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
│   │   ├── integrations/, modules/, repositories/, services/
│   │   └── main.py
│   ├── alembic/versions/
│   ├── tests/
│   └── alembic.ini, pyproject.toml, uv.lock, requirements*.txt, Dockerfile, .env.example
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/{layout,ui}/
│   │   ├── features/
│   │   └── lib/, providers/, services/
│   ├── public/
│   └── package.json, package-lock.json, components.json, Dockerfile, .env.example
├── docs/{architecture,competition,decisions,evidence}/
├── deploy/demo/, postman/
├── scripts/
└── docker-compose*.yml, .env.example, .gitignore, Makefile, AGENTS.md, README.md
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

Use the minimal environment templates for Compose, the backend, and the
frontend. The database URL and local Compose password are populated on a fresh
setup. Set the backend account signing key when testing account workflows.
Gemini uses one optional backend-only key and explicit feature and data-access
flags. See the [configuration reference](configuration.md) for optional
settings, hosted infrastructure, and configuration precedence.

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
frontend uses the browser-visible API URL baked into its build. Catalog requests
use `API_INTERNAL_BASE_URL`, which defaults to `http://backend:8000/api/v1`
in Compose. Override it with a container-reachable address when using the
web profile with a separately hosted API.

## API and migrations

| Route | Response |
| --- | --- |
| `GET /api/v1/health` | HTTP 200 and `{"status":"ok"}` |
| `GET /api/v1/ready` | HTTP 200 and `{"status":"ready"}` when PostgreSQL and Valkey respond, or HTTP 503 and `{"status":"not_ready"}` when either fails |
| `GET /api/v1/tenders` | Paginated public catalog with keyword, reference, location, financial, date, source, status, and published exemption filters. |
| `GET /api/v1/tenders/{id}` | Public detail with source, document, and corrigendum links. Returns 404 for unknown IDs. |

API routes return an `X-Request-ID`. Readiness verifies connectivity.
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
Revision `0002_tender_catalog` adds the catalog, full-text index, document
and corrigendum links, ingestion jobs, and revision history.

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

## Populate the public catalog

Save the public [NICSI GeM Bids page](https://nicsi.nic.in/nicsi/nicsi-gem-bids/)
as UTF-8 HTML within `local-data/`. Save each rendered page separately when
using the issuer's pagination. Apply migrations before importing.

```sh
make migrate
cd backend
uv run --locked python -m app.modules.import_gem ../local-data/nicsi-current.html
```

Open `/tenders` to browse the catalog. Repeated imports are safe. Preserve
file modification times when moving captures to retain their observed order.
See [source provenance and access decisions](architecture/tender-sources.md).

For periodic imports, set `FETCH_DATA=true`, configure `GEM_SNAPSHOT_PATH`,
and choose a positive `GEM_SYNC_INTERVAL_SECONDS`. Leave
`GEM_LIVE_AUTHORIZED=false` for snapshot-only operation. Start the worker with `make worker` and run
`uv run --locked celery -A app.workers.celery_app:celery_app beat` from
`backend/` in a separate terminal. In Compose, mount the snapshot read-only
and set its in-container path. Replace the file atomically before an import.

### Import a local GeM JSON response

Use an authorized local capture or the repository's synthetic fixture. The
command makes no requests to GeM. New JSON-only tenders and unverified
document links stay out of the public catalog.

From the repository root, configure a disposable or private PostgreSQL
database and apply migrations. Then run the import from `backend/`.

```sh
make migrate
cd backend
uv run --locked python -m app.modules.import_gem_json tests/fixtures/gem-listing-synthetic.json
```

Run the same command again to verify replay. A completed run may report rejected
records with `error: "invalid_records"`. A failed run reports its committed
counts and exits with status 1. The import uses the file's modification time
as the observation timestamp. Preserve the capture timestamp when copying a
file. [Connector contract and storage details](architecture/tender-sources.md)

### Bounded GeM connector ingestion

After GeM confirms automated listing access and the applicable limits, apply
migrations and run this command from `backend/`. Set the delay to at least the
interval permitted by GeM. The example uses two seconds.

```sh
FETCH_DATA=true uv run --locked python -m app.modules.ingest_gem --live-approved \
  --max-pages 10 --max-records 100 --request-delay 2
```

Add `--dry-run` for a no-write validation run. This still requests live
listings and requires approval. Use `--start-page N` to start a new run from a
specific page or `--resume RUN_ID` to continue an earlier run against the same
database. The command reserves room for a full ten-record page before fetching
it. It prints a JSON report with the run ID, committed checkpoint, counts, and
request timing. Records and candidate documents remain private.
[GeM checkpoint and date behavior](architecture/tender-sources.md)

### Audit or backfill stored GeM normalization

With the local TenderPilot PostgreSQL database configured, run from
`backend/`:

```sh
uv run --locked python -m app.modules.backfill_gem --dry-run
uv run --locked python -m app.modules.backfill_gem --apply
```

The dry run reports current and projected coverage. Apply updates private
normalized fields and records changed fingerprints. It uses only stored raw
metadata and preserves existing public rows, identities, and document
visibility. Run the dry run again to verify the stored coverage and check
that no further changes are pending.
[Live normalization audit](GEM_NORMALIZATION_AUDIT.md)

## Frontend and API integration

Visitors can explore the public catalog from `/` without an account. Returning sessions continue to onboarding or the workspace. Use `/sign-in` for direct access. The product guide lives at `/about`, published notices at `/tenders`, and the assistant at `/assistant` or in the floating panel.

The interface defaults to dark mode and remembers light, dark or system preferences. Use Ctrl/⌘ K to search. The Imported metric counts first storage of visible notices. Expand the source details to check observation time and job status. Dashboard counts link to their catalog filters and use seven calendar days in India, including today. The saved count shows a lower bound when the workspace returns its 20-item limit. [See the design audit and browser captures](evidence/ux/README.md).

To run the app locally from the repository root:

```sh
make setup
make infra-up
make migrate
```

Start `make backend` and `make frontend` in separate terminals. Visit
`http://localhost:3000`. FastAPI listens on `http://localhost:8000` and the
default API prefix is `/api/v1`. Set `NEXT_PUBLIC_API_BASE_URL` to the versioned
browser-visible URL and keep the exact frontend origin in backend
`CORS_ORIGINS`. Set `API_INTERNAL_BASE_URL` when Next.js should use a different
server-to-server URL. The included Compose frontend defaults to
`http://backend:8000/api/v1` for those requests.

Public pages use only published catalog records. An empty catalog is
expected when the local database contains only private captures. Enable
`ENABLE_UI_PREVIEWS=1` to see the optional overview with the real public
catalog total. Other account and workflow screens are illustrative.
[Endpoint mapping and integration boundaries](architecture/frontend-backend-integration.md)

### Local preview for private tender records

The public catalog only shows published records. To inspect private records
already in your local database, run the backend and frontend on loopback and
enable the development catalog explicitly. The frontend uses the same secret
as FastAPI. Generate a new one in the ignored local data directory.

From the repository root, confirm the existing PostgreSQL mapping:

```sh
docker compose port postgres 5432
docker compose up -d --wait postgres valkey
mkdir -p local-data
(umask 077; openssl rand -hex 32 > local-data/dev-catalog-token)
```

Set the root `.env` `POSTGRES_PORT` and the host in `backend/.env`
`DATABASE_URL` to match the existing database. This workspace uses
`127.0.0.1:15432` for PostgreSQL. Ensure `backend/.env` allows exactly
`http://127.0.0.1:3000` in `CORS_ORIGINS` for these commands. If either
application port is already in use, substitute a free loopback port and update
the frontend URLs and backend CORS origin to match.

In the backend terminal:

```sh
cd backend
APP_ENV=development .venv/bin/python -m alembic current
# Run the following only if the local schema needs upgrading.
APP_ENV=development .venv/bin/python -m alembic upgrade head
APP_ENV=development DEV_CATALOG_ENABLED=true \
  DEV_CATALOG_TOKEN="$(cat ../local-data/dev-catalog-token)" \
  .venv/bin/python -m uvicorn app.main:create_app --factory \
  --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

In the frontend terminal:

```sh
cd frontend
DEV_CATALOG_TOKEN="$(cat ../local-data/dev-catalog-token)" \
  API_INTERNAL_BASE_URL=http://127.0.0.1:8000/api/v1 \
  NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1 \
  npm run dev -- --hostname 127.0.0.1
```

Open `http://127.0.0.1:3000/development` in a private browser window. Sign in
as `tenderpilot` using the contents of `local-data/dev-catalog-token` as the
password. The preview lets you browse records, view counts, and inspect stored
ingestion history. Close the private browser window when finished. The
development mechanism is intended for direct loopback connections. Production
builds and the Compose web profile use the public catalog.
[Full integration audit](architecture/full-integration-audit.md)

## Tender coverage and local documents

Start PostgreSQL and Valkey using the current Compose mapping, then apply the
database migrations from the backend virtual environment.

```sh
docker compose up -d --wait postgres valkey
cd backend
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m app.modules.backfill_gem --dry-run
```

Follow the [local preview startup commands](#local-preview-for-private-tender-records)
for FastAPI and Next.js. Import only PDFs you already have authorization to use
and keep them in the ignored `local-data/` directory. In the backend terminal:

```sh
.venv/bin/python -m app.modules.tender_documents import --tender TENDER_UUID --path ../local-data/input.pdf --kind bid
.venv/bin/python -m app.modules.tender_documents worker
```

The same module offers bounded processing, status, retry and reprocessing
commands. The preview shows document versions, extracted pages and tables,
and provides a protected PDF view. Live GeM access requires authorization.
Regular-bid-only source ingestion is pending verification of its filter.

- [GeM filter investigation](architecture/gem-filter-investigation.md)
- [Tender data coverage and backfill](architecture/tender-data-coverage.md)
- [Document worker commands and APIs](architecture/document-processing.md)
- [Document storage and acquisition](architecture/document-storage.md)
- [Phase 5 and 6 verification](architecture/phase-5-6-verification.md)

## AI tender intelligence

Phase 7 adds protected, evidence-backed analysis of processed tender PDFs.
Use the existing [local preview setup](#local-preview-for-private-tender-records)
and apply `alembic upgrade head` before starting the API. For verification with
a clearly synthetic tender under the reserved synthetic source, set
`AI_ENABLED=true` and `AI_PROVIDER=mock` for the API and worker. This uses
PydanticAI’s deterministic FunctionModel and incurs no external calls.

From `backend/`:

```sh
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m app.modules.analyze_tender config
.venv/bin/python -m app.modules.analyze_tender worker
# Use a separate terminal for administrative commands.
.venv/bin/python -m app.modules.analyze_tender queue --tender TENDER_UUID
.venv/bin/python -m app.modules.analyze_tender status --tender TENDER_UUID
.venv/bin/python -m app.modules.analyze_tender process --limit 1
.venv/bin/python -m app.modules.analyze_tender retry --tender TENDER_UUID
.venv/bin/python -m app.modules.analyze_tender stats
PYDANTIC_AI_NO_BANNER=1 .venv/bin/python -m app.modules.evaluate_ai
```

Use **Open AI tender intelligence** from the authorized tender detail to request,
view and reuse analysis. Document links open the corresponding protected
page. Gemini uses the backend key after explicit external and private document
processing authorization. See the [Gemini setup](architecture/gemini.md).
[Architecture and provider setup](architecture/ai-intelligence.md)

[Context and citations](architecture/ai-context-preparation.md) ·
[Analysis schemas](architecture/ai-analysis-schemas.md) ·
[Evaluation](architecture/ai-evaluation.md) ·
[Verification](architecture/phase-7-verification.md)

## Document indexing and search

The loopback preview supports versioned passage search over extracted tender
documents. Set `RAG_ENABLED=true` and `RAG_PROVIDER=mock` for offline use,
apply migration `0009_document_retrieval` to a local database, and start the
existing document worker. See the [retrieval guide](architecture/document-retrieval.md)
for API routes, operator access, configurations, and verification.

## Tender assistant

The authorized loopback preview can answer tender questions with retrievable
document citations and account-owned conversation history. See the
[assistant and evaluation guide](architecture/tender-assistant.md)
for local setup, guarded external evaluation, and benchmark commands.

## Reviewed private tender eligibility

The authorized preview can compare an owned business profile with verified
requirements and explain the result using cited documents. Candidate
extraction requires administrator review before any rule is evaluated.
See the [Phase 9 setup, API and evaluation guide](architecture/private-eligibility.md).

## Bid preparation

The authorized preview can turn a current eligibility assessment into an
account-owned checklist, document register, financial breakdown, and printable
preparation report. Apply migration `0012_bid_preparation` on an isolated
local database. See the
[Phase 10 preparation guide](architecture/bid-preparation.md).

## Recommendations and alerts

The account workspace can rank public tenders from saved interests, keep
saved searches, and show in-app alerts for matches, deadlines, and review
changes. Apply migration `0013_alerts` on an isolated local database. See the
[Phase 11 recommendations guide](architecture/recommendations-alerts.md).

## Accounts and eligibility

Phase 8 adds account registration, cookie sessions, a resumable business
profile and deterministic assessment of reviewed public tender clauses.
The existing private GeM preview retains its separate local credentials.

Set a random `AUTH_SIGNING_KEY` in `backend/.env` using
`openssl rand -hex 32`. Set `CORS_ORIGINS` to the frontend browser origin
and use that same hostname throughout. Start the existing PostgreSQL and
Valkey services, migrate, and run the backend and frontend:

```sh
docker compose up -d --wait postgres valkey
cd backend
.venv/bin/python -m alembic upgrade head
.venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-proxy-headers
```

In a second terminal, run `npm run dev` in `frontend/`. Create a development
user through `/account/register` using synthetic account details. Use
`AUTH_DEV_OUTBOX=true` in development only if you need to exercise local
verification or password reset. The configured operator reads and removes
delivery codes from ignored `local-data/account-outbox/`. There is no
external email provider configured.

Use **Check personal eligibility** from a public tender to assess, review
gaps, manage checklist progress or save the tender. The trusted operator
release step requires a completed current Phase 7 analysis, reviewed rules
and permission to republish cited excerpts from linked public documents:

```sh
cd backend
.venv/bin/python -m app.modules.release_eligibility --tender TENDER_UUID --analysis ANALYSIS_UUID --rules ../local-data/reviewed-rules.json --confirm-release
.venv/bin/python -m app.modules.evaluate_eligibility
```

[Authentication](architecture/authentication.md) ·
[Business profiles](architecture/business-profiles.md) ·
[Eligibility engine](architecture/eligibility-engine.md) ·
[Reviewed rules](architecture/eligibility-rule-model.md) ·
[Evaluation](architecture/eligibility-evaluation.md) ·
[Verification](architecture/phase-8-verification.md)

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
snapshot imports, catalog requests, and live PostgreSQL/Valkey checks.
The frontend suite covers API behavior,
configuration, status rendering, and accessible loading and retry controls.
GitHub discovers the supplied workflows when TenderPilot is the repository root.
In a larger checkout, the hosting repository's root workflows need to reference
these paths and working directories.

## Troubleshooting

- For a port conflict, update `POSTGRES_PORT` or `VALKEY_PORT` in the root
  environment and update the host-mode backend URLs. Compose-profile applications
  continue using the container ports.
- For a 503 from readiness, find the `dependency.unavailable` log for the response
  request ID in the backend process's stderr. Uvicorn access logging is separate.
  It identifies the failed PostgreSQL or Valkey check, the exception
  type, elapsed time, and whether the readiness deadline expired. A
  `dns_error` points to hostname resolution from the API process. Check the
  service hostname and that its DNS zone is reachable from that process.
- For a readiness deadline failure, measure a fresh process and a warm
  connection separately. The readiness budget includes SQLAlchemy's first
  connection setup, `SELECT 1`, and connection cleanup. Choose
  `READINESS_TIMEOUT_SECONDS` from measured cold checks and keep the probe
  client timeout above the server budget. The frontend readiness request
  allows 25 seconds.
- Host-mode backend and Alembic commands run from `backend/` and read
  `backend/.env`. Process environment variables take precedence. The local
  Compose backend profile overrides service URLs with its Docker service names.
  Use host mode or inject cloud URLs in the deployment environment for cloud
  services. The readiness probe checks the runtime database and cache.
- For a browser connection error, check the API URL and exact origin spelling
  in `CORS_ORIGINS`. Rebuild the frontend when its production API URL changes.
- If a restricted local environment blocks Turbopack's build subprocess from
  opening a loopback port, use `npm run build -- --webpack` from `frontend/` with
  `NEXT_PUBLIC_API_BASE_URL` set.
- For a migration permission error, use a deployment role permitted to enable
  `vector`, or have the database administrator enable it before migrating.
- For a timed-out worker probe, check the worker, queue name, broker URL, and
  result backend. The worker and the submitting client must use the same queue.

## Frontend design and prototype gallery

See the [frontend design guide](architecture/frontend-design.md) for the
glass surfaces, theme behavior, and review workflow. Set
`ENABLE_UI_PREVIEWS=1` in the frontend process environment and visit `/preview`
to review the illustrative authenticated screens. The gallery is disabled by
default and its example interactions use local state.

## Production release and judge demo

See the [release audit](architecture/production-readiness.md) and
[deployment guide](architecture/deployment.md) for configuration,
worker/Beat startup, health and zero-cost hosting limits. Use the
[Neon runbook](architecture/neon-release.md) before an approved cloud
migration. The [local performance benchmark](architecture/production-performance.md)
reports observed synthetic workloads, not hosted capacity.

To rehearse an empty install, populated upgrades and rollback on a disposable
database, run `./scripts/test-integration.sh --migrations`. `make scheduler`
starts the local Beat process; `make worker` alone does not dispatch periodic
alerts. Never run two active schedulers for the same environment.

The authenticated judge demo uses a separate database and clearly fictional
evidence. It does not publish private preview tenders or make external AI
calls. Follow the [judge demo runbook](judge-demo.md) for
loopback HTTPS setup and the walkthrough.
