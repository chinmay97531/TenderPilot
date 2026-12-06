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

1. Apply Alembic revision `0019_document_acquisition` to the intended database.
2. Confirm permission for automated listing and PDF access, applicable limits,
   and any permissions needed to publish content or send it to an AI provider.
3. Set `FETCH_DATA=true` and `GEM_LIVE_AUTHORIZED=true`, with
   `STORAGE_BACKEND=s3`, the existing `AWS_REGION` and document bucket. Set
   `GEM_SYNC_INTERVAL_SECONDS` to an approved positive interval. Zero leaves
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
