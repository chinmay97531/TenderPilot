# Tender assistant and retrieval validation

Phase 8 adds an evidence-grounded assistant to the authorized local preview.
It uses the existing versioned PDF extraction, hybrid retrieval, accounts,
preview gate and PostgreSQL session factory. The existing eligibility and
document-analysis flows are independent.

## Setup

Apply migration `0010_tender_assistant` in an isolated local database.
Configure the existing local preview token, account signing key and exact
frontend origin. Start the API, frontend and document worker with
`RAG_ENABLED=true` and `ASSISTANT_ENABLED=true`. Keep
`RAG_PROVIDER=mock` and `ASSISTANT_PROVIDER=mock` for offline use. Index a
permitted tender document through the existing version page. In the protected
tender detail, open **Tender assistant**, sign in, and start a conversation.

The migration adds `assistant_conversations`, `assistant_messages`, and
`assistant_citations`. Ownership is bound to the existing account and tender.
Messages preserve status, provider-model name, prompt version, validated
structured output, and available request usage. Citation rows retain source
document and version relationships. Account and conversation deletion cascade
to the conversation data. Deleted citations are removed from history and
associated findings are withheld.

## Evidence workflow and security

1. The protected preview gate, current account session and tender-scoped
   conversation lookup authorize each operation. Cookie writes also require an
   approved origin. The Next.js bridge accepts only explicit routes and forwards
   the preview credential server-side.
2. The PydanticAI agent uses a request-scoped dependency. The six tools search the
   current tender, read metadata, read a retrieved passage, list document
   versions and their status, find relevant corrigenda, and check document
   readiness. Tools cannot supply a tender or user identifier, arbitrary SQL,
   URLs, file paths, or commands.
3. The model selects complete evidence lines using request-local references.
   The server accepts exact normalized lines from retrieved chunks and checks
   relevance to the question. It builds answer sections and citation IDs
   server-side. Before saving or sending an answer it rechecks current version,
   chunk identity, tender, document, page range and quote.
4. Contradictory monetary values or explicit opposing requirements are flagged
   for review. Relevant amendment and bid clauses can both be displayed.
   The assistant does not infer blanket precedence across documents. It also
   withholds conclusions when there is no supporting evidence.
5. A conversational follow-up can reuse the most recent eligible question
   within a bounded window for the same conversation. Full chat transcripts,
   other conversations, and private account data are not sent to the model.

The output is deliberately extractive. A prompt injection cannot select an
unretrieved citation or make the assistant access another tender. A suspicious
instruction filter adds a precaution, but scope and citation checks enforce
the boundary regardless of the prompt. This is not a general entailment or
amendment-precedence engine. Topics and conflict detection remain heuristic.
Results should be reviewed against the issuing authority's documents.

## API and streaming

Use the existing preview bearer credential and account access cookie with
`/api/v1/development/tenders/{tender_id}/assistant`. These routes are absent
from the public API.

| Method and suffix | Purpose |
| --- | --- |
| `GET /status` | Availability, documents ready, and offline/real mode |
| `GET /conversations` | Paginated conversation list for the signed-in account |
| `POST /conversations` | Create a conversation with an optional title |
| `PATCH /conversations/{id}` | Rename an owned conversation |
| `DELETE /conversations/{id}` | Delete an owned conversation and its history |
| `GET /conversations/{id}/messages` | Paginated conversation history |
| `POST /conversations/{id}/messages` | Accept a question and stream progress and the validated final answer |

Send `{"question":"How much EMD is required?"}` as JSON. The POST stream emits
a `progress` event, keepalive comments, and a final `answer` or `failure` event.
It does not stream raw model tokens, reasoning or tool results. Aborting the
request cancels the agent and marks an unfinished message cancelled. A deadline
allows recovery of a request interrupted by process loss. The per-account
request rate is enforced in Valkey. Model concurrency is bounded per API
process.

## Model configuration

| Variable | Default or effect |
| --- | --- |
| `ASSISTANT_ENABLED` | False |
| `ASSISTANT_PROVIDER`, `ASSISTANT_MODEL` | `gemini`, `gemini-3.5-flash-lite`. Choose `mock` for offline use. |
| `GEMINI_API_KEY`, `ASSISTANT_ALLOW_EXTERNAL_PRIVATE` | Unset and false. Both are required for Gemini assistant use. |
| `ASSISTANT_CONTEXT_TOKENS`, `ASSISTANT_OUTPUT_TOKENS` | 6,000 and 1,200 |
| `ASSISTANT_MAX_REQUESTS`, `ASSISTANT_TOOL_CALLS`, `ASSISTANT_RETRIES` | 4 requests, 6 tool calls, 1 model output retry |
| `ASSISTANT_CHUNK_LIMIT`, `ASSISTANT_HISTORY_TURNS` | 8 chunks, 4 prior questions available for follow-ups |
| `ASSISTANT_TIMEOUT`, `ASSISTANT_CONCURRENCY` | 25 seconds and 2 concurrent runs per API process |
| `ASSISTANT_REQUESTS_PER_MINUTE` | 8 per account |
| `ASSISTANT_INPUT_PRICE_PER_MILLION`, `ASSISTANT_OUTPUT_PRICE_PER_MILLION` | Unset. Costs are estimated only when both prices are configured. |

The mock is a PydanticAI FunctionModel and its UI is visibly labelled. Gemini
uses the Developer API and the same backend key as the embedding service.
External embedding lookups require the retrieval flags. See the [Gemini guide](gemini.md)
for the bounded Phase 9.5 provider checks.

## Evaluation and benchmark

Run the offline suite with `make test-integration`. To reproduce just the
labelled evaluation, use:

```sh
PYTEST_ADDOPTS='-s -k expanded_retrieval_and_offline_assistant' make test-integration
```

For real embeddings and optional real assistant evaluation, obtain explicit
approval to send the synthetic passages, configure the approved credentials
and model flags in the backend environment, and run:

```sh
TENDERPILOT_EXTERNAL_EVALUATION=approved-synthetic-only \
PYTEST_ADDOPTS='-s -k real_provider_evaluation' make test-integration
```

For a reduced authorized live run set `TENDERPILOT_EXTERNAL_CASES` to a
positive case count. The Gemini request governor remains active. Full provider
evaluations require approval separate from the Phase 9.5 smoke test.

The offline labelled set has 51 factual questions and four no-answer
questions, with separate superseded-version, cross-tender, and contradiction
tests. The representative run below used lexical hash vectors.

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR@5 | Citation integrity | Median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Keyword | 0.882 | 0.941 | 0.961 | 0.910 | 215/215 | 1.33 ms |
| Semantic | 0.706 | 0.902 | 0.980 | 0.822 | 255/255 | 1.44 ms |
| Hybrid | 0.784 | 0.961 | 0.961 | 0.863 | 255/255 | 1.79 ms |

All retrieval modes returned candidates for all four no-answer questions.
The deterministic assistant cited the expected supporting clause in 30 of
34 factual scenarios and abstained on all four no-answer scenarios. The
median on the 34 factual runs was 27.68 ms with 34 tool calls. Provider
tokens are unavailable for the mock. These measurements do not establish
real-model answer quality or production-scale throughput.

With `TEST_DATABASE_URL` pointing at a migrated, disposable loopback
`tenderpilot_test` database, run the benchmark from `backend/`:

```sh
.venv/bin/python -m app.modules.benchmark_retrieval --chunks 1000 10000 --samples 30
.venv/bin/python -m app.modules.benchmark_retrieval --chunks 1000 10000 --samples 30 --concurrency 4
```

The optional `100000` size was also tested locally. The utility emits
p50/p95/p99 timings and the actual retrieval plan
with buffer counts for every mode. One tenth of the synthetic corpus
belongs to the requested tender. All returned hits were checked against
that scope.

| Total chunks | Concurrency | Keyword p50/p95/p99 | Cosine p50/p95/p99 | Hybrid p50/p95/p99 |
| --- | ---: | --- | --- | --- |
| 1,000 | 1 | 3.92 / 4.68 / 5.86 ms | 4.20 / 6.04 / 6.83 ms | 5.85 / 6.90 / 7.05 ms |
| 1,000 | 4 | 6.17 / 29.36 / 31.80 ms | 5.06 / 6.81 / 7.37 ms | 6.06 / 8.48 / 8.59 ms |
| 10,000 | 1 | 13.36 / 16.02 / 16.27 ms | 7.71 / 13.74 / 14.35 ms | 16.52 / 17.73 / 18.32 ms |
| 10,000 | 4 | 15.69 / 40.99 / 48.39 ms | 10.88 / 12.56 / 12.84 ms | 13.62 / 17.77 / 18.87 ms |
| 100,000 | 1 | 48.40 / 119.24 / 160.83 ms | 88.03 / 275.22 / 864.10 ms | 142.97 / 269.82 / 483.36 ms |
| 100,000 | 4 | 70.30 / 104.68 / 105.74 ms | 107.36 / 160.32 / 163.20 ms | 142.43 / 164.42 / 166.91 ms |

The hybrid plan for the 100,000-chunk corpus compared 10,000 compatible
chunks in the selected tender. The large-corpus run overlapped with
Chromium verification and used 30 samples per mode, so its tails are
observations of that local run. The exact semantic SQL plans reported
71.46–108.22 ms at that size. Keep the exact index strategy for now.
A controlled per-model HNSW comparison is warranted if those tail
latencies exceed deployment targets. Selective filters, heterogeneous
vectors, live embeddings, and production-region performance still
require validation.

The isolated migration upgrade, schema consistency check, rollback to 0009
and re-upgrade passed. The full suite passed 128 backend and 43 frontend
tests. The external-evaluation case was skipped. Ruff, mypy, ESLint,
Prettier, TypeScript and the production webpack build passed.
Chromium verified account sign-in, an evidence-grounded EMD response,
conversation history after reload, and navigation to the cited page on
a synthetic private tender.

[PydanticAI agent documentation](https://pydantic.dev/docs/ai/core-concepts/agent/)
