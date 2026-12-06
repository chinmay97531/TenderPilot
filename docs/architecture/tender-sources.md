# Tender source access and provenance

The key `(source_key, external_id)` identifies a tender independently of its
URL. A changed notice records a fingerprint revision. Published corrigenda
have their own records and links. A tender missing from a later snapshot stays
discoverable.

| Source | Verified public material | Phase 1 decision |
| --- | --- | --- |
| GeM | The official All Bids page is linked from the government's procurement FAQ. NICSI publishes its own GeM notices with dates, bid references, GeM links, and PDFs. | Import visible rows from saved NICSI pages. Direct GeM automation and national coverage remain pending. |
| CPPP | Public ePublishing lists active notices, deadlines, and corrigenda. The published bulk XML workflow uploads metadata to CPPP. | Confirm a permitted, stable export or documented read interface before enabling synchronization. |
| IREPS | The official portal offers Search E-Tenders and publishes some notices and updates. | Confirm a permitted automated retrieval method independently. |
| AAI | AAI publishes guidance for searching its notices. | Verify an automated method and distinguish AAI-issued records from their copies on central portals. |

Official references include the [DPIIT procurement FAQ](https://apps.dpiit.gov.in/b-ready/assets/FAQ-MarketCompetition-Procurement.pdf),
[NICSI GeM bids](https://nicsi.nic.in/nicsi/nicsi-gem-bids/),
[CPPP ePublishing](https://eprocure.gov.in/epublish/app),
[CPPP bulk XML instructions](https://eprocure.gov.in/cppp/sites/default/files/eproc/XMLStepbyStepDocument.pdf),
[IREPS](https://www.ireps.gov.in/), and [AAI's tender search FAQ](https://www.aai.aero/en/content/how-search-aai-tender-aai-website).

## NICSI import

NICSI permits non-commercial informational reuse with attribution, subject to
its policies. The public page returned a visible tender table. Its
`robots.txt` response was an HTML landing redirect, so the adapter accepts
operator-supplied captures. Each rendered page can be saved and imported
independently. Automated pagination and archive crawling remain pending.
[NICSI terms](https://nicsi.nic.in/nicsi/terms-and-conditions/)
[NICSI copyright policy](https://nicsi.nic.in/nicsi/copyright-policy/)

The adapter accepts bounded UTF-8 HTML. It checks the table layout, references,
dates, and link origins and reads visible cells without executing scripts or
fetching linked files. It uses the file modification time as the observation
time and records the import time separately. Preserve the modification time
when moving snapshots. Older captures cannot overwrite newer observations.

The published start date supplies the publication date. Closing timestamps
use Asia/Kolkata and are stored in UTC. The listing does not establish financial
amounts, locations, MSME exemptions, or formal corrigenda for the imported
records. Those fields stay unknown until sourced. Update the file atomically
before scheduled imports. Celery Beat schedules local imports.


## Phase 1 connector ingestion

The common connector declares its source identity and the operations it
supports. Its async context owns the connection. It returns a page of raw
records and provides a Pydantic normalizer. The ingestion service accepts
those pages or a local JSON capture. It records a run, then commits one page at
a time while holding the source row lock. It reports fetched, inserted,
updated, skipped, and failed records. An invalid record is counted and the
rest of the page can finish. A database failure rolls back the current page.
Earlier committed pages and their counters remain available. The service
never infers cancellations or expirations from missing rows.

The GeM adapter shares HTTP session, CSRF, PDF validation, and flags handling
with the standalone probe. It omits the page key for the initial request and
uses the observed page size of 10 for subsequent offsets. It refreshes a
confirmed expired session once. A rate-limit response stops the run and
exposes a structured retry interval or date when valid. Full detail is
unsupported in the observed contract. The corrigendum call returns two
flags. Direct HTTP requires explicit approval. Connector ingestion is only
started through the bounded command. [GeM access investigation](../GEM_DATA_ACCESS.md)

The standalone probe defaults to offline. After written authorization for the
listing routes, `python -m scripts.test_gem_connection --live-approved` from
`backend/` opens a fresh HTTPX session and requests only the two listing pages.
It reports whether GeM issued or renewed the CSRF cookie, whether the token
changed, and the page totals and counts. The diagnostics contain no cookie
values. The probe stops on ambiguous CSRF cookies, access challenges, or
rate limits. An expired cookie or explicit session expiration permits one
session refresh for the entire probe.

Local JSON uses the file modification time as the observation timestamp.
Connector pages share the run's observation timestamp. Once a record has a
stored observation, an equal or older observation cannot replace it.
Reported totals can describe a larger upstream dataset than the local file.
Numeric source statuses are retained as raw metadata. Naive timestamps are
retained in raw metadata without conversion to an instant. Their written
calendar day can populate publication date. An explicit source offset is
converted to UTC. Where the upstream record lacks a title, the private catalog
uses its bid reference as a display fallback.

### PostgreSQL schema changes

| Existing table | Phase 1 storage |
| --- | --- |
| `tender_sources` | Retains the source code as primary key and homepage as base identity. Adds enabled status, JSONB configuration, and timestamps. Configuration is reserved for non-secret settings. |
| `tenders` | Retains UUID and source-scoped external ID. Adds a separate source-scoped provider ID, ministry, quantity, type, start instant, parent reference, flags, JSONB metadata, connector hash and observation timestamps, and public visibility. Existing creation time serves as first seen. |
| `tender_documents` | Retains the unique tender/URL and records document type, optional content hash, processing status, and update time. Candidate GeM links are unverified until the approved workflow verifies and releases them. |
| `ingestion_jobs` | Retains run UUID, source, status, start and completion times, and error code. Adds page, inserted, updated, skipped, and failed counts alongside fetched and changed counts. |

Revision `0003_connector_ingestion` preserves existing public tenders and
linked documents. It rejects downgrade while private tenders or unverified
documents are present. Archive those records before any planned rollback.
Exact source identity and reference can reconcile a legacy NICSI record
with a provider ID while preserving its UUID. JSON metadata cannot replace
the released NICSI fields or expose its candidate documents. If NICSI later
publishes a JSON-only tender, the public fields are populated from the NICSI
snapshot. Other sources keep their own identities even when titles match.

### Add a source

1. Implement `TenderSourceConnector` in `app/integrations/tenders/` with a
   unique code, supported capabilities, and an async connection context.
   Return `SourcePage` with the provider's continuation, and normalize records
   to `NormalizedTender`. Unsupported detail, document, or amendment methods
   should fail explicitly.
2. Normalize identifier and date semantics from provider documentation.
   Preserve the original source fields needed for auditing and omit
   credentials or session data. Use source fixtures to verify invalid rows,
   pagination, and replay.
3. Pass the connector to `ingest_connector` with an explicit page limit.
   Verify access, document rights, and update semantics before enabling any
   live entrypoint or publishing rows. No change to the common ingestion
   transaction or identity rules is required for a new adapter.


## Bounded GeM runs and resumption

`python -m app.modules.ingest_gem` reuses the source page ingestion service.
The command requires `FETCH_DATA=true` and explicit confirmation of automated
listing access. It caps
each invocation at 10 pages and 100 records, and applies the request delay to
session and listing requests. The record budget reserves a full page before
a request. A remainder smaller than ten records is unused. Dry-run validates
listing records without writing jobs, checkpoints, or tenders. Its duplicate
counts cover only the fetched sample.

Revision `0004_connector_checkpoint` adds a nullable checkpoint on each
ingestion job. A page commits its rows, counters, and next-page checkpoint
together. A failed page rolls back without advancing the checkpoint. A resumed
run has its own ID and carries the original observation time, so records
already seen in that scan count as duplicates when they reappear. Repeat
imports with a new observation report unchanged records separately.
The previous run ID and listing query are retained in the checkpoint. A
transaction-scoped advisory lock permits one bounded GeM run at a time per configured
database. Ctrl-C and SIGTERM finalize the run as interrupted when possible.
After a hard stop, the last committed checkpoint remains usable once the
database releases the transaction lock. A completed listing has no next page.

The command stops on rate limits, access challenges, and persistent
authorization or transport failures. It reuses the session handler's single
refresh after confirmed expiry. A saved provider `Retry-After` blocks a new
or resumed run against the same database until the deadline. A dry-run
reports the deadline without storing it. Honor any instructions from GeM
when a response provides no retry deadline. Transient request failures are
resumed explicitly rather than retried automatically.

The report separates fetched records from committed results. A failed
page can increase the fetched count without increasing valid, invalid, or
write counts. Average latency includes the HTTP requests within the run,
including session requests, and excludes configured waits.

### Start dates and source ordering

The listing requests `Bid-Start-Date-Latest`. Both bids and reverse auctions
prefer `final_start_date_sort`, then `final_start_date` and `b_start_date`
when an earlier field is empty or unreadable. End dates use the corresponding
aliases in the same order. All raw values are retained. A date without an
offset supplies a calendar day when parseable. It cannot supply a comparable
instant. The standalone probe reports counts by bid type, selected field, and
date issue. There was no permitted capture of the original 20-record probe in the repository.
The subsequent PostgreSQL audit confirmed that all 100 reverse auctions in
that local batch supplied offset-aware `_sort` dates. Regular bids were
outside that batch. The server's sort key cannot be
inferred from the sort parameter alone.

Offset-based resume continues from the last committed page. An upstream
publication or update can shift records across offsets between requests.
Deduplication handles overlaps, but offsets cannot guarantee coverage when
the listing changes. The importer never stops early on dates and never
cancels tenders based on an incomplete scan.
