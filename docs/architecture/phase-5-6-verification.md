# Phase 5 and Phase 6 verification

## Phase 5 actual GeM data

The existing Compose PostgreSQL instance publishes port `15432`. Alembic
upgraded it from `0004_connector_checkpoint` to `0006_document_processing`.
The local backfill populated the new fields in all 100 existing private
records. A repeat dry-run reported zero pending changes. It made no external
requests.

| Measurement | Actual development data |
| --- | ---: |
| GeM records | 100 |
| Regular bids / reverse auctions | 0 / 100 |
| Public / private | 0 / 100 |
| BOQ indicated / BOQ unknown | 11 / 89 |
| Custom indicated / explicitly false | 32 / 68 |
| Global indicated / explicitly false | 0 / 100 |
| High value indicated / explicitly false | 7 / 93 |
| Ministry / department populated | 70 / 97 |
| Category / quantity populated | 100 / 100 |
| Normalized start / close populated | 100 / 100 |
| Confirmed publication date | 0 |
| Parent identifier and reference present | 100 |
| Resolved / unresolved local parent relationships | 0 / 100 |
| Duplicate provider IDs / duplicate references | 0 / 0 |

The mixed fixture covers a goods reverse auction with BOQ and a regular
services bid with a custom flag. The auction’s parent was unresolved
before the bid arrived, then resolved in both directions. Identical replay
inserted and updated zero records. An amended fixture updated one record
without introducing a duplicate. This establishes offline handling of
regular bids. It does not establish live coverage of those bids.

Only the captured ongoing, all-types listing query is verified remotely.
Alternate GeM filter values, written access approval, and an independently
authorized PDF are outstanding. No live GeM calls, large ingestion runs or
new regular-bid imports were performed. The 100 original discovered GeM PDF
references still need verification before remote acquisition can use them.

## Phase 6 actual processing

No authorized GeM PDF was available inside the repository. Verification
used generated local PDFs associated with a single existing private GeM
tender. PostgreSQL document state and stored files were exercised through the
normal CLI, extractor and API. The valid PDF produced two native-text pages
and a ruled table. The second generated PDF, a blank page, recorded a
permanent failure. Its original cannot be served by the preview content route.
The valid fixture was 1,151 bytes and took 0.526 seconds on the measured
standalone-worker reprocessing run. The blank fixture was 584 bytes and
failed in 0.361 seconds. A repeat import returned both existing versions and
queued no work. The standalone worker finished one reprocessing attempt and
shut down cleanly. These
documents remain in the ignored local storage and associated with their
private development record.

| Implementation | API | Frontend | Verification |
| --- | --- | --- | --- |
| Tender normalization, flags and source-scoped relations | Public and development catalog and detail | Filters, badges, references and related auctions | Live private filters and details. Mixed types and relationship ordering in disposable PostgreSQL. |
| Catalog aggregate | Public and development overview | Existing glass overview | Public total zero; development 100 reverse auctions, 11 BOQ and 32 custom. |
| Local import, checksum and versions | Development document list and versions | Local documents and version history | Real worker output, successful and failed states; deduplication and changed bytes tested. |
| Durable processing | Development document metrics | Ingestion history | Queued, processing, failure and retry behavior exercised; lease recovery and stale claim rejection tested in disposable PostgreSQL. |
| Document pages and tables | Development version pages with pagination and search | Extracted document viewer | Native PDF extraction, Hindi glyph mapping, table cell preservation, OCR detection, and authorized results. |
| Original PDF delivery | Development version content and same-origin Next.js route | View and download links | Private request byte range returned the PDF header; attachment response and cross-tender and public denial checked. |
| Remote acquisition | Operator CLI only | None | Mock redirect and MIME checks. Live access remains blocked by authorization and reference availability. |

## Validation commands

- Backend pytest with disposable Docker PostgreSQL and Valkey: **100 passed**.
- Backend `ruff check .`, `ruff format --check .`, and `mypy app` from the
  existing virtual environment.
- Frontend `npm test`: **29 passed**. ESLint, TypeScript and Prettier passed.
- Alembic upgrade, downgrade to the previous head, re-upgrade, and schema
  comparison on disposable PostgreSQL. The existing development database
  was upgraded and checked without a downgrade.
- Both production Docker images built during the implementation, and the
  final backend image rebuilt successfully. A later final frontend image
  rebuild failed at Docker BuildKit metadata commit with an I/O error. The
  retry and the later Compose restart attempt reported that Docker Desktop
  could not start. Loopback development API and browser tests used the
  actual existing database before this infrastructure error. The independent
  production build using Webpack in the normal frontend directory passed.
- Chromium exercised desktop filters, version links, failed state and the
  extracted table, mobile page navigation and search, and tablet processing
  metrics. The checked sequence reported no browser exceptions or hydration
  errors. Authorized HTTP checks confirmed PDF byte ranges and download.
- Private screenshots are stored only in ignored
  `local-data/phase56-verification/screenshots/`.

## Changed code and configuration

- Backend tender coverage is in `integrations/tenders/`, the existing
  ingestion and backfill services, and the tender model, schemas and
  repositories. Migration `0005_tender_coverage` adds flags and parent identity.
- Migration `0006_document_processing` adds document versions and pages.
  The backend document model, repository, acquisition, storage, extraction
  and worker modules provide the document pipeline. The authenticated
  development router includes the document API.
- The frontend adds local document listing, version, extraction and content
  routes, and integrates statistics and coverage fields into the existing
  catalog, tender detail, overview and ingestion history.
- The backend environment example, project lock and runtime requirements
  reflect the storage/extractor settings and dependency. The README and this
  architecture series document deployment and operator workflows.

## Remaining work

Verified regular-bid source filters and appropriate access approval are
needed before attempting a representative live sample. Production user
identity and role-based access are outside this phase. OCR-required pages
are identified, but need a future OCR implementation. Complex or unruled
tables can require reading the original PDF. The data does not establish
independent publication timestamps or a listing-versus-PDF date discrepancy.

[Startup and developer commands](../development.md#tender-coverage-and-local-documents)
