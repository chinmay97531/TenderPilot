# Gemini embeddings and generation

TenderPilot uses one backend `GEMINI_API_KEY` with the Gemini Developer API.
PydanticAI uses the Google provider for text generation and tool calls. The
embedding adapter calls the synchronous embedding endpoint with explicit
document and query task types and L2-normalizes validated vectors.

| Pipeline | Default |
| --- | --- |
| Document and query embeddings | `gemini-embedding-001`, 768 dimensions |
| Assistant, requirement candidates, and tender summarization | `gemini-3.5-flash-lite` |
| Offline test and development mode | Explicit `mock` providers |

Google lists both defaults for standard free-tier usage. Synchronous
`batchEmbedContents` embeds several inputs in an ordinary request. The smoke
test uses only that endpoint and `generateContent`, without grounding, paid
Batch API jobs, or provider-side context caching. Check your project's
billing configuration and limits before approving any external evaluation.
For this phase the operator confirmed the evaluation project had no billing
account. Keep that project unbilled for a zero-cost workflow.
[Google pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-embedding)
· [Flash-Lite capabilities](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)
· [Google embeddings guide](https://ai.google.dev/gemini-api/docs/embeddings)
· [PydanticAI Google provider](https://ai.pydantic.dev/models/google/)

## Local activation

Set the following in the backend environment for a synthetic or otherwise
approved workflow. The existing loopback preview and account settings are
described in the [configuration guide](../configuration.md). Explicit old
`mock` or `openai` provider overrides continue to take precedence. For Gemini,
remove those overrides from your deployment configuration or set each
participating provider explicitly to `gemini`. Legacy explicit model values
also continue to take precedence.

```dotenv
RAG_ENABLED=true
RAG_ALLOW_EXTERNAL_PRIVATE=true
RAG_ALLOW_EXTERNAL_QUERIES=true
ASSISTANT_ENABLED=true
ASSISTANT_ALLOW_EXTERNAL_PRIVATE=true
REQUIREMENT_ALLOW_EXTERNAL=true

# Optional protected Phase 7 tender summarization
AI_ENABLED=true
AI_ALLOW_EXTERNAL=true
AI_ALLOW_PRIVATE_DOCUMENTS=true
```

Configure only the features you intend to use. Keep query transmission
disabled for keyword-only assistant retrieval. For offline use choose
`RAG_PROVIDER=mock`, `ASSISTANT_PROVIDER=mock`, and, if enabled,
`AI_PROVIDER=mock`, then leave external permissions off. A missing Gemini
key yields a provider-unavailable status. Tender discovery, service readiness,
and deterministic eligibility still use their existing infrastructure.

The API and document worker must use the same provider and embedding profile.
Docker Compose's backend and worker share the backend environment file. The
loopback preview remains a host-mode workflow. Deploy web and API credentials
independently, and apply database migrations through the existing direct
migration connection. Gemini does not require a new migration or a change to
Neon's pooler or TLS settings.

## Selected indexing and compatibility

After extracting a permitted document, use **Build index** on that document
version's protected page. The equivalent operator request is a preview-gated
`POST /api/v1/development/tenders/{tender_id}/documents/{document_id}/{version_id}/index`.
Start the existing document worker using
`python -m app.modules.tender_documents worker` from `backend/`. The worker
uses its normal selection, retry, lease, and persistence logic. Gemini
extraction does not automatically queue documents. Repeated index requests
reuse a ready model profile. An explicit retry can reuse previously embedded
chunks, and changing provider or model with a matching chunk layout reuses
the document chunks and preserves incompatible vectors.

The current schema uses an unconstrained pgvector column with stored
dimensions and a dimension check from 1 to 3072. Compatible exact cosine
ranking is scoped to a tender and version before comparison. The table key
namespaces vectors by chunk and profile. The profile identifies the provider,
model, dimension, and normalization/task convention. Separate layout
tracking identifies chunk sizes and overlap. Earlier mock or OpenAI vectors
can coexist with Gemini. Index only the selected document versions when
switching providers. There is no global rebuild or ANN-index migration.

## Privacy and budget controls

Review each document for permission before selecting it. External generation
receives only bounded tender evidence from the current indexed scope. It
cannot read or transmit account profiles and cannot approve a requirement,
change a review, or override the rule engine. Structured candidates require
exact quotes and an independent operator review. Only the server resolves
the cited chunk and verifies that its document version is current.

Valkey enforces a shared per-key request limit across runtime API and worker
processes. A Google 429 pauses further requests for that key across both.
Local rate limits can defer an indexing batch. Provider error messages and
credentials stay out of API responses. Retries are bounded for transient
embedding failures, and agent calls are constrained by the existing tool and
token budgets. Completed embeddings are persisted and reused by digest and
profile. Repeated queries in the same assistant request reuse their vector in
memory. Questions are not persisted as cache keys. Free and paid tiers have
different data handling policies. Keep the free-tier workflow limited to
synthetic or explicitly approved non-sensitive material.
[Google Gemini API terms](https://ai.google.dev/gemini-api/terms)

## Reproduction and evaluation

Run automated offline checks with `make test-integration`. The simulated
Gemini contract test exercises real request serialization, database
persistence, PydanticAI tools and typed outputs against synthetic responses.

The opt-in Gemini smoke test enforces no more than 20 HTTP calls and an
approximate 20,000-input-token budget. It accepts only the two listed model
endpoints and stops on the first provider error. After confirming a no-billing
project and permission for synthetic data, run from the repository root:

```sh
TENDERPILOT_GEMINI_SMOKE=approved-no-billing-synthetic \
  PYTEST_ADDOPTS='-s -k phase95_gemini_smoke' make test-integration
```

Phase 7 tender analysis can use the [existing opt-in synthetic evaluation](ai-evaluation.md).
The [Phase 8 evaluation guide](tender-assistant.md#evaluation-and-benchmark)
has the command for the larger labelled retrieval and assistant comparison.
The [Phase 9 scenario evaluator](private-eligibility.md#verification-and-limitations)
runs independently of a model. Use the smoke test's cited EMD extraction to
check the Phase 9 Gemini candidate contract. Broader extraction accuracy
requires more independently annotated tender clauses. The full provider
evaluations require separate approval and may exceed the smoke budget.

## Phase 9.5 smoke results

The operator confirmed that Google AI Studio showed no billing account.
The smoke used only synthetic tender clauses in disposable PostgreSQL.
Across the initial run and targeted retries, the transport made 18 requests.
Seventeen returned HTTP 200. Generation reported 6,475 input tokens and
303 output tokens. The embedding endpoint did not return usage totals.

- Document and query embeddings passed. pgvector persisted and read
  normalized 768-dimensional vectors. The expected clause appeared in the
  top five for each of keyword, Gemini semantic, and hybrid retrieval in
  the synthetic check.
- The assistant called a tender-scoped tool and returned the exact supported
  clause. Its first missing-evidence run repeated an empty search and reached
  the tool workflow's request cap. The agent now removes function tools
  after an empty tender search, and the live missing-evidence rerun abstained.
- Google rejected the deeply nested candidate schema with HTTP 400. The
  final provider contract uses a small structured envelope, followed by
  strict backend validation of each proposal, expression, and exact quote.
  The live retry passed with the expected mandatory EMD expression and current
  document-version citation. The generation call took about 4.68 seconds and
  reported 539 input and 112 output tokens. The indexed candidate remains
  subject to operator verification.

The pinned PydanticAI release supports the HTTPX transport used for shared
quota enforcement and smoke metering. It warns that this transport API will
be replaced by HTTPX2 in PydanticAI 3. The project pins PydanticAI below 3.
These checks establish synthetic connectivity and compatibility. Full
provider evaluation, real-tender validation, and deployment on Neon are
separate verification steps.

Local regression verification passed 136 backend tests, with the two
opt-in provider tests skipped in the offline suite, and 45 frontend tests.
Ruff, mypy, ESLint, TypeScript, Prettier, the production webpack build,
Compose configuration, and the uv lock check passed. Alembic reported no
schema drift after upgrade, downgrade, and re-upgrade on disposable services.
The browser verified account isolation, profile changes, assessment
recalculation, and citation navigation with the offline provider.
