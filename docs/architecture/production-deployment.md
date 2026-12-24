# Production deployment

TenderPilot uses a Next.js frontend and three independently deployable backend
processes from the same image. FastAPI serves requests, Celery handles work,
and one Celery Beat replica schedules periodic work. PostgreSQL with pgvector
and Valkey remain shared services. This runbook describes deployment settings
and operator commands. Hosted deployment requires a separate release approval.

## Backend environment

Use the [production backend environment example](../../backend/production.env.example) as a starting
point. Supply secrets through the hosting platform or a protected server
environment file. The server reads `backend/.env` in a source checkout, with
process environment taking precedence. Keep the examples credential-free.

| Setting | Production value or policy |
| --- | --- |
| `APP_ENV`, `APP_NAME`, `API_V1_PREFIX`, `LOG_LEVEL` | `production`, `TenderPilot`, `/api/v1`, `INFO` |
| `DATABASE_URL` | Pooled application DSN with least-privilege role |
| `MIGRATION_DATABASE_URL` | Direct DSN with a migration role, required by production Alembic |
| `DATABASE_SSL_MODE` | `verify-full`; optionally supply the provider CA with `DATABASE_SSL_ROOT_CERT` |
| Database and readiness timeouts | Start with connect 15 s, query 10 s, readiness 20 s, then measure cold starts and warm requests |
| `REDIS_URL` | Verified TLS Valkey DSN, preferably dedicated to the application's cache and coordination |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Explicit verified TLS broker and results DSNs |
| `REDIS_CONNECT_TIMEOUT_SECONDS`, `REDIS_SOCKET_TIMEOUT_SECONDS` | Start at 5 s each |
| `CORS_ORIGINS` | JSON array of exact HTTPS frontend origins, primary frontend first |
| `AUTH_SIGNING_KEY` | Independent lowercase hex secret generated with `openssl rand -hex 32` |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Set both to enable Google sign-in |
| `STORAGE_BACKEND`, `S3_BUCKET_NAME`, `AWS_REGION` | `s3`, the existing private bucket, `us-east-2` for Ohio |
| `S3_DOCUMENT_BUCKET_NAME` | Optional private bucket for newly stored PDFs and corrigenda in `AWS_REGION` |
| `S3_PRESIGNED_URL_EXPIRY` | 300 s by default, with a validated range of 30–900 s |
| AWS credentials | Workload role or standard SDK chain. If needed, inject `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and temporary `AWS_SESSION_TOKEN` server-side |
| `FETCH_DATA`, `GEM_LIVE_AUTHORIZED` | Both `false` until source permissions and execution are approved |
| `GEM_VERIFY_AUCTION_PDFS` | Default `false`. With permission to verify listing-derived auction PDFs, enable on the backend and acquisition workers. [Verification and backfill](gem-document-pipeline.md#automatic-reverse-auction-verification) |
| `INGESTION_EXECUTION_MODE` | `serverless` on Vercel Hobby (no permanent worker/Beat). `celery` when a worker and Beat are hosted |
| `CRON_SECRET` | `openssl rand -hex 32` (or longer). Required for serverless production; Vercel Cron sends `Authorization: Bearer …` |
| `DATABASE_POOL_MODE` | `null` on Vercel Functions; `queue` for long-lived API containers |
| `SERVERLESS_INGESTION_DOCUMENT_LIMIT`, `SERVERLESS_INGESTION_TIME_BUDGET_SECONDS` | Defaults 8 and 240. Cap documents per invocation and stop before the platform duration limit |
| `GEM_CONNECT_TIMEOUT_SECONDS` | Connection deadline in seconds, default 15, range 1–30. PDF transfers also respect the overall document deadline |
| `GEMINI_REQUESTS_PER_MINUTE`, `GEMINI_QUOTA_PAUSE_SECONDS` | Shared per-key ceiling (default 15) and fallback pause (default 86400 seconds) when Google provides no usable retry hint |
| `GEM_SYNC_INTERVAL_SECONDS` | Zero disables Celery listing scheduling. Serverless coordination still runs when live GeM is approved and the cron/admin cycle executes |
| `GEMINI_API_KEY` | Server-only key for Gemini generation and embeddings |
| `ASSISTANT_ENABLED`, `RAG_ENABLED` | Both true for Gemini-backed assistant and indexing |
| `ASSISTANT_ALLOW_EXTERNAL_PRIVATE`, `RAG_ALLOW_EXTERNAL_PRIVATE`, `RAG_ALLOW_EXTERNAL_QUERIES` | Enable where sending the authorized source content and queries to Gemini is approved |

Outside production, the cache defaults to local Valkey database 0 and Celery
defaults to local databases 1 and 2. These are independent defaults. Setting
only `REDIS_URL` leaves the local Celery defaults in place. Confirm the hosted
plan supports Celery's commands and chosen database indices before deploying.
Use a separate service if the hosted cache imposes incompatible eviction or
broker semantics.

PostgreSQL uses a reusable SQLAlchemy pool for persistent processes. The
application role can use a Neon pooler DSN and Alembic uses the direct DSN.
Keep PostgreSQL certificate and hostname checks enabled. Size the combined
connection pools across API and worker replicas for the actual hosted plan.
`DATABASE_POOL_MODE=null` is available for short-lived deployments after
measuring the cold-connection cost.

## Backend release

1. Build the backend image from the repository root. Provide a protected
   environment file outside the image or inject variables through your host.
2. Back up the database and obtain approval for the production migration.
   Run the migration once using the direct migration role, before deploying
   the new processes. Compare the result with `alembic heads`.
3. Start the API, worker, and one Beat instance on a persistent container host.
   Terminate public HTTPS in the host's ingress or reverse proxy. Keep Celery,
   PostgreSQL, and Valkey private. Use the same image tag for all processes.

```sh
docker build -t tenderpilot-backend ./backend

docker run --rm --env-file /approved/backend.env tenderpilot-backend alembic upgrade head
docker run --rm --env-file /approved/backend.env tenderpilot-backend alembic current
docker run --rm --env-file /approved/backend.env tenderpilot-backend alembic heads

docker run --rm --env-file /approved/backend.env -p 127.0.0.1:8000:8000 tenderpilot-backend
docker run --rm --env-file /approved/backend.env tenderpilot-backend \
  celery -A app.workers.celery_app:celery_app worker --loglevel=INFO
docker run --rm --env-file /approved/backend.env tenderpilot-backend \
  celery -A app.workers.celery_app:celery_app beat --loglevel=INFO --schedule=/tmp/tenderpilot-beat
```

For a managed container service, use port 8000 with the image's default API
command. Route traffic after HTTPS `GET /api/v1/health` and
`GET /api/v1/ready` both return 200. Readiness checks PostgreSQL and Valkey.
Monitor extraction and indexing failures through job status and logs. Give
worker processes a graceful termination window for their bounded tasks.
A persistent volume shared by API and workers is required only for old
local-backed PDFs or when deploying with local storage. Replicate or import
approved local PDFs before removing that volume.

### Vercel serverless API (Hobby)

When the API project root is `backend/` and `INGESTION_EXECUTION_MODE=serverless`:

1. Set `CRON_SECRET`, `DATABASE_POOL_MODE=null`, and the usual Neon/Valkey/S3/CORS/auth secrets in the Vercel project.
2. Deploy so [`backend/vercel.json`](../../backend/vercel.json) registers the daily cron (`0 2 * * *` → `GET /api/v1/internal/ingestion/run` with `Authorization: Bearer $CRON_SECRET`).
3. Do **not** run Celery worker or Beat. The cron (and admin `POST /api/v1/admin/ingestion/run`) execute a bounded cycle: coordinate/snapshot → acquire ≤8 documents → extract/index/analyze while time remains → alerts/avatars if ≥20 s remain. Internal budget defaults to 240 s under the 300 s function ceiling.
4. Keep `FETCH_DATA=false` and `GEM_LIVE_AUTHORIZED=false` until live GeM is approved. Stored-document extract/index still runs when queued work exists.
5. Limitations on Hobby: cron is daily only (no 15–30 s polling), alerts/avatar cleanup share that cadence, `/tmp` is the only writable workspace, and large PDFs may exhaust memory/time and resume via existing leases on the next run.

## Diagnosing GeM connectivity

For `missing_csrf` or `ambiguous_csrf`, release matching backend and frontend
builds and follow [session recovery](gem-document-pipeline.md#recovering-a-paused-gem-session).
No new environment variables, credentials, database changes or cron edits
are required for the resume control.

Read the authenticated `/admin/ingestion` page. Expand **Recent GeM listing jobs**. A failed listing with zero records seen and no pending downloads points to discovery. Empty queues alone do not establish a successful download. The public catalog can lag a successful private import. An HTTP 200 for a batch acknowledges the request. Check the result body for `status: partial`, `listing_error` and `index_error` before retrying. Existing records with `timeout` cannot be classified retrospectively.

1. Release the same reviewed backend and frontend revision. Keep the backend's existing region for the first comparison. The 15-second default requires no new secret, database migration, change to the 300-second function limit or cron edit. The frontend only needs the new admin UI build. After cooldown, run **Fetch GeM documents only** once at `/admin/ingestion`. Compare session GET and listing POST errors separately from PDF claims. The [fetch-only CLI](gem-document-pipeline.md#isolate-a-gem-listing-failure) supports the same check from an authorized staging runner. Check the next authorized cycle before changing regions.
2. For repeated `connect_timeout`, compare the same build on an approved India-based runner using isolated staging PostgreSQL and Valkey, no production credentials, no AI and no overlapping schedules. With source permission and remaining shared allowance, run `uv run --locked python -m app.modules.ingest_gem --live-approved --dry-run --max-pages 1 --max-records 10` from `backend`. The command reserves real requests and can persist cooldowns in staging. Account for those requests across all environments. Never run a second scheduler against the same source. Stop on an access restriction or provider-directed pause.
3. For an isolated Vercel backend project, select **Settings → Functions → Function Regions → Mumbai** (`bom1`) before a new deployment. See [Vercel region configuration](https://vercel.com/docs/functions/configuring-functions/region) and [region identifiers](https://vercel.com/docs/regions). Use a staging admin cycle with isolated data, approved budgets and no downstream paid work. Compare listing records seen, timings and API/database latency with the previous region. A regional move affects the entire FastAPI function. If there is no improvement, retain the original region and ask the source operator about supported access. Do not change TLS verification or bypass access controls.
4. A `read_timeout` is a stalled response. For `dns_error` check name resolution. For `tls_certificate_error` or `tls_error` inspect the certificate chain or TLS negotiation. A `connect_timeout` alone cannot distinguish a slow handshake from a network routing problem.
5. Check Gemini separately. The worker checks the shared Valkey budget before claiming another job. A quota refusal leaves the job queued without spending its retry allowance. The batch stops indexing and retains the retry deadline. A later eligible cycle resumes. The provider pause uses the longer valid retry signal from the header and body within the 60-second to 24-hour bounds. Set the per-minute ceiling according to the approved quota. A historical rate-limit count can remain after the shared pause expires. Avoid repeatedly starting batches to clear it.

## S3 storage and publication

Use a workload role with `s3:PutObject` and `s3:GetObject` on
`arn:aws:s3:::BUCKET/pdf/v1/*`. For new PDFs, use `S3_DOCUMENT_BUCKET_NAME`
when set. Keep read access to `S3_BUCKET_NAME/pdf/v1/*` for older S3 records. Existing bucket encryption or KMS may require
additional narrowly scoped access. Retain Block Public Access. The adapter
uses conditional writes, SHA-256 checksums, and bounded, validated reads.
Stored object keys are stable and supplied to the extractor. Download URLs
expire and are issued only after the authenticated request passes document
visibility and version checks. Treat a valid presigned URL as a temporary
bearer credential. Do not record the complete URL in logs or analytics.

Account pictures use `avatars/{user_id}/{avatar_version}.webp` in the same
bucket. Give the API role `s3:PutObject`, `s3:GetObject`, and `s3:DeleteObject`
on `avatars/*`, and the worker role `s3:DeleteObject` on that prefix. Apply revision
`0018_account_avatars` before running the new API or cleanup worker. Keep
one Beat replica to schedule removal of retired objects. If bucket versioning
is enabled, existing S3 retention and lifecycle rules govern noncurrent copies.
[Account avatar contract](account-avatars.md)

Reviewing a tender and publishing it to the catalog and assistant are separate
operator actions. A successful upload, import, extraction, or reindex never
publishes a tender or document. Existing local records keep their local
storage references. To move a local document, reimport the same authorized
PDF using S3 storage; a matching checksum can reuse the existing version.

## Source acquisition and AI

[Document pipeline, backfill and monitoring](gem-document-pipeline.md)

Leave `FETCH_DATA=false` for initial deployment. Existing authorized documents,
stored-PDF processing, and bidder workflows continue to operate with source
fetching disabled. When written automated-access permission, execution
approval, permitted redistribution, and applicable limits are confirmed,
perform a bounded private import. From the backend project or backend image:

```sh
python -m app.modules.ingest_gem --live-approved --max-pages 2 --max-records 20 --request-delay 2 --dry-run
python -m app.modules.ingest_gem --live-approved --max-pages 2 --max-records 20 --request-delay 2
python -m app.modules.ingest_gem --live-approved --max-pages 2 --max-records 20 --request-delay 2 --resume RUN_UUID
python -m app.modules.tender_documents acquire --tender TENDER_UUID --document DOCUMENT_UUID --queue --live-approved
```

Use the actual approved lower limit if it is more restrictive. Checkpoints
support resumable imports. Beat's small discovery window rechecks recent
listings idempotently. Deadline changes in known tender records flow through
the existing revision and alert scan. Confirm each document link and its
permissions before queuing acquisition. Formal corrigendum discovery beyond
observed revisions and already linked documents requires an authorized source
contract. Worker and Beat handle stored document extraction and indexing,
plus queued analysis and alert processing independently of source fetching.
The evidence-grounded eligibility review workflow remains operator-initiated.
Reviewed candidate rules
are required before deterministic eligibility can use them.

Enable Gemini only upon approval for the intended data and under the configured
shared Valkey quota and token limits. Use the existing embedding model and
vector dimensions. The synthetic judge environment uses offline providers.
[Gemini setup and opt-ins](gemini.md)

## Vercel frontend

1. Import the monorepo and select `frontend` as Root Directory. Choose the
   Next.js framework preset and Node.js 24.x.
2. Set Install Command to `npm ci` and Build Command to `npm run build`.
   Leave Output Directory on the Next.js preset default. The standalone build
   is also used by the repository's Docker image.
3. Set `NEXT_PUBLIC_API_BASE_URL=https://api.example.com/api/v1` with the real
   HTTPS API domain. Optionally set server-only `API_INTERNAL_BASE_URL` to
   the same URL or a trusted private upstream. Use distinct settings for
   preview deployments and avoid granting arbitrary preview origins access
   to production accounts or data.
4. Enable Fluid Compute for the workspace route's 90-second streaming
   function allowance. Keep API quotas and application timeouts in effect.
5. Configure the public domain and add its exact HTTPS origin to the API
   CORS list. Register the exact
   `https://app.example.com/api/workspace/auth/google/callback` in Google's
   OAuth settings when using Google sign-in. The workspace bridge forwards
   authenticated requests and SSE on the frontend's origin. No cloud
   credential belongs in a `NEXT_PUBLIC_*` variable.
6. Smoke test the deployed registration and login flow, session refresh,
   logout, Google callbacks, CSRF rejection, and citation streaming across
   the configured domains. Email verification and password recovery require
   real delivery. Use a deployed delivery provider before enabling those
   production workflows. Production email signup remains gated. Existing
   email/password accounts and configured Google sign-in can authenticate.

[Vercel monorepos](https://vercel.com/docs/monorepos) · [Function limits](https://vercel.com/docs/functions/limitations) · [Streaming](https://vercel.com/docs/functions/streaming-functions)

## Assistant availability

The authenticated status endpoint keeps its existing HTTP codes. It returns
`X-TenderPilot-Assistant-State: disabled` with HTTP 404 when the assistant or
RAG is switched off, and `provider_not_configured` with HTTP 503 when
required provider settings are missing. The frontend forwards these two
values. An enabled assistant reports `documents_ready=false` while it has
no indexed evidence in scope. Generation and embedding quota failures
use the existing `provider_rate_limited` streaming error code.

## Lowest-cost deployment options

The local nginx judge release has no external service bill. For an internet
deployment, use an existing always-on Docker host for all three backend
processes if it has capacity, or budget for a persistent VM or individual
services. Vercel Hobby is for personal, non-commercial use. Render lists
Starter compute at $7 per process per month, giving a $21 monthly compute
baseline for three Starter services before higher-memory workers, data
transfer, taxes, or other services. Its free web service sleeps and does
not provide the complete always-on architecture. Neon and Aiven publish
bounded free-tier quotas and any selected plan still needs durability and
workload checks. S3 storage, requests, and transfer are metered. Estimate
them from actual stored bytes and monthly upload, read and transfer volume.
Continuous hosted operation at ₹0 cannot be guaranteed.

[Vercel pricing](https://vercel.com/pricing) · [Render pricing](https://render.com/pricing) · [Render free service limits](https://render.com/docs/free) · [Neon plan limits](https://neon.com/pricing) · [Aiven Valkey free tier](https://aiven.io/docs/products/valkey/concepts/valkey-free-tier) · [AWS S3 pricing](https://aws.amazon.com/s3/pricing/)
