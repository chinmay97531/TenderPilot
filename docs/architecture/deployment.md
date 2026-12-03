# Deployment options

The API, frontend, and worker have independent process entry points. The API
and worker share the Python image. Both application Dockerfiles use a
multi-stage build and a non-root runtime.

| Component | Candidate hosting | Configuration |
| --- | --- | --- |
| Frontend | Vercel or AWS container hosting | Set the project root to `frontend/` on Vercel, or run the standalone image on ECS or EC2. Set the public API URL at build time, configure `API_INTERNAL_BASE_URL` when a private API address is available, and include the frontend origin in the API CORS allowlist. |
| API | AWS EC2 or ECS | Run the backend image and use `/api/v1/health` for process liveness and `/api/v1/ready` for dependency readiness. Inject service URLs and place the API network close to its dependencies. |
| Stateless API option | Vercel Functions | Supply an entrypoint exporting `app = create_app()` in the backend project. Validate function lifecycle, connection limits, network reachability, and request duration before selecting it. |
| Worker | AWS EC2 or ECS | Deploy the Celery command as a separate long-running process. Use a broker and result endpoint reachable by both workers and producers. |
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
