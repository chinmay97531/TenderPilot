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

The connector retains inferred links as unverified. Automation uses an existing
verified reference or an exact link supplied in the same listing record. An
observed corrigendum flag or another changed listing can schedule a recheck of
that PDF. Distinct technical, eligibility, attachment, and corrigendum downloads
remain unavailable until an authorized source supplies a verified URL contract.
Local imports remain available for those file types. The existing catalog and
assistant publication decisions govern user visibility, including indexed data.

## Enable after confirming source authorization

1. After migration approval, upgrade the intended database through `0020_gem_coordination`.
2. Confirm permission for automated listing and PDF access, applicable limits,
   and any permissions needed to publish content or send it to an AI provider.
3. Set `FETCH_DATA=true` and `GEM_LIVE_AUTHORIZED=true`, with
   `STORAGE_BACKEND=s3`, the existing `AWS_REGION` and document bucket. Set
   `GEM_SYNC_INTERVAL_SECONDS` to the approved interval and set all three
   source limits documented below. Zero leaves
   listing scheduling off. Automatic acquisition also requires a verified link.
4. Start `make worker` and `make scheduler` in separate terminals. Restart those
   processes after changing flags. For embeddings, use the existing authorized
   Gemini free-tier project and the existing RAG and external-sharing controls.
   The shared Valkey quota pause defers embedding retries without another PDF
   download. Leave those controls off when provider or sharing approval is absent.

| Setting | Default | Effect |
| --- | --- | --- |
| `GEM_SYNC_INTERVAL_SECONDS` | 0 | Positive values enable listing runs, at a minimum of 60 seconds |
| `GEM_DOCUMENT_INTERVAL_SECONDS` | 60 | Beat interval for acquisition and eligible retries |
| `GEM_DOCUMENT_BATCH_SIZE` | 2 | Maximum acquisitions per execution |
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
listings, an inferred GeM document URL remains unverified. The backfill
accepts an existing linked reference or an exact URL actually observed in the
source record. Acquisition never publishes a tender or document. Gemini quota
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
