# Neon migration and recovery runbook

This is a release procedure, not authorization to access or change Neon. Run
the disposable local rehearsal first:

```sh
./scripts/test-integration.sh --migrations
```

The rehearsal covers an empty database, populated Phase 10→11→12, schema
drift, Phase 12 rollback to `0013_alerts`, the destructive Phase 11 rollback
to `0012_bid_preparation`, and re-upgrade. Use `alembic heads` to confirm the
release checkout before touching a hosted database.

## Before the maintenance window

1. Obtain approval for the specific Neon project, branch, environment and
   change window. Confirm the plan's storage, transfer, compute and restore
   limits. Confirm the PostgreSQL major version and pgvector support against
   the exact target. Verify that the runtime role can read/write its
   application schema but cannot create extensions or apply DDL. Keep the
   migration credential out of web/worker containers.
2. Take a Neon snapshot or other approved restore point and export an
   encrypted logical backup with `pg_dump --format=custom` over a verified
   direct connection. Use a recent matching PostgreSQL client and supply
   credentials through the operator's secret mechanism, not arguments or
   shell history. Check `pg_restore --list` and rehearse a restore on a
   separately approved branch. Database backup does not include document
   files or Valkey; back up document bytes/version mappings separately.
3. Use the pooled URL for runtime only after verifying asyncpg prepared
   statements, concurrent transactions, connection limits and cold-start
   timings. Cap the total pool size plus overflow across all processes.
   The migration runner must use the direct endpoint and verified TLS;
   never use the pooled URL for Alembic.
4. On an approved branch, time the DDL and watch backfill and observe locks.
   Schedule downtime if needed. Quiesce writes and stop Beat and workers
   (let tasks finish). Stop or put the API into maintenance. Preserve old
   image references and deployment config.

## Apply and verify

From `backend/`, inject `APP_ENV=production`, `MIGRATION_DATABASE_URL` and
`DATABASE_SSL_MODE=verify-full` into the Alembic process. Do not copy secret
values into the run log. Verify the destination and current revision on the
direct connection:

```sh
uv run --locked alembic heads
uv run --locked alembic current
# On the approved target only, after reviewing the current and target revisions:
uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked alembic check
```

Also verify `SELECT current_database(), current_user` and
`SELECT extversion FROM pg_extension WHERE extname = 'vector'` through the
operator's database client. Compare counts and representative IDs for
tenders, saves, assessments, preparation and notifications. Confirm that
legacy saves got watches at the current deadline/corrigendum baseline, and
that existing watches did not reset.

Start the API with the runtime role; verify `/api/v1/health`, `/api/v1/ready`,
public search, and a production-origin login and logout with an approved test
account. Verify private routes stay disabled. Verify the worker probe goes
through broker and results; start one Beat and confirm a scheduled dispatch
completed. Compare cold/warm readiness to the documented timeouts and
observe backlogs before restoring traffic.

## Rollback

Stop writes, Beat and workers again. Prefer rolling back the application to a
compatible image without changing schema, after checking compatibility. If
schema reversal is required, back up the pre-rollback state first and run
`alembic downgrade 0013_alerts` only with approval and the matching Phase 11
application. This drops scan cursors and search page progress but preserves
Phase 11 account data and the watch backfill. Downgrading farther to
`0012_bid_preparation` drops Phase 11 searches, preferences, notifications
and watches; a later re-upgrade does not recover them. For lost data or an
uncertain state, restore the verified backup to a separate branch, inspect
it, and switch the application only after approval. Reconcile writes made
since the snapshot according to the agreed recovery point.
