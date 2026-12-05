# Judge release verification

Phase 12 recorded a successful local HTTPS loopback test with a disposable
Python gateway. The official nginx configuration remained outstanding at
that point. The Python overlay lives in ignored local verification storage.
A clean checkout requires the official Compose recipe. [Phase 12 record](../architecture/production-readiness.md)
· [Judge demo runbook](../judge-demo.md)

Phase 13 used a tracked source snapshot of `ebf314c`, isolated Compose project
names and generated local TLS credentials. The official `nginx:1.28.3-alpine`
arm64 image resolved in the local image store intermittently. Both application
images built successfully using the release Dockerfiles. PostgreSQL and
Valkey started and passed their Compose health checks.

Two harness issues were diagnosed. Extracting the snapshot under a restrictive
umask removed file readability needed by the backend's unprivileged user.
Preserving tracked archive modes fixed Alembic's configuration discovery.
Reusing a database volume with new credentials failed authentication because
its original password was still in effect. Use a fresh project name for a new
set of credentials, and keep credentials stable when resuming a prior stack.

## Clean snapshot result

The final rehearsal passed using the actual release Compose file, the pinned
nginx image and a fresh demo database. There was no gateway substitution.

| Step | Observed result |
| --- | --- |
| Setup and build | Tracked archive of `ebf314c`, Compose validation with the jobs profile, backend build and production frontend build passed. |
| Data and migration | PostgreSQL and Valkey became healthy. Alembic upgraded to head and both seed invocations succeeded. |
| Services | FastAPI reached container readiness. Next.js and nginx served the catalog. The Celery worker reported ready and Beat reported startup. |
| HTTPS and gateway | The client verified the local certificate and hostname. nginx rejected the unauthenticated request with HTTP 401 and served the authenticated synthetic catalog with HTTP 200. |
| Accounts | Both fictional bidders signed in through nginx and Next.js. The saved tender appeared only for the seeded owner. |
| Corrigendum | Two advance invocations succeeded. The authenticated owner could retrieve the synthetic corrigendum notification. |
| Shutdown | Compose stopped the rehearsal services. A subsequent project-scoped Docker query showed no running containers. |

The HTTP probe exercised the release with trusted local TLS. Phase 12 is the
source for the earlier browser walkthrough and Beat message dispatch over a
real broker. Phase 13 verified worker and Beat startup. It did not repeat
those full runs, contact live AI or GeM, or deploy the stack to a public host.
