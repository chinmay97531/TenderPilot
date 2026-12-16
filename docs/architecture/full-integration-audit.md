# Full frontend and backend integration audit

## Root cause

The default catalog was empty because the repository requires
`catalog_visible = true` and all 100 local records were private. The public
FastAPI instance returned HTTP 200 with an exact total of 0 and no items.
Readiness returned 200. The unfiltered request applies no type, status, or date
predicate. It defaults to closing-date order, page 1, and 20 records per page.
Next.js read the same versioned API using an uncached request and rendered the
empty response. There was no stale cache or transformation error in this path.

There was also a configuration mismatch. The running Compose service mapped
host port 15432 to PostgreSQL port 5432 inside the container. The root `.env`
still specified host port 5432, so recreating the service from that file would
target the wrong port for this setup. The backend `.env` already targeted
`127.0.0.1:15432` and the `tenderpilot` database. The CLI and FastAPI both
load `Settings()` from the backend directory and use the same database engine
factory. A read-only connection built with those settings and the API both
found the same 100 references. The ignored root environment file was aligned
to the running container. Existing containers and datasets were preserved.

## Backend inventory

Every implemented API operation is listed in the integration matrix below.
FastAPI generates the schema from the typed routes. The default OpenAPI
surface includes the public routes. The four private routes are registered
only when the backend explicitly enables the development catalog.

| Modules | Responsibility | Integration status and action |
| --- | --- | --- |
| `app/main.py`, `api/v1/router.py`, `core/config.py` | App factory, lifespan, route registration, settings, CORS | Internal backend service. Gates the optional private router. |
| `core/middleware.py`, `core/errors.py`, `core/logging.py` | Safe error responses, request IDs and structured logs | Internal backend service. The browser displays safe error states. |
| `core/cache.py`, `db/session.py` | Valkey clients and TTL helpers, async PostgreSQL pooling and readiness | Internal backend service. Liveness and readiness surface application status. Catalog queries use PostgreSQL directly. |
| `db/models/__init__.py`, `db/models/tender.py`, Alembic | Base mixins, tenders, categories, sources, documents, corrigenda, revisions, ingestion jobs, pgvector setup | Internal backend service. Catalog and monitoring use explicit projections. Raw metadata and revision fingerprints stay internal. |
| `api/v1/endpoints/health.py`, `schemas/health.py` | Process liveness and combined dependency readiness | Fully integrated. See matrix. |
| `api/v1/endpoints/tenders.py`, `repositories/tenders.py`, `schemas/tenders.py` | Catalog list, detail, aggregates, text search, filters and pagination | Fully integrated on public and authorized local routes. |
| `api/v1/endpoints/development.py`, `repositories/ingestion.py`, `schemas/development.py` | Loopback credential gate and safe projection of stored source and run history | Fully integrated in the local development UI. Historical runs contain no individual request-failure or latency counts. |
| `integrations/tenders/source.py` | Connector protocol and typed normalized records | Internal backend service. |
| `integrations/tenders/gem.py`, `services/tender_ingestion.py`, `modules/import_gem.py` | Local issuer snapshot parsing and imports, deduplication, revisions and verified snapshot links | Internal backend service. Published rows feed the public catalog. |
| `integrations/tenders/gem_http.py`, `gem_connector.py` | GeM session/CSRF, bounded listing access, normalization, connector PDF/flag methods | Internal backend service. The frontend reads stored records. The standalone probe is operational tooling. No external requests were sent in this audit. |
| `services/source_ingestion.py`, `modules/import_gem_json.py` | Saved capture loading, private upsert, checkpoint and run persistence | Internal backend service. Run summaries are exposed in the authorized history view. |
| `services/gem_ingestion.py`, `modules/ingest_gem.py` | Bounded CLI ingestion, dry run, retry delays and resume | Internal backend service. No ingestion trigger in the UI. |
| `services/gem_backfill.py`, `modules/backfill_gem.py` | Local coverage audit and normalization backfill | Internal backend service. Normalized data appears in the authorized catalog. |
| `workers/celery_app.py` | Worker probe, local snapshot ingestion task and optional snapshot schedule | Internal backend service. Live GeM scheduling is outside this integration. |
| Auth, AI and storage settings | General configuration placeholders for future services | Not implemented as account authentication, AI workflows, document processing, or a user vault. |

## Frontend inventory

| Page | Connected functionality and current state |
| --- | --- |
| `/` | Public landing example and latest notices use the public catalog, ordered by most recent observation. The connectivity indicator uses liveness and readiness. Empty data stays empty. |
| `/tenders` | Public search, reference and supported filters, sorting, pagination, links, list/cards, empty and error states. |
| `/tenders/[id]` | Public tender details and linked documents, with real 404 for missing or private UUIDs. Eligibility and AI sections disclose that assessment is unavailable. |
| `/development` | Credential-gated overview, recent observed tenders, full-scope metrics, and backend status. |
| `/development/tenders`, `/development/tenders/[id]` | Shared glass catalog/detail components with authorized fields, ministry filter, dates, type, quantity and parent reference. |
| `/development/ingestion` | Credential-gated read-only source and run history with pagination, status, persisted counters and checkpoint summary. |
| `/preview` | Opt-in public overview using real public metrics and recent notices. |
| `/preview/explore` | Opt-in public catalog preview with links to the real public catalog. |
| `/preview/recommended`, `/preview/saved`, `/preview/bids` | Labeled examples. Recommendations, saved records and bid actions have no persistence API. |
| `/preview/vault`, `/preview/eligibility`, `/preview/audit`, `/preview/assistant` | Labeled examples. Upload/checklist interactions illustrate local UI state. Messaging is disabled. |
| `/preview/notifications`, `/preview/profile`, `/preview/settings` | Labeled examples. Theme toggle is local UI behavior. Account preferences, notifications and profiles have no API. |
| `/preview/login`, `/preview/register`, `/preview/onboarding` | Labeled form prototypes. Credentials and form submission are disabled. Onboarding steps are illustrative. |

Catalog path, keyword debounce, filter submission, list/card view and
page transitions retain URL state. Replacing pending keyword input clears
the previous debounce timer. App Router resolves navigation state.
Cancellation of an already-started server request was not demonstrated.
Private SSR and server API requests are uncached. The public page never
calls the private API.

## Integration matrix

Routes use the configured API prefix, which is `/api/v1` by default.

| Capability | API endpoint | Frontend page | Integration status | Actual verification |
| --- | --- | --- | --- | --- |
| Liveness | GET `/health` | Landing and local overview | Fully integrated | HTTP 200 and connected state |
| Readiness | GET `/ready` | Landing and local overview | Fully integrated | HTTP 200 with real PostgreSQL and Valkey. Automated UI covers HTTP 503. |
| Public catalog | GET `/tenders` | Landing, public catalog, explore preview | Fully integrated | Zero records with the real database’s publication permissions. Snapshot integration tests cover public results. |
| Public tender detail | GET `/tenders/{tender_id}` | Public details | Fully integrated | Real private UUID returned 404 through both FastAPI and Next.js. Snapshot integration tests cover a public detail and linked document. |
| Public aggregate | GET `/tenders/overview` | Public overview preview | Fully integrated | Exact public count of zero against the real database |
| Development catalog | GET `/development/tenders` | Development catalog | Fully integrated | 100 references matched PostgreSQL in order across five 20-item pages. Reference, keyword, type, ministry, and source queries verified. |
| Development detail | GET `/development/tenders/{tender_id}` | Development tender detail | Fully integrated | Real record title, parent and normalized date checked. No raw metadata or unverified documents in the response. |
| Development aggregate | GET `/development/overview` | Development overview | Fully integrated | 100 accessible records, 0 regular bids, 100 reverse auctions and 100 future deadlines at verification time |
| Source and ingestion history | GET `/development/ingestion` | Ingestion history | Fully integrated | Source and one successful stored run matched PostgreSQL. No raw checkpoint or exception data. |
| Account, alerts, bid workspace, AI, extraction and document processing | No API | Opt-in prototypes | Not implemented | Clearly labeled or disabled |
| Remote private administration and verified documents for these live records | No approved remote auth or linked document data | Local preview only | Blocked by authorization or data availability | Local preview rejects invalid credentials, off-loopback clients and cross-site browser requests. |

## Database verification

| Measurement | Verified count |
| --- | ---: |
| Total stored tenders / GeM records | 100 / 100 |
| Public / private | 0 / 100 |
| Regular bids / reverse auctions | 0 / 100 |
| Duplicate source-reference pairs / provider identities | 0 / 0 |
| Accessible in development / returned across API pages | 100 / 100 |
| Rendered on an unfiltered catalog page | 20 of 100 |
| Missing ministry / department | 30 / 3 |
| Missing normalized category / quantity / start / close / parent reference | 0 / 0 / 0 / 0 / 0 |
| Missing organization, state, city, description, estimated value, EMD and MSME exemption | 100 each |
| Verified published dates for these GeM records | 0 |
| Stored linked / unverified document rows | 0 / 100 |
| Recorded / successful ingestion runs | 1 / 1 |
| Fetched / inserted / updated / skipped / failed in the stored run | 100 / 100 / 0 / 0 / 0 |
| Source pages recorded in the stored run | 10 |

The legacy GeM `published_on` column holds the source start day. The API
exposes it as `starts_on` and presents the normalized timestamp when available.
No source status meaning was assigned to numeric GeM codes. The deadline
metric reflects a future close and the existing deadline-derived status.
Public GeM type can be derived from its published reference. Connector-only
ministry, quantity, exact start time and parent reference stay private even
when a record also has a separately published issuer snapshot. Unverified
document links are excluded.

## Changes made

- `backend/app/core/config.py` and `main.py` gate registration. The new
  `api/v1/endpoints/development.py`, `repositories/ingestion.py`, and
  `schemas/development.py` expose read-only local operations.
- `api/v1/endpoints/tenders.py`, `repositories/tenders.py`, and
  `schemas/tenders.py` now serve normalized authorized fields and aggregates.
  `tests/test_development_access.py` and
  `tests/test_gem_normalization_backfill.py` cover access, projection, and
  private document filtering.
- `frontend/src/proxy.ts`, `lib/development-auth.ts`, and the
  `app/(public)/development/` routes enforce local browser access and add the
  private overview, catalog, tender detail and ingestion views.
- `features/tenders/` now shares the catalog and detail screens, adds
  overview and ingestion response schemas, and extends filters and rendering.
  The landing, public route wrappers, and opt-in preview use shared code.
  `lib/api-client.ts` supports server-side bearer auth and rejects redirects.
  `services/status.ts` and `features/status/` use both health operations.
- Updated all three environment examples and the README. Aligned the ignored
  local root `.env` PostgreSQL port. No dependencies, migrations, publication
  flags or real tender and ingestion data were changed.

## Security and deployment

The preview requires Next.js development mode and a shared random secret.
Next.js challenges on the server, repeats authorization before private data
access, and sends the bearer token directly to a numeric loopback address.
FastAPI checks development mode, the explicit enable flag, the socket peer,
the Host header and the bearer token. Start it with `--no-proxy-headers`.
Successful private data and web responses carry private no-store cache
headers. Production rejects enabled private API settings, and the production
frontend returns 404 for the preview even when a token is present.
The preview is designed for a browser and application processes running on
the same machine over loopback.

## Local startup instructions

The [README startup commands](../development.md#local-preview-for-private-tender-records)
use `docker compose` for the existing services, Python from `backend/.venv`
for Alembic and Uvicorn, and `npm run dev` for Next.js. They work with the
existing virtual environment without a host `uv` executable. In this
workspace Docker publishes PostgreSQL on `127.0.0.1:15432`. The documented
default frontend and API ports are 3000 and 8000. This audit used 13101 and
18098 on loopback to leave the existing frontend process alone.

## Checks and evidence

| Command or check | Result |
| --- | --- |
| Backend `.venv/bin/pytest` with temporary Docker PostgreSQL and Valkey | 87 passed with no skips |
| Backend `.venv/bin/ruff check .`, `.venv/bin/ruff format --check .`, `.venv/bin/mypy app` | Passed |
| Frontend `npm test` | 27 passed |
| Frontend `npm run lint`, `npm run typecheck`, `npm run format:check` | Passed |
| `docker build backend` and `docker build frontend` with the versioned public API build argument | Both production images built. The production frontend returned HTTP 404 for a private route even with a valid-format token. The production backend omitted private OpenAPI routes and rejected the enable flag. |
| `.venv/bin/alembic upgrade head` and `.venv/bin/alembic check` against disposable PostgreSQL | Passed with no pending schema operations |
| `.venv/bin/alembic current` and `.venv/bin/alembic check` against the existing development database | `0004_connector_checkpoint` at head, no pending operations |
| Read-only PostgreSQL, FastAPI, and Next.js checks against existing development data | 100 matching references, correct aggregates and public/private separation. Invalid filter inputs and unauthorized requests returned the expected errors. |
| Chromium desktop, tablet and mobile | Real catalog paging, search, no-bid filter empty state, mobile reference filter and tender details, overview and ingestion history. The browser pass reported no page exceptions or hydration errors. |

Private screenshots of the desktop catalog, mobile detail, tablet overview
and tablet ingestion history were saved under the ignored workspace
directory `local-data/full-integration-audit/`. The audited private
references, credentials and screenshots are absent from the report and Git.

## Remaining gaps

Shared or deployed private access needs application identity and role-based
authorization. Account and product workflows in the prototype gallery still
need backend implementations. Document verification and processing are
unavailable for the stored GeM run. Historical per-request metrics are not
persisted. A rate-limit condition can be displayed when its cooldown or
sanitized issue was recorded. External document availability and live GeM
connectivity were outside this audit, and no new upstream requests were made.
