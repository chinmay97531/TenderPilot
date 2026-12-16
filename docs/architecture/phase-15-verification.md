# Phase 15 document intelligence verification

Verification date: December 6, 2026 IST. Codex ran these checks from source
baseline `23cc8c7` plus the Phase 15 working tree. The local corpus consists of
fictional notices written for this test. Its expected excerpts, pages, scopes
and abstentions were set before the test ran.

## Infrastructure

| Dependency | Observed hosted result |
| --- | --- |
| Neon PostgreSQL | Read-only transaction succeeded. Connect and query took 8,432 ms. The deployed database is at `0018_account_avatars`. |
| pgvector | Installed version 0.8.7. No document embeddings were present. |
| AWS S3 | `GetBucketLocation` returned `us-east-2` for the configured `tenderpilot-documents` bucket. PostgreSQL referenced zero S3 document versions. |
| Valkey | Application connection responded to PING in 669 ms. |
| Celery broker and result backend | The underlying Valkey connections responded in 620 ms and 659 ms respectively. Hosted worker registration and Beat liveness were not checked. |
| Gemini | A key is configured. The embedding profile uses `gemini-embedding-001` at 768 dimensions. No provider request was made. |

Both GeM runtime flags were off. Hosted PostgreSQL had zero document versions
and zero linked document references. The `document_acquisitions` table is
absent on that revision. The hosted backfill dry run requires its schema, so
it was not executed there. No hosted migration, S3 object write, GeM request,
Gemini request or deployment took place.

## Acquisition and extraction

The local integration suite exercises exact verified-link discovery during
listing ingestion, enqueueing, bounded acquisition, content-type and PDF
validation, an immutable checksum-addressed upload, current-version tracking,
extraction and indexing. GeM HTTP and AWS S3 responses were simulated. Real
PostgreSQL, pgvector and Valkey handled persistence, queries and queues. The
pipeline tests cover replay, lock contention, retry timing and a source pause.
A GeM timeout followed by an S3 upload 503 preserved the retryable job
without creating a premature version. The successful retry created one
version and queued extraction.
Manual review still controls catalog and assistant publication. Original
document signatures are short-lived and reissued after an authorized request.

The dry-run command is available from `backend`:

```sh
.venv/bin/python -m app.modules.gem_documents backfill --max-tenders 10 --max-documents 10 --dry-run
```

The command ran against the empty disposable catalog and returned zero tenders,
zero documents and zero jobs queued. A separate integration fixture planned
one verified document at a 20 MiB maximum and did not enqueue it in dry-run
mode. The first request per verified candidate is a PDF GET. Ten initial attempts at
the default 20 MiB limit allow up to 200 MiB of PDF payloads and ten S3 PUT
attempts. Retries add requests and extraction reads the stored PDF. The
available hosted records currently support no verified candidates. Actual
hosted GeM attempts, S3 uploads and billable API requests for this
verification were zero. The five-PDF corpus used 7,668 bytes of local storage.
The bucket location check does not inventory other objects.

The extractor uses pypdf and pdfplumber, retaining page text, per-page tables
and extraction warnings. Existing tests cover Unicode, tables, corrupt and
encrypted input, native and empty pages, limits and partial extraction. Phase
15 excludes failed and OCR-required page text from new chunks and prevents a
chunk from spanning a missing page. Older chunks are left in place. There is
no OCR engine. Multi-column reading order, repeated boilerplate, broken line
wrapping and tables continued over multiple pages still need verification
against representative authorized PDFs.

## Retrieval and grounding

The [question dataset](../../backend/tests/phase15_corpus.py) and [integration
test](../../backend/tests/test_phase15_document_evaluation.py) exercise five
physical PDFs (three bids, a corrigendum and a private decoy), with 18
extracted pages, 18 chunks and 18 mock embeddings. The test compares hits with
preannotated source references and compares quoted assistant text with the
actual extracted source pages.

| Mode | Recall@5 | Median retrieval | p95 retrieval |
| --- | ---: | ---: | ---: |
| Keyword | 55/56 (98.2%) | 1.42 ms | 1.89 ms |
| Semantic, lexical mock vectors | 56/56 (100%) | 1.45 ms | 1.67 ms |
| Hybrid, lexical mock vectors | 56/56 (100%) | 1.52 ms | 1.83 ms |

These are loopback timings for a small controlled corpus. The semantic and
hybrid results measure PostgreSQL exact cosine search and reciprocal rank
fusion against deterministic test vectors. Production model quality and full
production-catalog latency remain unmeasured. The evaluation used five mock
indexing batches with 18 inputs, 108 mock query embeddings in the retrieval
comparison and 53 assistant tool calls. Live token usage was zero.

The offline PydanticAI path returned all expected evidence for 49/49
answerable questions, abstained on 5/5 designed negatives, and covered each
expected document for 4/4 comparisons. All 63 citation excerpts matched the
stored page, document, tender and version. The 63 extractive findings were
each backed by the cited excerpt. Median and p95 answer latency were 14.06 ms
and 17.06 ms. The private decoy and injected instruction did not surface in the
answer. These results measure evidence coverage and grounding by the mock
extractive agent. Free-form Gemini answer accuracy, unsupported claim rates
on real tenders and real-provider injection resistance remain unmeasured.

A separate exact-search benchmark spread synthetic 768-dimensional chunks
across 20 published tenders, ran ten requests per mode and used one
concurrent client:

| Catalog chunks | Keyword p50 / p95 | Semantic p50 / p95 | Hybrid p50 / p95 |
| ---: | ---: | ---: | ---: |
| 1,000 | 5.23 / 5.53 ms | 4.14 / 4.29 ms | 8.19 / 8.63 ms |
| 10,000 | 37.59 / 40.39 ms | 30.11 / 31.49 ms | 68.35 / 77.77 ms |

The corpus uses repeated mock vectors and synthetic clauses. These timings
give a baseline for comparing query plans and do not predict Neon latency
or production concurrency.

Selected-document search now balances candidates across the tenders that own
the selected documents. Each retrieval query still carries the exact selected
document filter. The bounded metadata tool supplies reference, title, buyer,
department, closing time, quantity, estimated value and EMD for authorized
scoped tenders. All-catalog retrieval retains a single bounded search. Search
still uses the latest version, active profile and publication controls. No
embedding dimensions, chunk sizes, overlap or ANN indexes changed.

## Application flow and boundaries

- A loopback FastAPI process returned HTTP 200 for health and readiness. The
  protected metrics API returned 401 without a token and succeeded with the
  dedicated local preview token. The protected Next.js ingestion page also
  rendered acquisition, extraction and analysis metrics from that API. An
  unauthenticated page request returned 401. Celery registered the required tasks,
  completed a broker/result round trip, and consumed extraction and indexing
  jobs dispatched by a single local Beat process.
- Fresh local migration and populated upgrade to `0019_document_acquisition`
  passed. Downgrade to `0017_recent_tender_views` and re-upgrade preserved the
  seeded account. `alembic check` reported no model drift.
- The protected ingestion monitor reads acquisition, extraction, indexing and
  quota state. Its worker and scheduler timestamps represent observations of
  acquisition tasks and cannot establish the liveness of every worker or Beat.
  Retries target the recorded failed stage. The source pause must be reviewed
  before resuming requests.
- The existing assistant API tests exercise all four scopes, streaming,
  citation inspection, conversation ownership and private-source exclusion.
  Published citations open the exact page of the extracted preview. The
  original PDF is served as an attachment through a signed S3 URL.
- Document indexing and candidate requirement extraction are separate from
  publishing eligibility rules. Personal eligibility and bid preparation
  still use the existing reviewed revision and deterministic profile checks.
  Recommendations and notifications consume published tender/profile data,
  saved state and catalog changes. An index completion alone creates neither
  a recommendation nor a notification.

The failure checks exercised a GeM 429 and 403, a PDF read timeout, an invalid
PDF, duplicate storage, an S3 503, extraction failure and retry, simulated
Gemini quota exhaustion, queue consumption after a worker restart, a changed
document version, and unauthorized and empty retrieval. Tests verified the
expiry parameters on generated S3 signatures. No live provider outage,
hosted database interruption, or hosted worker or scheduler failure was
induced.

## Local operation and follow-up

Run these in separate terminals with local service configuration. Start one
Beat process for a given broker and queue.

```sh
make backend
make frontend
make worker
make scheduler
```

Before a hosted verification batch, obtain separate authorization to apply
`0019_document_acquisition`, then rerun the bounded read-only dry run. Select
up to ten named active tenders and their verified PDFs only after confirming
source permissions, request limits and the right to retain or share those
files. A real embedding and generation evaluation also requires current
free-tier verification and authorization for the selected material. For the
initial synthetic validation, cap it at 20 provider requests and approximately
20,000 input tokens, with a hard stop on quota exhaustion and a ₹0 API budget. Reuse the annotated answer format on reviewer-approved
real documents and keep restricted source text out of the repository.

## Regression results

To rerun the annotated evaluation, point `TEST_DATABASE_URL` at a disposable
loopback database named `tenderpilot_test` migrated to head and set
`TEST_REDIS_URL` to a disposable Valkey service.

```sh
cd backend
.venv/bin/pytest -q -s tests/test_phase15_document_evaluation.py
.venv/bin/python -m app.modules.benchmark_retrieval --catalog --chunks 1000 10000 --samples 10
```

- Backend: 211 passed in the full isolated run. A separate seeded demo run
  passed all four of its tests, including the dedicated demo test skipped in
  the full run. Two external provider tests remain opt-in. The existing
  PydanticAI Google-provider transport deprecation warning appeared.
- Frontend: 67 tests passed. ESLint, TypeScript, Prettier and the standalone
  webpack production build passed.
- Ruff lint and formatting, mypy and Docker Compose configuration validation
  passed. The Docker daemon was unavailable, so native disposable PostgreSQL
  and Valkey processes provided the local services.

## Browser evidence

Chromium exercised the standalone production frontend with a deterministic
loopback upstream. It verified current tender, selected tenders, selected
documents and all-catalog scope controls, streamed progress and a final
answer, Stop and Retry, history after a reload, an exact cited page, and the
floating-to-full-screen transition. The desktop and mobile viewport checks
passed. Backend authorization, S3 signature generation and document
processing ran separately against the actual FastAPI and database code.
Live expiry of an S3 signature and production worker/scheduler restarts
remain unverified.

- [Desktop assistant](../evidence/phase15/after-assistant-desktop.png)
- [Selected documents](../competition/screenshots/15-assistant-multi-document.png)
- [Cited page](../competition/screenshots/14-assistant-cited-page.png)
- [Mobile assistant](../evidence/phase15/after-assistant-mobile.png)
- [Floating assistant](../evidence/phase15/after-assistant-floating.png)
