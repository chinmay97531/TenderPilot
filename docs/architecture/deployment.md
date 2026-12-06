# Deployment options

The API, frontend, and worker have independent process entry points. The API
and worker share the Python image. Both application Dockerfiles use a
multi-stage build and a non-root runtime.

| Component | Candidate hosting | Configuration |
| --- | --- | --- |
| Frontend | Vercel or AWS container hosting | Set the project root to `frontend/` on Vercel, or run the standalone image on ECS or EC2. Set the public API URL at build time, configure `API_INTERNAL_BASE_URL` when a private API address is available, and include the frontend origin in the API CORS allowlist. |
| API | AWS EC2 or ECS | Run the backend image and use `/api/v1/health` for process liveness and `/api/v1/ready` for dependency readiness. Inject service URLs and place the API network close to its dependencies. |
| Stateless API option | Vercel Functions | Root the project at `backend/`. Use `INGESTION_EXECUTION_MODE=serverless`, `DATABASE_POOL_MODE=null`, and `CRON_SECRET`. [`backend/vercel.json`](../../backend/vercel.json) schedules a daily Hobby-compatible cron at `/api/v1/internal/ingestion/run` with a 300 s / 1024 MiB function ceiling and a 240 s internal budget. |
| Worker | AWS EC2 or ECS (optional) | Required only when `INGESTION_EXECUTION_MODE=celery`. Serverless mode runs bounded acquire/extract/index/alert cycles inside the API invocation and leaves Beat empty. |
| PostgreSQL | AWS RDS or Neon | Set `DATABASE_URL` and optionally `MIGRATION_DATABASE_URL`. Check the chosen engine and role support `vector`. |
| Cache and broker | Amazon ElastiCache for Valkey or self-hosted Valkey | Use a standalone-compatible endpoint. Use separate logical databases where supported or separate endpoints for distinct workloads. Prefer verified TLS and network-restricted access. |
| Object storage | Amazon S3 | The environment accepts storage backend, region, and bucket settings. A future S3 adapter should use the AWS runtime role. |

Run `alembic upgrade head` as a release step with a direct migration connection
and a role that can apply the required DDL. A separate runtime role can then use
the API without extension-installation privileges. Set `DATABASE_SSL_MODE=verify-full`
for verified TLS and provide a trusted CA bundle with
`DATABASE_SSL_ROOT_CERT` where necessary. Connection URLs accept `sslmode`
and `sslrootcert` with explicit environment settings taking precedence. Use
asyncpg-compatible URLs and remove parameters specific to other drivers.
With Neon, start with a direct connection for migrations and verify prepared
statement and connection limits before using a pooled endpoint for the API.
Use the direct host from Neon's connection dialog for `MIGRATION_DATABASE_URL`
and the pooled host for `DATABASE_URL`. Check DNS resolution from the API's
network for the pooled host and from the migration runner for the direct host.
Readiness tests the runtime database and cache. It does not probe the migration
connection, Celery endpoints, or object storage.

The API runs the PostgreSQL and Valkey checks concurrently. For a VPN or
cross-region development connection where fresh engine initialization takes
about seven seconds, use the following starting values. Recheck cold and
warm latency from the actual deployment network before tuning further.

```dotenv
DATABASE_CONNECT_TIMEOUT_SECONDS=15
DATABASE_QUERY_TIMEOUT_SECONDS=10
REDIS_CONNECT_TIMEOUT_SECONDS=5
REDIS_SOCKET_TIMEOUT_SECONDS=5
READINESS_TIMEOUT_SECONDS=20
```

The PostgreSQL connect timeout covers opening the driver connection.
SQLAlchemy initialization and each subsequent SQL command also take time.
The query timeout applies per runtime command. Alembic uses the connect
timeout and its direct `NullPool` engine so a runtime query limit does not
truncate a migration. Readiness applies a separate deadline to each check
and may spend additional time cleaning up a cancelled connection. Allow
for that time in the upstream HTTP probe. Keep `DATABASE_SSL_MODE=verify-full`
and use a verified `rediss://` connection for hosted Valkey. The client
verifies the certificate and hostname by default. Use the lowercase
`ssl_cert_reqs=required` if you explicitly include the certificate mode
in `REDIS_URL`.

Long-lived API processes use `DATABASE_POOL_MODE=queue` to reuse connections
and pre-ping on reuse. Size the pool per replica against the provider limit.
If a serverless deployment needs to avoid an app-side persistent pool, set
`DATABASE_POOL_MODE=null` and use the provider's pooled endpoint. Each checkout
then opens a connection. Measure the latency and invocation limits before
choosing that mode. Existing `DB_CONNECT_TIMEOUT`, `CACHE_CONNECT_TIMEOUT`,
and `READINESS_TIMEOUT` settings remain compatible with older environments.

For Celery over TLS, use `rediss://` endpoints with certificate verification
configured for Celery's Redis transport and result backend. If the provider
has logical database or cluster restrictions, validate broker topology before
deploying the worker. Size the API pool across process replicas and size worker
concurrency against the dependencies used by future tasks.

References include the [Vercel FastAPI guide](https://vercel.com/docs/frameworks/backend/fastapi),
[Next.js deployment guide](https://nextjs.org/docs/app/getting-started/deploying),
[Neon pooling guide](https://neon.com/docs/connect/connection-pooling),
[Neon pgvector guide](https://neon.com/docs/extensions/pgvector),
[RDS extension matrix](https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-extensions.html),
and [ElastiCache guide](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html).

## AI provider

Gemini uses one backend-only secret injected into each authorized process.
Keep document and query permission flags explicit. The backend and worker
share the same embedding profile. The frontend receives only the public API
URL and its existing server-side configuration. The Gemini feature has no
schema migration and stays independent of health and readiness.
[Configuration reference](../configuration.md) · [Gemini guide](gemini.md)

## Phase 12 operator checklist

- Start with the [readiness audit](production-readiness.md) and reproduce
  the [disposable migration rehearsal](neon-release.md). Run migrations
  explicitly, ahead of the API and workers. A production Alembic process
  requires its own `MIGRATION_DATABASE_URL`; it does not need the signing key.
- Run the normal production API with `APP_ENV=production` and a validated
  browser origin, signing key, runtime PostgreSQL and Redis URLs. Use
  `uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers --no-access-log`
  behind the deployment boundary. The bundled image uses this command.
  Keep the private catalog and outbox off. The account bridge uses first-party
  secure cookies. Its server-only API address can be on a protected service
  network; the browser-visible base URL must be HTTPS outside loopback.
- Production self-service signup, reset and verification delivery are
  unavailable. An operator can provision a bidder account from an
  interactive terminal with the runtime environment:
  `uv run --locked python -m app.modules.provision_account --email <email> --name <name>`.
  The command does not overwrite or promote an existing account. Use an
  approved credential handoff. Do not treat this arrangement as ready for
  public signup. If a signing key is compromised, rotate it and separately
  revoke refresh sessions; changing the key alone affects access tokens.
- Start the Celery worker and **one** Beat process for the same environment:

  ```sh
  cd backend
  uv run --locked celery -A app.workers.celery_app:celery_app worker --loglevel=INFO
  # In a separate process, with a writable scheduler-state directory:
  uv run --locked celery -A app.workers.celery_app:celery_app beat \
    --loglevel=INFO --schedule=/path/to/writable/tenderpilot-beat
  ```

  Local equivalents are `make worker` and `make scheduler`, or the `worker`
  and `scheduler` Compose profiles. Drain workers with `SIGTERM`; the Compose
  worker has up to 11 minutes to stop. If a job fails, inspect job status and
  worker logs, then retry after fixing the dependency. Alert inserts and scan
  progression commit together, with a transaction advisory lock and dedup.
  Keep a persistent document volume private and shared for enabled document
  processing; `s3` is not implemented. Use
  `uv run --locked python -m app.modules.tender_documents worker`
  for the existing extraction and embedding-index polling worker when that
  workflow is enabled.
- Verify `/api/v1/health` and `/api/v1/ready` independently, with HTTP probe
  deadlines longer than the configured dependency deadlines. Also verify the
  schema revision, an HTTPS sign-in/out, Celery probe (broker → worker →
  result), and the `alerts.dispatched` event after scheduled delivery.
  `alerts.failed` reports an error class; alert dispatch events carry counts
  and duration, not tender or account data. Check queue depth, recent worker
  delivery and failed document/index jobs on the private service network.
  Temporary Gemini quota exhaustion must not change API readiness.

## ₹0 hosting options

Provider documentation reviewed 5 December 2026; recheck it and the
account's actual quotas before proposing a deployment. No cloud environment
was created or verified.

- [Vercel Hobby](https://vercel.com/docs/plans/hobby) is a frontend candidate
  if the competition use complies with its [personal or non-commercial terms](https://vercel.com/legal/terms).
  Its included fast data/origin transfer are 100/10 GB. Its
  [FastAPI Functions](https://vercel.com/docs/functions/limitations) have a
  300-second ceiling, not a persistent worker filesystem. [Hobby cron](https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing)
  is daily; [Daemons beta](https://vercel.com/docs/daemons/limits) allows
  420 GB-hours and 5 active CPU-hours monthly, insufficient for even one
  1-GiB daemon continuously for a month. The [queue-backed Celery integration](https://vercel.com/docs/frameworks/backend/celery)
  uses a different transport and is not the shipped runtime. Prefer
  `INGESTION_EXECUTION_MODE=serverless` with the repo `backend/vercel.json`
  cron instead of a permanent worker on Hobby.
- [Render free web](https://render.com/docs/free) can host a stateless
  FastAPI evaluation with managed TLS, but suspends after 15 minutes without
  inbound traffic, can take about a minute to resume, has an ephemeral
  filesystem and a 750-instance-hour workspace limit. Free workers and cron
  are not supported. Confirm its outbound, bandwidth and network limits
  before using it; do not assume private connectivity to other free services.
- [Neon Free](https://neon.com/docs/introduction/plans) lists 100 CU-hours,
  1 GB per-project storage, 5 GB public network transfer and a 5-minute
  scale-to-zero. Restore history is limited. Check [pooling](https://neon.com/docs/connect/connection-pooling),
  direct role limits and regional network behavior with the approved settings.
- [Upstash Free](https://upstash.com/docs/redis/overall/billing) lists 250 MB,
  500,000 commands, 10 GB bandwidth and one database; excess commands fail.
  It [only accepts DB 0](https://upstash.com/docs/redis/commands/connection/select),
  so the existing 0/1/2 Compose layout cannot be copied as-is. The Redis TCP
  endpoint needs verified TLS for the existing clients. Polling, TLS,
  supported operations and command budgets must be tested before using it
  for Celery. Neither the REST endpoint nor the free quota establishes full
  broker, results and cache compatibility.

For the complete walkthrough use the isolated Compose demo on an existing
machine. The HTTPS gateway can be published after approval with an issued
certificate, authenticated judge access, firewall controls and separate
secrets. A time-limited remote demo is not an always-on ₹0 cloud deployment
promise. Inject secrets through the platform's secret manager if choosing a
hosted topology; do not paste them into build args or deployment logs.
