# GeM document acquisition and indexing

An authorized listing update and a verified snapshot can enqueue the main GeM
bid PDF when the source supplies a matching official link. The acquisition queue
uses PostgreSQL rows keyed by document ID. Each acquisition claims a leased job,
validates the PDF and stores it under `pdf/v1/<sha256>.pdf`, then persists the
version and queues extraction. Extraction records pages, text, and tables. The
existing index worker builds cited chunks and saves embeddings in pgvector when
RAG is configured and source sharing is explicitly permitted. A download,
extraction or embedding failure retries only its own stage. Duplicate content
reuses the immutable S3 object and the existing document version.

A listing ID alone produces an unverified URL. The connector accepts existing
linked references and complete source values in top-level strings and arrays.
It resolves root-relative and bare paths against the fixed HTTPS BidPlus origin.
Only the two existing numeric bid and reverse-auction PDF routes qualify.
Distinct qualifying links become separate documents. No free-text scraping,
redirect following, URL parameters or cross-origin downloads. A corrigendum
flag can schedule a recheck, but proves nothing about amendment text. New body
hashes create versions. Publication and assistant access remain separate,
explicit decisions.

## Recovering a paused GeM session

A listing session needs a CSRF token from the cookie scoped to the listing
POST or a recognized field in the session page. A missing or conflicting
token stops the request before the POST and persists a source pause.
The admin dashboard calls this state `session_paused`. The failure alone
does not establish why the upstream page lacked a usable token.

After confirming permitted access, choose **Resume GeM fetching** on
`/admin/ingestion`. The admin-only `POST /api/v1/admin/ingestion/resume-gem`
checks a fresh session under the shared lease, cooldown and request budget.
Only `missing_csrf` and `ambiguous_csrf` qualify. A failed session request
keeps the pause and imposes at least 60 seconds of cooldown for transient
failures, respecting longer Retry-After limits. A challenge or explicit denial
requires access review. Do not repeatedly probe or clear the pause with SQL.

Success clears the matching pause without changing previous run results,
sync timestamps or queues. Choose **Backfill missing documents** for eligible
stored listings or **Fetch GeM documents only** to refresh discovery. Check
the new batch for actual downloads. A session check alone cannot verify
listing POSTs or PDF delivery.

Codex local verification on 2026-12-24 UTC, working tree based on `b8f5cbe`:
317 backend tests passed with three opt-in skips and 148 frontend tests
passed. Disposable PostgreSQL and Valkey tests used simulated GeM responses.
Chromium, Firefox and WebKit checked cancellation, failure, cooldown expiry,
successful recovery and blocked access against mocked admin responses.
Live GeM and the deployed environment were not tested.

## Automatic reverse-auction verification

Keep `GEM_VERIFY_AUCTION_PDFS=false` unless the source permission covers
fetching listing-derived reverse-auction PDFs to verify their contents.
With permission, enable it on the backend and any acquisition worker.
The usual live gates, S3 settings, source pauses, pacing, byte, document
and daily request budgets still apply. No migration is needed.

For an active connector listing, the backend matches the retained GeM data,
provider ID, auction number and exact BidPlus `/showradocumentPdf/{provider_id}`
route. The public reference suffix can differ from the provider ID.
The isolated parser validates the PDF and reads page one before storage.
The sole distinct reverse-auction number on that page must match the listing.
A parent bid number is allowed. A scan without readable text, an ambiguous
number or a mismatch leaves the inferred link unverified and creates no
version or embedding job. Review `auction_reference_missing`,
`auction_reference_mismatch` or `auction_listing_changed` in download failures.
Never turn on visibility or mark an inferred URL linked to force processing.

New listings queue automatically. For existing rows select **Backfill missing
documents** once to start a bounded batch, or let the normal scheduler run.
The coordinator can queue more work within the same four-hour window without
repeating listing requests. Successful matches become linked, so their
official URLs can appear on already-public tenders. Catalog and assistant
permissions stay unchanged. A full batch runs extraction and queues indexing
for completed or partially extracted text when RAG and sharing are enabled.
It may call the configured embedding provider. A quota pause leaves that
work queued. The fetch-only action stops after storage and queues extraction.

Each invocation respects its own cap. The default daily cron cannot clear
a large queue before short deadlines. Plan approved bounded runs within the
source limits, check remaining work after each run and avoid overlapping leases.

**Codex verification · 24 December 2026 UTC · working tree based on e68b371.**
Disposable PostgreSQL and Valkey tests used synthetic auction PDFs, mocked
HTTP and storage, and a mock embedding provider. One matching cover reached
the queue during a simulated quota pause and then indexed without another
download. A conflicting auction, a number only on page two and an HTTP 403
produced no stored PDF. A same-window cron replay picked up a retained
listing once. Live auction formats and hosted throughput remain unverified.

## Serverless recovery

The administrator page at `/admin/ingestion` calls the same-origin Next.js
bridge. POST `/api/admin/ingestion/run` forwards to
`/api/v1/admin/ingestion/run`. The API runs the coordinator, due downloads,
extraction and configured indexing inline under a durable lease. The normal
cycle can also run enabled analysis, alerts and housekeeping. Cron uses the
same service. A completed four-hour listing window skips another listing
request. A pending cycle has no live percentage.

1. Confirm authorization and the settings below. For a pilot, set
   `SERVERLESS_INGESTION_DOCUMENT_LIMIT=3` and leave
   `SERVERLESS_INGESTION_TIME_BUDGET_SECONDS=240`. The document limit caps
   work per stage, independently of listing pagination (up to four pages of
   ten). The source window, byte reservations, daily allowance and pacing
   can reduce actual work. Never exceed the approved limits. Use
   `SERVERLESS_INGESTION_TEMP_DIR=/tmp/tenderpilot` on Vercel or leave it
   unset when `VERCEL=1`. Both download and private S3 staging use this root.
   The application bundle may be read-only. Keep generation and external
   embeddings disabled unless data sharing and costs are authorized.
2. For discovery and storage alone, select **Fetch GeM documents only**.
   This calls the admin-only `POST /api/v1/admin/ingestion/documents/fetch`
   through the same-origin bridge. It uses the same lease, four-hour window,
   request reservations and storage checks as cron. A successful new PDF queues
   extraction. No downstream processing runs in this request. For the full
   pipeline use **Run bounded ingestion batch**. Check metadata counts, verified
   references, newly persisted versions, extracted versions and ready indexes
   separately. Claims can include failures or a refused budget reservation.
   Already-stored counts refer to listing observations. A changed listing can
   trigger a delayed checksum recheck. Extraction and indexing can drain older
   queued work, so their counts need not match downloads in one cycle.
3. **Backfill missing documents** forwards to
   `POST /api/v1/admin/ingestion/documents/backfill`. It finds missing rows
   from retained source links, queues eligible active references without versions,
   processes due GeM work and restores missing index jobs when configured.
   **Retry transient failures** uses `/api/v1/admin/ingestion/documents/retry`
   for exhausted transport, storage, extraction and index failures. Automatic
   download retries use exponential backoff with jitter and honor Retry-After.
   Neither operation fetches listings, lifts a source pause or runs generation
   or alerts. Both can invoke an enabled embedding provider.
4. For HTML challenges, redirects, 401 or 403, review access before resuming.
   A 404 or 410 is unavailable. If no approved verification path applies,
   obtain an authorized copy. From `backend` use
   `.venv/bin/python -m app.modules.tender_documents import --tender UUID --path ../local-data/approved.pdf --kind bid`.
   A private import preserves separate provenance and does not verify a remote URL.
5. Run `.venv/bin/python -m app.modules.gem_documents status` and
   `.venv/bin/python -m app.modules.tender_documents show --version UUID`.
   Verify the private bucket object against the stored size and SHA-256,
   page numbers and text in `document_pages`, and a ready `document_index_jobs`
   row with matching chunk and embedding counts. Reopen status in a new session.
   An OCR-required scan needs review. The private scan-review utility does not
   automatically promote OCR text. Increase the per-stage cap gradually to at
   most ten only after checking duration, capacity and authorized quotas.

The admin health view separates the latest metadata attempt and clean success,
download attempt and successful storage, extraction and indexing. A missing
historical indexing timestamp stays unknown. Source pauses, failed jobs,
36-hour metadata delay, incomplete coverage and disabled acquisition can prevent
healthy status. No schema migration is required for the new coordination fields.

### Isolate a GeM listing failure

When listing jobs see zero rows and no downloads are queued, resolve discovery
first. Backfill uses existing references and cannot discover new tenders.
`retry_not_before` means a prior cooldown is in force. Check the previous
listing job for the cause. The UI refreshes status at expiry without starting
a fetch. A local cooldown alone does not establish a provider restriction.

Budgeted sessions allow one extra initial GET on a connection error before
a response. The second attempt reserves a request and observes normal pacing.
This retry excludes recognized DNS, TLS, timeout and HTTP errors and never
replays the listing POST. Persistent failures retain the existing cooldown.
New jobs report the failing operation and a sanitized category where available.
Historical `network` failures cannot identify a specific socket cause.

On an approved runner with isolated staging settings, an authorized budget
and private S3, the equivalent command from `backend` is
`uv run --locked python -m app.modules.gem_documents fetch --live-approved --limit 3`.
This **writes** to the configured database and bucket. The limit caps PDF
claims, not listing pages or total HTTP requests. Do not run a competing
scheduler, bypass a pause or reuse production credentials for diagnosis.
Verify records seen, verified references, PDFs stored and last successful
download separately. See [connectivity checks](production-deployment.md#diagnosing-gem-connectivity).

**Codex verification, 23 December 2026 UTC, working tree based on a8861a6.**
A disposable PostgreSQL replay with simulated HTTP and storage recovered from
a dropped connection. Two session attempts, one listing POST and one PDF GET
consumed four reservations. A second fetch stored no duplicate. An active
cooldown made zero attempts. Mobile Chromium, Firefox and WebKit exercised
the admin control with mocked responses. Live GeM and Vercel connectivity
remain unverified.

### Controlled replay

Codex verification on 23 December 2026 UTC at `6ec0791` plus local changes.
Run `sh scripts/test-integration.sh -q -s tests/test_bounded_recovery.py` from
the repository root with Docker, or run pytest against disposable migrated
PostgreSQL with pgvector and Valkey. The recorded run used local PostgreSQL
16.2 and Valkey 8.1.3, mock listing and PDF HTTP, an in-memory S3 client,
the actual bounded parser and mock 768-dimensional embeddings. All identifiers
are synthetic. No live source access, AWS durability or paid provider result
is implied.

The four-record read-only-bundle replay had five distinct references. The old
cycle took 0.153 s and reported one acquisition despite zero document GETs.
The database held a prior ready version, a missing row, a queued
`document_io_failure` and an unqueued inferred link. The second link on the
new notice was absent. With the fix, four GETs returned HTTP 200,
`application/pdf`, 688 bytes each. All four new versions reached stored,
completed and ready in 2.330 s including listing work. The replay after
reopening the engine issued no further GETs. These are single functional
runs with different amounts of completed work, not latency benchmarks.

| Synthetic GeM bid suffix | PDF route suffix | Outcome | Fetch through storage |
| --- | --- | --- | --- |
| 791101 | 791101 | Already ready before timing | No request |
| 791102 | 791102 | Missing row restored | 0.242 s |
| 791103 | 791103 | Due timeout retry | 0.251 s |
| 791104 | 791104 | Root-relative link | 0.255 s |
| 791104 | 791105 | Additional bare path | 0.245 s |

Identifiers use `GEM/2099/B/{suffix}`, source IDs equal the bid suffix, and
fixture URLs use `https://bidplus.gem.gov.in/showbidDocument/{PDF suffix}`.

## Enable after confirming source authorization

1. After migration approval, upgrade the intended database through `0020_gem_coordination`.
2. Confirm permission for automated listing and PDF access, applicable limits,
   and any permissions needed to publish content or send it to an AI provider.
3. Set `FETCH_DATA=true` and `GEM_LIVE_AUTHORIZED=true`, with
   `STORAGE_BACKEND=s3`, the existing `AWS_REGION` and document bucket. Set
   `GEM_SYNC_INTERVAL_SECONDS` to the approved interval and set all three
   source limits documented below. Zero leaves
   listing scheduling off. Use verified links or the optional reverse-auction check above.
4. Start `make worker` and `make scheduler` in separate terminals. Restart those
   processes after changing flags. For embeddings, use the existing authorized
   Gemini free-tier project and the existing RAG and external-sharing controls.
   The shared Valkey quota pause defers embedding retries without another PDF
   download. Leave those controls off when provider or sharing approval is absent.

| Setting | Default | Effect |
| --- | --- | --- |
| `GEM_SYNC_INTERVAL_SECONDS` | 0 | Positive values enable listing runs, at a minimum of 60 seconds |
| `GEM_DOCUMENT_INTERVAL_SECONDS` | 60 | Beat interval for acquisition and eligible retries |
| `GEM_DOCUMENT_BATCH_SIZE` | 2 | Maximum claims per worker chunk |
| `GEM_DOCUMENT_REQUEST_DELAY_SECONDS` | 5 | Minimum interval between document requests |
| `GEM_DOCUMENT_RECHECK_SECONDS` | 3600 | Delay a recheck of the same URL after a changed listing |
| `DOCUMENT_MAX_ATTEMPTS` | 3 | Maximum retry attempts for a document |
| `DOCUMENT_EXTRACTION_INTERVAL_SECONDS` | 15 | Beat interval for extracting stored PDFs |
| `DOCUMENT_INDEX_INTERVAL_SECONDS` | 20 | Beat interval for indexing extracted versions when enabled |

Listing and document jobs share a transaction advisory lock. Acquisition also
persists the source cooldown, honors `Retry-After`, and stops on access
challenges. If either authorization flag is disabled, the app can still serve and
process previously stored PDFs. Restart worker and Beat after configuration
changes so already queued jobs use the new process settings.

## Bounded backfill and monitoring

From `backend`, use the read-only dry run first. Remove `--dry-run` to persist the
same bounded selection after authorization. Running the command again selects
other eligible rows. It skips expired and already stored documents by default.
The worker resumes queued jobs from PostgreSQL after a restart.

```sh
.venv/bin/python -m app.modules.gem_documents backfill --max-tenders 10 --max-documents 10 --dry-run
.venv/bin/python -m app.modules.gem_documents backfill --max-tenders 10 --max-documents 10
.venv/bin/python -m app.modules.gem_documents status
.venv/bin/python -m app.modules.gem_documents retry --limit 10
```

Use `retry --resume-source` only after reviewing a source access pause and
confirming permitted access. The protected `/development/ingestion` page also
shows live database counts, recent failure codes, observed worker and scheduler
activity, quota pause status, and a bounded failed-download retry control.

A ten-document dry run at the default 20 MiB per-PDF limit estimates a maximum
of 200 MiB of downloaded PDF data. The first attempt uses at most ten GeM PDF
requests and ten S3 PUT attempts. Retries add requests, checksum replays can
require an S3 metadata read, and extraction reads stored PDFs from S3. Embedding
calls depend on real chunk counts and the configured batch size, with unchanged
chunks reusing embeddings. The monitor reports queue attempts, successful
storage operations and the bytes of referenced S3 objects. Use AWS usage data for
billing and full bucket inventory.

## Phase 16A scheduled synchronization

The scheduled coordinator refreshes the first two listing pages, then resumes
the durable active-catalog checkpoint for up to two additional pages. A
completed backfill cursor stays complete while later coordinator runs still
refresh the head. Offset pagination can shift while the upstream catalog
changes. Stable source identity and the repeated head scan handle replays,
while complete historical coverage requires a supported stable cursor or
export.

The coordinator holds a PostgreSQL advisory lock and records a successful
execution per four-hour UTC window. Existing short document worker ticks
drain the durable queue independently. The listing reader and document
downloader serialize source access through the existing shared lock.
They reserve each HTTP attempt before sending it, which includes session
initialization, refreshes and retries. A two-page head scan plus a two-page
backfill scan normally uses six HTTP attempts before session refreshes or
retries. A live listing dry run charges the same request budget while leaving
tender records untouched. A restart retains spent reservations,
pending work and page checkpoints. Abandoned reservations remain spent. A
conservative full-PDF allowance is reserved for each PDF attempt, including a
retry. Daily requests reset at UTC midnight. Pause controls stop new
reservations after any in-flight request and retain existing queue state.
Source restrictions require operator review before the explicit CLI resume.

```dotenv
FETCH_DATA=false
GEM_LIVE_AUTHORIZED=false
GEM_SYNC_INTERVAL_SECONDS=14400
GEM_MAX_DOCUMENTS_PER_BATCH=1000
GEM_MAX_BATCH_BYTES=209715200
# The following three stay zero until the source owner confirms the limits.
GEM_APPROVED_DOCUMENTS_PER_BATCH=0
GEM_APPROVED_REQUESTS_PER_DAY=0
GEM_APPROVED_REQUEST_DELAY_SECONDS=0
```

The effective document count is the lower of the application and approved
caps. The byte budget and remaining daily request budget can reduce it
further. With a 20 MiB per-document limit, a 200 MiB batch allowance can
reserve ten initial PDF attempts. A thousand attempts at that per-PDF limit
would require 20,971,520,000 bytes (about 19.53 GiB) of reservation. That
requires separate source and cost authorization. Each successful new PDF can
perform a conditional S3 PUT and later an extraction GET. Checksum replays
can require an additional S3 metadata read. Request reservations, referenced
S3 bytes and provider billing measure different things.

Deploy the worker together with `0020_gem_coordination` after approval.
The previously deployed `0019_document_acquisition` provides the queue.
Leave live flags off until GeM has authorized the relevant access, approved
limits are configured, and the initial pilot is approved. For that pilot
keep the effective document cap at ten or fewer, then run the coordinator
once from the backend directory:

```sh
.venv/bin/python -m app.modules.gem_documents coordinate --live-approved
```

Keep one Beat process per queue. From the repository root:

```sh
make backend
make frontend
make worker
make scheduler
```

The protected monitor reports configured limits, current and previous
reservations, observed worker and scheduler activity, indexing progress and
Gemini quota state. The next coordinator time derives from the last
successful run and the configured interval. Browser resume restores an
operator pause. An issuer restriction requires explicit review before using
`retry --resume-source`. The [loopback API collection](../../postman/gem-acquisition.postman_collection.json)
checks the disabled and authenticated cases on a disposable instance.

The previously checked Neon target contained zero tenders and zero ingestion
runs. An empty catalog provides no PDF references. Even after ingesting
listings, an inferred GeM document URL remains unverified. By default, backfill accepts an existing linked reference or an exact URL
observed in the source record. The opt-in reverse-auction check requires a
matching cover before a derived reference is linked. Acquisition never publishes a tender or document. Gemini quota
pauses leave stored PDFs, extracts and previously indexed embeddings intact.

Verification used disposable PostgreSQL and Valkey. The coordinator tests
exercise the 1,000-document boundary under concurrent reservations, daily and
byte budgets, Retry-After across listing and PDF requests, checkpoint
resumption, backfill completion, and the protected pause and resume controls.
Run the regression suite with `make test-integration`. The new migration
passed a fresh upgrade, a populated upgrade, a downgrade and re-upgrade, and
`alembic check`. The hosted check remained read-only.

## Source health and scan review · 22 December 2026

Codex on `9494fd0` plus local changes. The overview reports the last completed clean job separately from source observation and public row sync. GeM observations expire after 36 hours, other feeds after 24 hours. More than five minutes in the future also counts as stale. Three consecutive failed or rejected-row terminal jobs set a public warning and emit `ingestion.repeated_failures`. A log alert destination is an operator choice. Counts cover visible notices with completed linked versions. The public catalog survives a failed fetch, with no freshness reset.

The coordinator returns partial when rows were rejected. Repeated transient listing failures set a shared cooldown starting at 30 seconds, doubling up to 15 minutes. A longer provider pause wins. Never force a retry through restrictions. Check the last successful checkpoint and request budget before resuming the existing scheduler. Confirm a new clean job and a recent public observation separately. [Recovery runbook](production-deployment.md#diagnosing-gem-connectivity) · [Private scan review](../competition/evaluation/README.md#scan-review).
