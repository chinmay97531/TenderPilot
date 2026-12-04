# TenderPilot platform audit

**Date** 3 December 2026 IST  
**Baseline** Git `a73a380`, with a clean tracked worktree at the start of the
audit. Scope includes the original platform requirements, the implementation
plan, and the approved public redesign and prototype scope.

## Executive assessment

TenderPilot has a real public discovery application with a relational
catalog, sourced notice links, a snapshot importer, and a styled public
frontend. The public frontend calls the FastAPI contracts through Next.js
server components. The dashboard gallery is an opt-in review surface with
fictional examples. Accounts, private workspaces, and procurement AI remain
product gaps.

Seven real NICSI GeM notices were imported into disposable PostgreSQL. Replay
made zero changes. The production frontend returned search results and tender
details from that database through FastAPI, and a worker and Beat processed a
scheduled import through Valkey. The configured local database was reachable on
retry and had no public tender table. One official PDF downloaded in full.
The public detail route renders a missing-tender page with HTTP 200 while the API
returns HTTP 404.

## Architecture and boundaries

| Area | Current implementation and evidence |
| --- | --- |
| Frontend | Next.js App Router, server-rendered public catalog, scoped client interactions, Zod response validation, and persisted themes. The route inventory is `/`, `/tenders`, `/tenders/[id]`, and the switchable `/preview/[[...screen]]` group. Fifteen preview scenes use isolated examples. |
| HTTP API | FastAPI exposes health, readiness, list, and one-detail operations. Async SQLAlchemy scopes sessions to requests. Request-ID and error handling sanitize application errors. CORS is configured for GET. |
| PostgreSQL | Seven catalog tables plus Alembic tracking. UUID keys, source identity, category relations, child links, revisions, and job history are represented. PostgreSQL full-text search uses a stored tsvector and GIN. pgvector DDL enables the extension for future work. |
| Valkey and Celery | Valkey provides the readiness ping, Redis-compatible task broker, and result backend. The cache helpers have no catalog callers. Celery has a probe and one snapshot task. Beat can be configured by the operator and is a separate process. |
| Source adapter | The only implemented source reader parses an operator-supplied NICSI GeM HTML snapshot. It retains source IDs, listing and official links, dates, and PDF links. Additional portals have written access notes. |
| AI and storage | Settings support a provider name, model names, API key, limits, and a storage mode. All AI settings were unset in the audited backend configuration. No app caller invokes an LLM, embeds content, implements object storage, or stores reference spans. |
| Packaging and delivery | Backend uses Python 3.12, uv lockfile plus pip exports, and a non-root production runtime image. Frontend uses Node 24, npm lockfile, and a standalone non-root runtime image. Compose isolates ports on loopback by default. Backend and frontend have separate CI workflows and deployment is documented as a future option. |

### Dependencies and operational shape

`pydantic-ai-slim` and the Python `pgvector` binding are provisioned for
future features. No application module consumes their Python APIs. The
database extension comes from the container/migration rather than the Python
binding. HTTPX appears in backend tests. The readiness indicator uses
TanStack Query while catalog reads use server-side fetch. These are candidates
for package review, with removal contingent on future deployment and testing
requirements. Existing npm and Python lockfiles are the baselines used for
advisory checks.

### Data quality and source access

| Observation | Result |
| --- | --- |
| Existing local PostgreSQL | Initial connection was refused. A read-only retry connected and confirmed there is no `public.tenders` table. There is no existing public catalog to count in that database. No migrations or imports were run there. |
| Disposable PostgreSQL import | The real saved snapshot inserted seven tenders. Replaying it processed seven notices and changed zero rows. SQL found seven stored rows, zero duplicate source/reference pairs, zero passed or missing deadlines, zero missing publication dates, and zero records without documents. Estimated value, EMD, category, state, city, and MSME exemption were missing on all seven. |
| Saved production-source HTML snapshot | Parsed seven distinct references, with zero duplicates after normalization. All seven had published start dates, closing timestamps, and PDF links. Zero had a passed closing timestamp at the time of the audit. |
| Fields the adapter populates | Bid reference, description as title, stable issuing organization and department, dates, and source and document links. |
| Fields the adapter leaves unknown | Estimated value, EMD, category, state, city, documented MSME exemption, independent tender description, formal status, and formal amendments. For this source scope those fields remain unset until supported by evidence. |
| Existing source authorization | NICSI's non-commercial reuse policy and public notice listing were reviewed. The adapter reads saved public HTML. Automated direct GeM, archive traversal, CAPTCHA handling, and source-side checkpoints remain outside the implemented path. |
| Document sample | Two same-origin NICSI links returned HTTP 206, `application/pdf`, and a PDF signature. One was also downloaded in full with a 1 MiB cap. It returned HTTP 200 and 198,049 bytes. Transfer stayed in memory. Broader access remains unverified. |

[NICSI GeM notices](https://nicsi.nic.in/nicsi/nicsi-gem-bids/)
[NICSI copyright policy](https://nicsi.nic.in/nicsi/copyright-policy/)
[Source design](architecture/tender-sources.md)
[Historical challenge evidence](evidence/build-with-codex.md)

## Findings register

Severity describes impact. Priority describes the proposed delivery order.
**P0** is a critical blocker. **P1** is core product functionality. **P2**
is an important improvement. **P3** is an optional enhancement. **S**, **M**,
**L**, and **XL** indicate increasing implementation complexity. Static
risks are labeled as such, with verification proposed in the roadmap.

| ID | Issue and current status | Affected files | Severity · Priority | Recommended solution | Dependencies · Complexity |
| --- | --- | --- | --- | --- | --- |
| TP-001 | **Recovered environment failure.** Docker initially returned EOF. The retry started both data services and enabled live checks. The configured local database still has no public catalog table. | `docker-compose.yml`, `scripts/test-integration.sh`, `README.md` | Medium · P2 | Document how to distinguish daemon failures from app failures and bootstrap a migrated catalog in an isolated project. | Docker host and disposable integration services · S |
| TP-002 | **Environment drift observed.** The workspace lacked an available macOS SWC binary during the first Next build. The fallback attempted a user-level cache and failed with EPERM. The compiler is pinned in the npm lockfile. | `frontend/package-lock.json`, `frontend/Dockerfile`, `scripts/setup.sh` | Medium · P2 | Document how to diagnose missing optional native packages and use a clean npm install with a scoped cache. Preserve frozen installs in CI. | Node 24 and npm registry access · S |
| TP-003 | **Tooling gap.** `uv` is unavailable on the host PATH. Existing venv supports independent checks. `make setup` and integration commands expect uv. | `Makefile`, `scripts/setup.sh`, `scripts/test-integration.sh`, `README.md` | Medium · P2 | Supply a reproducible local audit and CI runbook for uv availability, and document equivalent locked pip setup for supported checks. | Python 3.12, uv or pinned pip exports · S |
| TP-004 | **Partial.** The NICSI issuer snapshot is the only adapter. Direct GeM, official automated pagination, persistent source cursors, and CPPP/IREPS/AAI integration are absent. | `backend/app/integrations/tenders/gem.py`, `backend/app/modules/import_gem.py`, `docs/architecture/tender-sources.md` | High · P1 | Validate an explicitly permitted retrieval method per portal. Add source-specific adapters, durable cursors and backoff, growth metrics, and source-isolated failures. | Source operator policies and sample feeds · XL |
| TP-005 | **Partial.** Useful filters depend on fields the input does not supply. Forwarded missing amounts, region, exemptions, and category reduce discovery results when these filters are used. | `backend/app/services/tender_ingestion.py`, `backend/app/db/models/tender.py`, `frontend/src/features/tenders/filters.tsx` | Medium · P1 | Measure coverage by source, expand provenance-backed normalization, and label filters whose values are sparse. Preserve nulls until supported. | TP-004, official field references · L |
| TP-006 | **Partial.** Both sampled official links returned PDF bytes, including one complete download. The app has no retrieval, checksum, verified current-document designation, or corrigendum synchronization. Prior document URLs can remain attached after a newer import. | `backend/app/services/tender_ingestion.py`, `backend/app/integrations/tenders/gem.py`, `backend/app/db/models/tender.py`, `frontend/src/app/(public)/tenders/[id]/page.tsx` | High · P1 | Add a permitted document fetcher with provenance and checksum, then track versions and amendments with authority, date, and observed state. | TP-004, source access controls · L |
| TP-007 | **Partial, static risks.** Duplicate constraint and revision fingerprints exist. Order is based on file modification time, changes at identical timestamps can be applied, and job rows can stay running if the process dies after creation. | `backend/app/services/tender_ingestion.py`, `backend/app/db/models/tender.py` | Medium · P2 | Capture source-observation identity, make replay ordering deterministic, and add stale-running job reconciliation with retry-safe state transitions. | TP-004, historical and live job samples · M |
| TP-008 | **Partial.** A host worker probe passed and a host Beat run persisted an import against Docker services. Scheduling is disabled in the audited config and has no Compose Beat service. The worker declares Valkey readiness and also needs PostgreSQL for imports. | `backend/app/workers/celery_app.py`, `docker-compose.yml`, `README.md` | High · P1 | Define worker and Beat operational entrypoints, dependency readiness, schedule ownership, and one dedicated queue plus retry and replay checks. | TP-007, TP-011, audited operator snapshot path · M |
| TP-009 | **Partial, static risk.** Per-process pool settings exist, but no application quotas, edge rate limit, or catalog statement budget. Public list requests have bounded input and still execute separate list and count SQL. | `backend/app/main.py`, `backend/app/db/session.py`, `backend/app/repositories/tenders.py` | High · P2 | Set an appropriate edge rate limit and bounded query budget. Observe throttling and p95 latency against production-like test data. | TP-001, deployment ingress, TP-012 · M |
| TP-010 | **Partial, deployment risk.** TLS verification and CORS are configurable. Dev Compose uses loopback and explicit DB TLS disable. Production has no enforced verified DB/broker TLS or app-level secret policy. | `backend/app/core/config.py`, `backend/app/db/session.py`, `docker-compose.yml`, `docs/architecture/deployment.md` | High · P2 | Factor deployment-specific TLS defaults, least-privilege service roles, secret scanning, and documented rotation into production readiness. Verify policy in a staging environment. | Hosted networking, certificate issuance, deployment owner · M |
| TP-011 | **Partial, static risk.** Readiness checks database connectivity and Valkey ping, leaving schema compatibility unchecked. A reachable database without the catalog migration can satisfy that probe. | `backend/app/api/v1/endpoints/health.py`, `backend/app/db/session.py`, `backend/alembic/versions`, `docker-compose.yml` | High · P1 | Add database revision compatibility and deploy migration gates. Exercise pre-migration, current, and unhealthy states in Compose. | TP-001, Alembic policy · M |
| TP-012 | **Partial, static performance risk.** Offset navigation uses two queries and a UUID tie-break. Leading substring and lowercase filters may miss available plain indexes. No representative query plan or load evidence was found. | `backend/app/repositories/tenders.py`, `backend/app/db/models/tender.py`, `backend/alembic/versions/0002_tender_catalog.py` | Medium · P2 | Benchmark seeded catalog scale with EXPLAIN, then target expression/search indexes and a stable cursor where results justify them. Add page-boundary and edit-race tests. | TP-001, TP-004 or representative seed data · M |
| TP-013 | **Partial.** The redesign supplies themes, drawer focus, responsive presentation, and unavailable states. Full WCAG verification, larger accessibility coverage, and keyboard/mobile review on multiple browsers remain pending. | `frontend/src/app/globals.css`, `frontend/src/components/ui/dialog.tsx`, `docs/evidence/redesign` | Medium · P2 | Add semantic and automated accessibility checks plus manual screen-reader, contrast, focus and reflow review. Preserve existing keyboard behavior. | Browser tooling, representative sample states · M |
| TP-014 | **Partial, observed.** Normal requests returned a request ID. The allowed preflight returned HTTP 200 without one. CORS runs outside the request-context middleware. | `backend/app/main.py`, `backend/app/core/middleware.py`, `backend/app/core/errors.py` | Low · P3 | Decide correlation policy for proxy and preflight requests. If required, order or wrap middleware and assert both allowed and denied paths. | Logging and CORS policy · S |
| TP-015 | **Partial.** Both CI workflows exist. No current hosted run evidence, workload benchmarks, or complete container smoke gate was available. | `.github/workflows/backend.yml`, `.github/workflows/frontend.yml`, `docs/architecture/deployment.md` | High · P2 | Add a reproducible container smoke gate and measure API and browser behavior on a fixed fixture, plus a small live-source smoke outside pull-request tests. | TP-001, TP-008, network-neutral fixtures · M |
| TP-016 | **Mocked.** Login, registration, onboarding, profile, dashboard, and settings UI exist as examples. Authentication, resource ownership, logout, and persistence APIs are absent. | `frontend/src/app/preview/[[...screen]]/page.tsx`, `frontend/src/features/preview`, `backend/app/api/v1/router.py` | High · P1 | Implement session/account lifecycle and profile endpoints with ownership checks, then connect live dashboard and forms. Gate all private resources. | Identity strategy, threat model and role decisions · XL |
| TP-017 | **Mocked.** Saved tenders, recommendation rankings, and dashboard activity are illustrative. No persisted saves, ranking or real activity source exists. | `frontend/src/features/preview/preview-content.tsx`, `backend/app/db/models/tender.py` | High · P1 | Add user-scoped saves and auditable recommendation rules, then wire actual metrics, activity, and deadline views. | TP-016, TP-005 · L |
| TP-018 | **Not implemented.** No PDF processing, OCR, document chunks, vector retrieval, structured requirements, temporal analysis, or production AI output. Public detail reports analysis unavailable. | `backend/app/core/config.py`, `backend/pyproject.toml`, `backend/alembic/versions/0001_enable_pgvector.py`, public tender detail route | High · P1 | Build a bounded asynchronous document pipeline with page provenance, then validated requirements and embeddings via a configurable provider. Release a cited summary when evidence meets the quality gate. | TP-006, TP-008, approved AI provider and privacy policy · XL |
| TP-019 | **Mocked.** Assistant and eligibility screens use static examples. No grounding, page references that resolve to source evidence, persisted assessments, or rules exist. | `frontend/src/features/preview/preview-content.tsx`, `backend/app/api/v1/router.py` | High · P1 | Build deterministic requirement evaluation and a retrieval-grounded answer service. Emit page-level citations and report insufficient evidence. Apply authorization before any private retrieval. | TP-016, TP-018 · XL |
| TP-020 | **Backend job state only.** Admin roles, list and retry interfaces, source diagnostics, and comprehensive worker monitoring are absent. | `backend/app/db/models/tender.py`, `backend/app/workers/celery_app.py`, `backend/app/api/v1/router.py` | Medium · P2 | Add restricted operational endpoints and a dashboard for job state, last success, retry, dead-letter indicators, and source health. | TP-007, TP-008, TP-016 · L |
| TP-021 | **Not implemented.** Planned standalone informational and legal routes are absent. Footer has verified links and landing contains guidance. | `frontend/src/app/(public)/`, `frontend/src/components/layout/site-header.tsx` | Medium · P2 | Publish approved beginner material, about/contact content, and reviewed privacy and terms before introducing real account and document data. | Product content and privacy review · M |
| TP-022 | **Reserved dependencies.** AI and pgvector Python packages are installed in runtime without application callers. HTTPX is directly used in tests. | `backend/pyproject.toml`, `backend/uv.lock`, `backend/requirements.txt`, `backend/tests` | Low · P3 | Keep only intentional runtime dependencies or move unused direct dependencies to optional groups. Regenerate locked pip exports after a dependency decision. | TP-018, deployment impact check · S |
| TP-023 | **Mocked.** Vault, bid storage, and checklist actions are local examples. There is no upload security, private retrieval, signed download, expiration handling, account isolation, or durable workspace progress. | `frontend/src/features/preview/preview-interactions.tsx`, `frontend/src/features/preview/preview-content.tsx`, `backend/app/core/config.py` | High · P1 | Build private storage and authorized upload/download/delete, then connect durable workspaces and checklists. Apply observed type, size, and content checks and scoped URLs before exposure. | TP-016, storage and retention policy · XL |
| TP-024 | **Mocked.** Bid risk findings and mitigation are example text without live checks, account documents, or traceable source evidence. | `frontend/src/features/preview/preview-content.tsx`, `backend/app/db/models/tender.py` | High · P1 | Implement an evidence-backed audit of document completeness and tender requirements with critical, warning, verify, and passed findings. | TP-018, TP-019, TP-023 · L |
| TP-025 | **Mocked.** Sample notices and deadlines are displayed. No real delivery schedule, recipient preferences, or notification state is present. | `frontend/src/features/preview/preview-content.tsx`, `backend/app/workers/celery_app.py` | Medium · P2 | Add deduplicated in-app notifications, preferences, and reconciliation jobs with optional external delivery. | TP-008, TP-016, TP-017, TP-023 · L |
| TP-026 | **Implemented gate with review risk.** A server flag enables isolated read-only prototype routes. Noindex is a discoverability instruction. Enabled preview routes are publicly reachable on any deployed host. | `frontend/src/app/preview/[[...screen]]/page.tsx`, `frontend/.env.example`, `docs/architecture/frontend-design.md` | Medium · P2 | Keep the flag off on production. Use protected staging for demo access if audience matters. Retain 404 and noindex regression checks. | Deployment owner and preview configuration · S |
| TP-027 | **Partial.** The app uses query parameters and HTML/text rendering defensively. Links cross source boundaries and lack a unified authority policy for future providers. No backend fetcher or upload boundary exists yet. | `backend/app/integrations/tenders/gem.py`, `backend/app/schemas/tenders.py`, `frontend/src/features/tenders/catalog.ts` | High · P2 | Define a publisher-specific URL policy before adding downloads. Enforce allowed origins and redirect destinations, validate bytes and sizes, keep documents untrusted, and cover isolation in tests. | TP-004, TP-006, TP-018 · M |
| TP-028 | **Partial.** The evidence pack includes earlier checks and the redesign fixture. The organizer's eight-stage rubric and deployment evidence are unresolved. | `docs/evidence/build-with-codex.md`, `docs/evidence/redesign/README.md`, `docs/IMPLEMENTATION_PLAN.md` | Low · P3 | Obtain the submission rubric and attach traceable current artifacts for each required stage, including explicit verification boundaries. | Organizer rubric and runtime evidence · S |
| TP-029 | **Broken, observed.** The public tender detail route renders a not-found page but sends HTTP 200 for a missing valid UUID. The upstream API returned HTTP 404 with both the fixture and the live catalog. The shared loading boundary can start streaming before lookup completes. | `frontend/src/app/(public)/tenders/[id]/page.tsx`, `frontend/src/app/(public)/tenders/loading.tsx` | Medium · P2 | Resolve existence before the response starts streaming and add an HTTP regression check for both real and missing details. | Next.js App Router streaming behavior · M |

[Next.js loading and streaming status behavior](https://nextjs.org/docs/app/api-reference/file-conventions/loading)

## Security conclusions

- **Current exposure.** The public API is read-only and exposes public tender
  metadata. No private business records, upload handlers, login/session
  middleware, or administrative endpoint exists in this checkout. These are
  delivery and future security gates requiring owner-level authorization when
  private production data is introduced.
- **Controls observed.** Pydantic bounds input, SQLAlchemy parameterizes
  search, documented origins are narrowly scoped, request errors are sanitized,
  Compose publishes services on loopback, and runtime image definitions
  declare non-root users. Local real env files and captures are excluded by
  Git rules. Browser-visible API configuration contains an endpoint variable.
- **Defensive checks needed.** Add release-specific TLS and privilege checks,
  dependency and secret checks, safe file and document boundaries, cross-user
  denial tests, edge request budgets, and monitored recovery. Security findings
  used source inspection, configuration review, dependency advisories, and
  ordinary request checks. Full accessibility conformance remains unverified.

## Database integrity and performance

| Table | Relationships, constraints, and indexes inspected |
| --- | --- |
| `tender_sources` | String key is the source identity. Tenders and ingestion jobs reference it with foreign keys. |
| `tender_categories` | UUID primary key and unique name. The tender foreign key is nullable and indexed. |
| `tenders` | UUID primary key, unique source/external ID, source and category foreign keys, nonnegative numeric amount checks, allowed source-status constraint. Materialized tsvector with GIN, reference and state indexes, and composite deadline/ID and publication/ID indexes. |
| `tender_documents` | Cascading tender foreign key and unique tender/URL. The composite unique index covers lookups by the leading tender ID. |
| `tender_corrigenda` | Cascading tender foreign key and unique tender/external ID. Published date is optional. |
| `tender_revisions` | Cascading tender foreign key with a dedicated index. Stores old and new fingerprints and observation creation time, rather than complete prior tender content. |
| `ingestion_jobs` | Source foreign key and source/creation index. Job states constrained to running, succeeded, or failed. Job rows provide persistence for reporting, with no enforced transition or recovery policy. |

Revision `0001_enable_pgvector` enables `vector`. The single head,
`0002_tender_catalog`, defines all seven domain tables. The generated offline
SQL contained the extension, named catalog tables, and expected index
declarations. A fresh PostgreSQL 17 instance supported the vector operator.
Alembic reported no new upgrade operations after both revisions were applied.
The synthetic test database was downgraded to revision 0001 and upgraded to head
again. No auth, workspace, embeddings, or AI tables are present.

The per-source database lock serializes writes within this adapter. Exact
source/reference identity prevents physical duplicates in a migrated schema.
Cross-portal duplicate matching will require explicit source lineage once
additional adapters exist. Missing amounts, exemptions, and dates preserve
the distinction between unknown and false or zero.

## Verification log

| Command or check executed | Current outcome |
| --- | --- |
| `git status --short`, `git rev-parse --short HEAD`, route/import/source inventory and local configuration classification | Audited revision `a73a380`. Only presence and recognized configuration categories were reported. AI provider, model names, and AI key were unset. Snapshot path and periodic schedule were disabled. |
| `backend/.venv/bin/ruff check .`, `ruff format --check .`, `mypy app` | Passed. 36 Python files already formatted, with 27 application files checked by mypy. Commands ran from `backend/`. |
| `backend/.venv/bin/pytest -q` with disposable basetemp and test service URLs unset | **13 passed, four skipped.** Database/Valkey integration tests intentionally skipped without dedicated service URLs. |
| `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test` from `frontend/` | Passed. **21 tests across seven files**. |
| `npm run build` and `npm run build -- --webpack` in the existing frontend directory | Both failed at the initial local SWC load. The optional macOS binary was unavailable at that point and Next's fallback cache write returned EPERM. |
| `npm ci --no-fund --no-audit` and `npm run build` in an audit-only copy | Default Turbopack production build passed after a clean locked install. 472 packages installed on this platform and package-lock checksum stayed identical. npm warned that the locked ESLint 9 release is deprecated. The audit left project manifests and product source unchanged. |
| `docker compose config --quiet`, `docker info`, disposable `docker compose up -d --wait postgres valkey`, and backend/worker `build` | Initial Docker calls failed with EOF or incomplete image metadata. Retry reached Docker 29.5.3, started healthy PostgreSQL and Valkey containers, and built both images. |
| `alembic heads`, `history`, `upgrade head --sql`, online `upgrade head`, `current`, `check`, and `downgrade 0001_enable_pgvector` | Offline and online passed. There is one head, two revisions, and no detected model drift. Re-upgrade after downgrade passed in the disposable test DB. |
| `read_snapshot`, two runs of `python -m app.modules.import_gem`, and a read-only SQL aggregate | The seven official notices were parsed and stored in the isolated database with zero changes on replay. Read-only inspection of the configured local database found the catalog table absent. |
| Bounded HTTP GETs to original NICSI document links | Two 206 responses with PDF headers and signatures and one complete 198,049-byte HTTP 200 download. Used known publisher origins, TLS, no redirects, and no authentication. |
| `pytest -q` with PostgreSQL and Valkey test URLs | **17 passed**. Includes pgvector, Valkey TTL, healthy readiness, real SQL, synthetic import replay and changes, and API validation. |
| FastAPI and production Next.js over real HTTP | Health and healthy/degraded readiness, OpenAPI, CORS, normal request IDs, query/UUID validation, and sanitized database errors passed. Live SQL returned seven records across three pages. Search, filters, document links, and real frontend catalog/detail passed. Missing UUID returned 404 at FastAPI and 200 with not-found content at Next.js. |
| Production Next.js with the catalog fixture and agent-browser | Exercised 1440 px and 390 px layouts, accessible drawer focus restoration, theme persistence, filters and card view, empty/error states, pagination controls, gallery palette, all 15 opt-in scenes, and preview 404 gates. The fixture does not implement real pagination slices. |
| Celery worker probe and Beat with a test queue and temporary schedule file | Received the probe result through Valkey. Beat dispatched a scheduled NICSI import and the worker persisted a third ingestion job in disposable PostgreSQL. Scheduling remains disabled in normal local config. |
| Full `docker compose --profile api --profile worker --profile web up -d --build --wait` and container HTTP/worker smoke | All five services started. PostgreSQL, Valkey, and API health checks passed. The frontend served all seven real notices through the API over the Compose network, the disabled preview returned 404, and the worker probe passed. The audit used ephemeral host ports and an override to exclude the local backend env file. |
| `npm audit --omit=dev --json`, `npm audit --json`, and PyPI version advisory lookups | Both npm scopes returned zero advisories. PyPI returned no active advisories for the 69 locked Python versions checked. This is a point-in-time known-advisory check. |
| Requirements export comparison and focused tracked-secret pattern check | All 69 registry versions are covered by the two exports, with matching pins. Local environment files and the captured snapshot are Git-ignored. No private-key or common long-token pattern was identified by the focused tracked-file check. |

The clean npm install, cache, and production build resided in a disposable
workspace subdirectory. No lockfile or application code was changed. The
audit containers, volumes, network, and image tags were removed. Existing
project data and unrelated Docker resources were preserved.
