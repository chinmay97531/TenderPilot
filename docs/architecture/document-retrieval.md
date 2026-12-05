# Document retrieval

TenderPilot's existing extraction worker writes versioned PDF pages and
tables. Phase 7 adds an opt-in index and passage search to the authorized
loopback preview. The existing AI analysis pathway remains independent.
Document text is treated as data throughout retrieval.

## Build and access the local index

1. Use an isolated local PostgreSQL database with pgvector. From `backend/`,
   run `.venv/bin/alembic upgrade head` against that database.
2. Set `RAG_ENABLED=true` and `RAG_PROVIDER=mock` for both the backend and
   document worker. Start the authorized loopback preview using the
   [README development settings](../../README.md). The mock uses no network.
3. Run `.venv/bin/python -m app.modules.tender_documents worker`. It runs
   indexing as well as extraction, with the existing
   `DOCUMENT_WORKER_CONCURRENCY` limit. For a bounded process, use the
   same module's `process --limit 10` command.
4. Import and extract a permitted document with the existing CLI. New
   completed or partial extractions queue indexing in the same database
   transaction. To backfill an existing local version, open its extracted
   document page and select **Build index**. Completed indexes can be
   rebuilt from the same page. Search from the tender's **Local documents**
   view.

The migration `0009_document_retrieval` adds `document_chunks`,
`chunk_embeddings`, and `document_index_jobs`. The chunk version foreign
key identifies the document and tender, so those IDs are resolved from
their existing relationships. Embeddings are isolated by a fingerprint
of provider endpoint, model and dimension. The current index job records
the chunking configuration and progress. Downgrading drops these derived
tables and leaves original PDFs and extracted pages available.

| Configuration | Default or effect |
| --- | --- |
| `RAG_ENABLED` | False. Gates worker indexing and protected retrieval endpoints. |
| `RAG_PROVIDER`, `RAG_MODEL`, `RAG_DIMENSIONS` | Gemini, `gemini-embedding-001`, and 768 dimensions. Explicit mock mode uses `mock-v1` and 256 dimensions. |
| `RAG_CHUNK_TOKENS`, `RAG_OVERLAP_TOKENS` | Estimated 600 and 100 tokens. Overlap follows paragraph and row boundaries where they fit. |
| `RAG_BATCH_SIZE`, `RAG_MAX_ATTEMPTS` | 16 chunks per batch and up to four job claims. |
| `RAG_REQUEST_TIMEOUT`, `RAG_REQUEST_RETRIES`, `RAG_SEARCH_TIMEOUT` | 15 seconds per request, two provider retries, and 12 seconds for search after access checks. |
| `RAG_EMBEDDING_URL`, `RAG_EMBEDDING_KEY` | Legacy OpenAI HTTPS endpoint and secret. Gemini uses `GEMINI_API_KEY`. |
| `RAG_ALLOW_EXTERNAL_PRIVATE`, `RAG_ALLOW_EXTERNAL_QUERIES` | Both false. Enable only with permission to transmit the corresponding document text or query. |

Select individual document versions for reindexing when the provider or layout changes. See the [Gemini guide](gemini.md). The worker will claim
only jobs with matching fingerprints. Claims have an expiry and a random
ownership token. Chunks are published atomically with their counts.
Embeddings are committed in batches, resumed after retry, and reused for
equal normalized hashes within a version. An expired or superseded
worker cannot finalize a reclaimed job. Retryable failures use backoff
and respect the provider's `Retry-After`. Partial extractions can be
indexed, with citations limited to extracted content.

## Search and access

- Chunking groups sections, clauses, paragraphs and extracted table rows.
  It preserves the extracted surface text and page provenance. NFKC and
  whitespace normalization are used separately for indexing and hashing.
  Oversized blocks split to maintain the estimated token budget. Duplicate
  chunks on different pages retain separate citations.
- Keyword search uses PostgreSQL's `simple` text configuration, GIN indexing,
  text rank, and a boost for exact clause and tender references. Semantic
  search uses pgvector cosine distance over compatible embeddings. Hybrid
  results use reciprocal rank fusion with a constant of 60, a stable
  tie-breaker, and at most four times the requested count per branch.
- Tender, document, version, type, section and page filters are applied
  before comparison. Default retrieval uses the newest version, including
  cases where a newer version has not finished indexing. An authorized
  operator can explicitly search a historical version. Text search can
  use built chunks while semantic indexing proceeds.
- Exact distance is used inside the filtered tender. The version and
  digest indexes bound chunk lookups and repeat-embedding reuse. HNSW
  is deferred because a shared mixed-model index needs fixed-dimension
  partitions and measured filter selectivity. A globally approximate scan
  can miss results after restrictive tender filters. Evaluate model-specific
  HNSW indexes when production-like evidence warrants them.
- All routes use the existing loopback preview authorization. Registered
  account and public endpoints have no retrieval route. Source references
  identify the protected document version and extracted page. Neither
  text nor original PDF locations are published automatically.

## HTTP endpoints

Use the loopback preview bearer credential with the prefix
`/api/v1/development/tenders/{tender_id}`. Write credentials to neither
application logs nor command history.

| Method and suffix | Purpose |
| --- | --- |
| `GET /documents/{document_id}/{version_id}/index` | Extraction status, index stage, progress and sanitized failure code. |
| `POST /documents/{document_id}/{version_id}/index` | Queue or rebuild a version with an eligible extraction. |
| `GET /index/jobs?offset=0&limit=25` | Paginated tender jobs. |
| `GET /index/stats` | Tender counts for the active provider and chunk layout. |
| `POST /documents/search` | Return bounded, citation-ready passages. |

Example request body with optional filters omitted:

```json
{"query":"earnest money exemption","mode":"hybrid","top_k":5,"page_from":2,"page_to":15}
```

## Verification and remaining work

The annotated synthetic evaluation covers EMD, turnover, experience,
technical specifications, certificates, submission deadlines, payments,
delivery, exemptions and corrigenda. Run the full local integration suite
with `make test-integration`. To print the evaluation alone, run
`PYTEST_ADDOPTS='-s -k offline_retrieval_evaluation' make test-integration`.
Retrieval validation also exercises
version supersession, authorization, filter behavior, stale claims, and
recovering a failed embedding batch.

| Offline mode | Recall@5 | MRR@5 | Correct citations | Ten queries |
| --- | ---: | ---: | ---: | ---: |
| Keyword | 1.00 | 1.00 | 10/10 | 22.15 ms |
| Semantic with lexical mock vectors | 1.00 | 1.00 | 50/50 | 15.28 ms |
| Hybrid with lexical mock vectors | 1.00 | 1.00 | 50/50 | 13.87 ms |

The exact cosine query's `EXPLAIN ANALYZE` reported 0.033 ms execution
on the ten-chunk fixture. The full suite passed 125 backend and 39
frontend tests. Alembic upgrade, schema consistency, downgrade to 0008
and re-upgrade passed against disposable PostgreSQL. Frontend lint,
type checking, formatting and a production webpack build passed.
A Chromium run against isolated loopback services searched a synthetic
private tender, opened the cited extracted page, and queued a rebuild.

No Neon migration, live GeM collection, paid model request, or external
document transmission was part of this work. Mock-provider results
measure infrastructure behavior and lexical retrieval on the fixtures.
External embedding quality, large-corpus performance, and a hosted
access model require separate validation. OCR-required versions still
depend on the existing document extraction workflow. Generative answers
are outside this phase.

Sources include the [pgvector indexing guide](https://github.com/pgvector/pgvector#indexing)
and the [OpenAI embeddings reference](https://platform.openai.com/docs/api-reference/embeddings/create).
