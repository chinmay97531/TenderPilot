# TenderPilot configuration

The root Compose template configures the local database password. The backend
example covers local defaults and hosted service settings. The frontend has one
public API address and an optional server-only upstream. `make setup` creates
missing local files and fills the local database URL when it can generate matching
credentials. Existing environment files are preserved.

| File or injected environment | Required for |
| --- | --- |
| Root `.env` with `POSTGRES_PASSWORD` | Local Docker Compose database |
| `backend/.env` with `DATABASE_URL` and `REDIS_URL` | Backend database and cache. Valkey defaults to loopback locally. |
| `APP_ENV` and `CORS_ORIGINS` | Set `APP_ENV=production` when deployed and configure the exact origin of the deployed frontend. |
| `AUTH_SIGNING_KEY` | Account sessions. Use a separate random secret of at least 32 bytes. |
| `GEMINI_API_KEY` | Optional, backend-only Gemini credential. The same key serves embedding and generation. |
| `frontend/.env.local` with `NEXT_PUBLIC_API_BASE_URL` | Versioned public URL, required at production build time. |
| `frontend/.env.local` with `SITE_URL` | Optional frontend origin for social previews. Vercel can supply its production deployment hostname. |

Backend precedence is explicit `Settings` arguments, process environment, the
backend-local `.env`, and typed defaults. The file location is independent of
the launching shell. An explicit `_env_file=None` disables dotenv loading in
tests. Empty environment or dotenv values are ignored. Compose injects the
local service addresses and loads `backend/.env` into the API and worker only.
Use secret injection for deployment. Never put the Gemini key in a
`NEXT_PUBLIC_*` variable or the Compose root file.

Production validates configuration at each entrypoint. The API requires
exact HTTPS frontend origins, a signing key from `openssl rand -hex 32`,
and explicit PostgreSQL and Redis URLs. Worker/Beat additionally require
explicit broker and result URLs; the worker does not need the account key.
Alembic requires a separate direct `MIGRATION_DATABASE_URL` and does not
load an account session. Hosted PostgreSQL requires `verify-full` TLS, and
hosted Redis endpoints require authenticated `rediss://` with certificate
and hostname checks. Loopback-only verification and the isolated demo's
private container network are documented exceptions, not hosted defaults.
The [Neon release runbook](architecture/neon-release.md) covers the migration
role and the [production deployment guide](architecture/production-deployment.md) covers startup.

## Optional deployment overrides

Defaults below are for an unset value. Durations are in seconds unless noted.
A JSON array is required for list values.

| Setting | Default | Purpose and valid values |
| --- | --- | --- |
| `APP_NAME`, `API_V1_PREFIX`, `LOG_LEVEL` | `TenderPilot`, `/api/v1`, `INFO` | Service name, absolute path without trailing slash, and logging level `DEBUG` through `CRITICAL`. |
| `APP_ENV`, `CORS_ORIGINS` | `development`, loopback frontend origin | `development`, `testing`, or `production`. Exact HTTP(S) origins without paths. |
| `MIGRATION_DATABASE_URL` | Application DB URL | Direct migration DSN for Alembic when runtime uses a hosted pooler. |
| `DATABASE_SSL_MODE`, `DATABASE_SSL_ROOT_CERT` | Inferred, unset | TLS mode `disable`, `allow`, `prefer`, `require`, `verify-ca`, or `verify-full`, and optional CA file. Use verified TLS for hosted connections. |
| `DB_USER`, `DB_PASSWORD` | Unset | Optional database credential overrides. Compose uses them to avoid embedding its password in a URL. |
| `DATABASE_POOL_MODE` | `queue` | `queue` for a persistent process or `null` for a stateless runtime using a managed pooler. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | 5, 10 | Pool and extra connections. At least 1 and at least 0 respectively. |
| `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE` | 5, 1800 | Positive checkout timeout and connection lifetime of at least 1 second. |
| `DATABASE_CONNECT_TIMEOUT_SECONDS`, `DATABASE_QUERY_TIMEOUT_SECONDS` | 5, 10 | Positive finite connection and SQL command deadlines. `DB_CONNECT_TIMEOUT` is a compatibility alias for the first. |
| `REDIS_CONNECT_TIMEOUT_SECONDS`, `REDIS_SOCKET_TIMEOUT_SECONDS` | 3, connect timeout | Positive finite Valkey connect and socket deadlines. `CACHE_CONNECT_TIMEOUT` remains a legacy alias. |
| `CACHE_MAX_CONNECTIONS`, `CACHE_DEFAULT_TTL` | 20, 300 | Connection count and cache lifetime, each at least 1. |
| `READINESS_TIMEOUT_SECONDS` | 3 | Positive finite deadline per concurrent database and Valkey readiness check. Alias `READINESS_TIMEOUT`. AI is independent of service readiness. |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Local Valkey DBs 1 and 2 | Worker endpoints. Configure both explicitly for a hosted worker. |
| `CELERY_QUEUE`, `CELERY_WORKER_CONCURRENCY` | `tenderpilot.default`, 2 | Nonempty queue name and at least 1 worker slot. |
| `CELERY_TASK_SOFT_TIME_LIMIT`, `CELERY_TASK_TIME_LIMIT` | 25, 30 | Soft at least 1, hard at least 2 and greater than soft. |
| `CELERY_TASK_MAX_RETRIES`, `CELERY_TASK_RETRY_DELAY` | 3, 5 | Nonnegative retry count and positive retry delay. |
| `AUTH_ACCESS_SECONDS`, `AUTH_SESSION_DAYS` | 900, 30 | Access token lifetime 60–1800 seconds and session lifetime 1–90 days. |
| `AUTH_DEV_OUTBOX` | false | Boolean for the local development account outbox. |
| `DEV_CATALOG_ENABLED`, `DEV_CATALOG_TOKEN` | false, unset | Loopback preview in development with a shared server-side lowercase hex token of 32 random bytes. |
| `FETCH_DATA`, `GEM_LIVE_AUTHORIZED` | false, false | Source-fetch kill switch and explicit approval for automated GeM jobs. Stored-document processing is independent. |
| `INGESTION_EXECUTION_MODE` | `celery` | `celery` keeps Beat/worker scheduling. `serverless` runs bounded cycles in the FastAPI process (Vercel Cron / admin). |
| `CRON_SECRET` | Unset | Lowercase hex of at least 32 random bytes. Required in production when `INGESTION_EXECUTION_MODE=serverless`. |
| `SERVERLESS_INGESTION_DOCUMENT_LIMIT` | 8 | Documents acquired per serverless cycle, range 1–10. |
| `SERVERLESS_INGESTION_TIME_BUDGET_SECONDS` | 240 | Wall-clock budget per serverless cycle, range 30–290 (leave headroom under Vercel’s 300s ceiling). |
| `SERVERLESS_INGESTION_TEMP_DIR` | Unset | Writable extraction workspace. Defaults to `/tmp/tenderpilot` when `VERCEL=1`, otherwise `backend/local-data`. |
| `GEM_SNAPSHOT_PATH`, `GEM_SYNC_INTERVAL_SECONDS` | Unset, 0 | Operator-supplied snapshot file and nonnegative scheduling interval. Zero disables scheduling. |
| `STORAGE_BACKEND`, `AWS_REGION`, `S3_BUCKET_NAME` | `local`, unset, unset | PDF storage mode, common AWS region, and default S3 bucket. `AWS_S3_BUCKET` is the legacy bucket alias. |
| `S3_DOCUMENT_BUCKET_NAME` | Unset | Optional bucket in `AWS_REGION` for new tender PDFs and corrigenda. Avatars and older S3 PDF references continue using `S3_BUCKET_NAME`. |
| `S3_PRESIGNED_URL_EXPIRY` | 300 | Authorized download lifetime in seconds, range 30–900. |
| `DOCUMENT_STORAGE_PATH` | Application local-data directory | Optional path within ignored local storage. |
| `DOCUMENT_MAX_BYTES`, `DOCUMENT_MAX_PAGES` | 20 MiB, 150 | File size 1 KiB–100 MiB and 1–1000 pages. |
| `DOCUMENT_TIMEOUT_SECONDS`, `DOCUMENT_MEMORY_MB` | 60, 512 | 5–600 seconds and 128–4096 MiB. |
| `DOCUMENT_MAX_ATTEMPTS`, `DOCUMENT_WORKER_CONCURRENCY` | 3, 2 | Extraction attempts and concurrency, each 1–8. |

Root Compose overrides are `POSTGRES_DB` and `POSTGRES_USER` (both
`tenderpilot`), and `POSTGRES_PORT`, `VALKEY_PORT`, `BACKEND_PORT`,
`FRONTEND_PORT` (5432, 6379, 8000, 3000; valid TCP host ports). Port zero
allows disposable integration services to use ephemeral publishing. Compose
also reads `NEXT_PUBLIC_API_BASE_URL`, `CORS_ORIGINS`, and
`API_INTERNAL_BASE_URL`. The latter is optional and server-only, defaults
to the public URL in host mode, and defaults to `http://backend:8000/api/v1`
in the frontend Compose service. Host-mode private preview also needs its
server-only `DEV_CATALOG_TOKEN` and an explicit loopback
`API_INTERNAL_BASE_URL`. `ENABLE_UI_PREVIEWS` is an optional frontend
development flag with allowed enabled value `1`. `NEXT_TELEMETRY_DISABLED=1`
opts the Next.js tooling out of telemetry.

## AI settings

Gemini is the default provider for explicitly enabled real functionality.
Features and permission to transmit external data are independently disabled
by default. Gemini availability requires a nonempty `GEMINI_API_KEY` and the
specific permission flags. Offline operation requires explicitly choosing
`mock` for each participating service. The old OpenAI adapter settings remain
available for existing deployments and are optional. `EMBEDDING_MODEL` was an
unused setting and has been removed from the typed schema. Use `RAG_MODEL` for
retrieval embeddings.

| Setting | Default | Purpose and valid values |
| --- | --- | --- |
| `GEMINI_REQUESTS_PER_MINUTE` | 15 | Shared API and worker HTTP request allowance, 1–120 per minute. Google also applies its own model and content quotas. |
| `GEMINI_QUOTA_PAUSE_SECONDS` | 86400 | Shared Valkey pause following Google HTTP 429, 60–86400. Requests fail closed if the budget store is unavailable. |
| `RAG_ENABLED`, `RAG_ALLOW_EXTERNAL_PRIVATE`, `RAG_ALLOW_EXTERNAL_QUERIES` | false | Booleans controlling indexing and retrieval, approved document transmission, and approved query transmission. |
| `RAG_PROVIDER`, `RAG_MODEL`, `RAG_DIMENSIONS` | `gemini`, `gemini-embedding-001`, 768 | Provider `gemini`, `mock`, or `openai`. Model identifier up to 150 characters and dimension 1–3072 subject to provider support. Mock defaults to `mock-v1` and 256. |
| `RAG_EMBEDDING_URL`, `RAG_EMBEDDING_KEY` | Official OpenAI embeddings URL, unset | Legacy OpenAI adapter endpoint and credential. URL must be HTTPS without credentials, query, or fragment. |
| `RAG_CHUNK_TOKENS`, `RAG_OVERLAP_TOKENS` | 600, 100 | 64–1500 tokens, overlap 0–500 and strictly less than chunk size. |
| `RAG_BATCH_SIZE`, `RAG_MAX_ATTEMPTS` | 16, 4 | 1–32 chunks per request and 1–8 job attempts. |
| `RAG_REQUEST_TIMEOUT`, `RAG_REQUEST_RETRIES` | 15, 2 | Provider deadline greater than 0 and at most 45 seconds, 0–3 transient retries with exponential backoff. |
| `RAG_SEARCH_TIMEOUT`, `RAG_QUERY_CONCURRENCY` | 12, 2 | Search deadline greater than 0 and at most 30 seconds, and 1–8 query calls per API process. |
| `ASSISTANT_ENABLED`, `ASSISTANT_ALLOW_EXTERNAL_PRIVATE` | false | Booleans for assistant activation and transmission of authorized source text. |
| `ASSISTANT_PROVIDER`, `ASSISTANT_MODEL`, `ASSISTANT_API_KEY` | `gemini`, `gemini-3.5-flash-lite`, unset | Provider `gemini`, `mock`, or `openai`; model identifier up to 140 characters. Offline model defaults to `assistant-offline-v1`. The optional key is for legacy OpenAI. |
| `REQUIREMENT_ALLOW_EXTERNAL` | false | Boolean opt-in for structured Gemini candidates. Also requires Gemini RAG and assistant providers and authorization to transmit evidence. |
| `ASSISTANT_CONTEXT_TOKENS`, `ASSISTANT_OUTPUT_TOKENS` | 6000, 1200 | Input budget 1000–24000 and output budget 100–2500. |
| `ASSISTANT_MAX_REQUESTS`, `ASSISTANT_TOOL_CALLS` | 4, 6 | Caps of 2–8 model requests and 1–12 tool calls per answer. Extraction uses one model request. |
| `ASSISTANT_CHUNK_LIMIT`, `ASSISTANT_HISTORY_TURNS` | 8, 4 | Caps of 2–12 retrieved chunks and 1–8 historical turns considered for context. |
| `ASSISTANT_TIMEOUT`, `ASSISTANT_RETRIES` | 25, 1 | Deadline greater than 0 and at most 60 seconds and 0–2 structured output retries. |
| `ASSISTANT_CONCURRENCY`, `ASSISTANT_REQUESTS_PER_MINUTE` | 2, 8 | 1–6 requests in flight per process and 1–30 assistant requests per account per minute. |
| `ASSISTANT_INPUT_PRICE_PER_MILLION`, `ASSISTANT_OUTPUT_PRICE_PER_MILLION` | Unset | Nonnegative optional input and output USD rates for cost estimates. |
| `AI_ENABLED`, `AI_ALLOW_EXTERNAL`, `AI_ALLOW_PRIVATE_DOCUMENTS` | false | Booleans controlling tender summarization and authorization for external and private evidence processing. |
| `AI_PROVIDER`, `LLM_MODEL`, `AI_API_KEY` | `gemini`, `gemini-3.5-flash-lite`, unset | Provider `gemini`, `mock`, or `openai`; model identifier up to 140 characters. Legacy OpenAI key accepts alias `OPENAI_API_KEY`. |
| `AI_MAX_CONCURRENT_JOBS`, `AI_MAX_REQUESTS` | 2, 8 | 1–8 concurrent analysis jobs and 1–30 analysis requests. |
| `AI_MAX_INPUT_TOKENS`, `AI_BATCH_TOKENS`, `AI_MAX_OUTPUT_TOKENS` | 48000, 12000, 6000 | Total input 3000–300000, batch input 3000–64000, output 256–32000. |
| `AI_REQUEST_TIMEOUT`, `AI_MAX_RETRIES` | 30, 2 | Deadline greater than 0 and at most 120 seconds and 0–5 retries. |
| `AI_INPUT_PRICE_PER_MILLION`, `AI_OUTPUT_PRICE_PER_MILLION`, `AI_MAX_COST_PER_ANALYSIS` | Unset | Optional USD rates at least zero and a positive maximum cost, which requires both rates. |

Retrieval ranking, top-k, worker polling, and pagination retain defaults beside
their existing typed request or worker implementations. Integration-only
variables include `TEST_DATABASE_URL`, `TEST_REDIS_URL`, and the explicit
external-evaluation switches documented in the evaluation guides. They do not
belong in environment templates.

See [Gemini activation, indexing and validation](architecture/gemini.md).
