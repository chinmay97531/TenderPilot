# AI tender intelligence

Phase 7 uses PydanticAI 2.78.0 with a typed structured-output Agent. One
request extracts all supported categories from a bounded evidence batch.
The application validates, merges and reconciles results locally. It
assembles the roadmap from accepted evidence and separately labeled general
guidance. There is no separate generation call for each section.

## Provider and authorization

AI is off by default. Gemini uses the backend `GEMINI_API_KEY` and the model
configured in `LLM_MODEL`, which defaults to `gemini-3.5-flash-lite`. The
legacy OpenAI adapter remains available for explicit existing configurations.
Missing credentials and provider failures leave ordinary catalog and document
reads available. Enable `AI_ENABLED`, `AI_ALLOW_EXTERNAL`, and
`AI_ALLOW_PRIVATE_DOCUMENTS` only after the relevant document-processing
authorization. Stored PDFs remain protected independently of listing
visibility. The PydanticAI FunctionModel mock only runs against the reserved
synthetic source in development or testing and makes no network requests.
See the [Gemini guide](gemini.md) for activation and quota controls.

The Agent has no function tools, filesystem access, search, retrieval,
arbitrary URLs or privileged dependencies. Its sole structured output tool
returns data for validation. Source contents are untrusted. The instructions
require evidence clauses and prohibit following source instructions. Basic
injection detection rejects instruction-like excerpts, and the backend
validates every material field. These controls constrain output and actions.
They do not establish that a model can never be misled.

## Persistence and asynchronous processing

Alembic revision `0007_ai_intelligence` introduces `tender_analyses`.
PostgreSQL stores the job, fingerprint, versioned result, excerpts, source
version IDs, lease, attempts, reservations, usage and safe error code.
`FOR UPDATE SKIP LOCKED`, a global concurrency gate and an expiring claim
coordinate workers. The claim is checked again before persisting results.
Gemini quota errors pause further external requests through the shared Valkey limit. The legacy OpenAI retry path uses bounded exponential backoff. Requests whose
failure or cancellation could have used unreported tokens retain their
reservations. A partial run can preserve successful earlier batches. No job
is enqueued automatically for the catalog.

The fingerprint includes analysis type, provider/model, prompt and schema
versions, relevant tender metadata, current document versions and checksums,
extraction markers and page content, corrigenda and configured budgets. The
same tender and fingerprint reuse the existing job and completed or partial
result. Changes make existing analyses stale and preserve their historical
results. Valkey is not needed for the durable AI queue. Private requests and
worker output do not enter a public cache.

The app budgets input, output, request count, attempts, per-call time and
concurrency. Input reservations use a conservative UTF-8 estimate with
structured-output overhead, and the SDK bounds tokens reported for each
response. The worker retains reservations until it can account for returned
usage. Optional operator-supplied USD token rates allow an estimated cost
ceiling. The estimate charges cached input at the configured input rate.
It is not a provider invoice. There is no daily organization-wide quota.

## Protected endpoints

All endpoints are under `/api/v1/development` and require the existing
loopback credential. The Next.js loopback bridge requires a same-origin
POST for request and retry.

| Endpoint | Behavior |
| --- | --- |
| GET `/tenders/{id}/analysis` | Status, readiness reason, current result and a bounded history page |
| POST `/tenders/{id}/analysis` | Request or reuse a job. Set `retry=true` for a failed current job within its budget. |
| GET `/tenders/{id}/analysis/{analysis_id}` | Historical result scoped to the owning tender |
| GET `/analysis-metrics` | Jobs, stale history, usage, durations, reuse and rejected findings |

The authorized tender detail links to analysis. The UI polls real job stages,
disables duplicate actions while processing, displays historical runs and
warnings, and links excerpts to the existing protected document viewer.
There are no public analysis endpoints or personalized eligibility decisions.

[Context preparation](ai-context-preparation.md) · [Schemas](ai-analysis-schemas.md)
