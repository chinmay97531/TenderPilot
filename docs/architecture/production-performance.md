# Production-path performance baseline

This is a synthetic local baseline, not a hosted capacity test or a latency
commitment. Use it to compare changes to the same workload or to choose what to
measure on the deployed stack.

## Reproduce

Run from the repository root using Docker Compose and local images. The runner
uses the application source and migrations in the current worktree, mounted
read-only into a Python 3.12 backend runtime image. Set `BENCHMARK_BACKEND_IMAGE`
to a local TenderPilot image with the current dependencies for the in-container
application harness. The default image was sufficient for migrations and
query-only retrieval but lacked the Google SDK imported by the application.
The Compose file will not pull images.

Use a unique Compose project for each catalog scale (and a separate one for
retrieval). This stack has no published ports or external network. PostgreSQL,
Valkey, and the runner share only the disposable PostgreSQL container's loopback
namespace. PostgreSQL and Valkey store data on size-limited tmpfs; no application
volumes, secret environment files, hosted services or credentials are mounted.
JWT and preview bearer keys are generated in process. There is no GeM ingestion,
Gemini traffic, or cloud storage.

```sh
project=tenderpilot-perf-$(date +%s)
compose_file=backend/benchmarks/compose.yml
docker compose -p "$project" -f "$compose_file" up -d --wait postgres valkey
docker compose -p "$project" -f "$compose_file" run --rm runner alembic upgrade head
docker compose -p "$project" -f "$compose_file" run --rm runner \
  python -m app.modules.benchmark_production --tenders 1000 --samples 30
docker compose -p "$project" -f "$compose_file" down
```

Repeat with a fresh project for `--tenders 10000`. The harness hard-codes
loopback destinations, validates the PostgreSQL database name, role and cluster
marker before writing, and refuses an already populated database or an overlapping
run. It does not erase existing data. The runner leaves its fixtures in the
disposable stack, so recreate the stack when rerunning the same workload.

With the project's Python virtual environment already installed, use the host
runner overlay instead. It publishes only the fixture ports on `127.0.0.1`;
do not use it to start the `runner` service except for migrations. Run in a
fresh project with those two ports free:

```sh
project=tenderpilot-perf-host-$(date +%s)
compose_file=backend/benchmarks/compose.yml
host_overlay=backend/benchmarks/compose.host.yml
docker compose -p "$project" -f "$compose_file" -f "$host_overlay" up -d --wait postgres valkey
docker compose -p "$project" -f "$compose_file" -f "$host_overlay" run --rm runner alembic upgrade head
(cd backend && env -i .venv/bin/python -m app.modules.benchmark_production --tenders 1000 --samples 30)
docker compose -p "$project" -f "$compose_file" -f "$host_overlay" down
```

Run the existing, lower-level retrieval benchmark in another fresh migrated
project:

```sh
docker compose -p "$project" -f "$compose_file" run --rm \
  -e DATABASE_QUERY_TIMEOUT_SECONDS=120 runner \
  python -m app.modules.benchmark_retrieval \
  --chunks 1000 10000 100000 --samples 30 --concurrency 1
```

## Workloads and interpretation

- Catalog: one synthetic public catalogue with 1,000 or 10,000 rows, three
  categories and states, mixed statuses and values; roughly 92% of rows are
  public. Three first-page reads cover the default listing, active Delhi tenders
  under ₹450,000, and active full-text matches for `water pumps`. All return the
  normal exact count.
- Account and alerts: 12 profiles and enabled saved searches, 175 saved tenders
  and watches across accounts (120 on the tested owner), and 200 initial inbox
  notices (100 unread on the owner). Recommendations cover verified Valkey misses
  and hits; “cold” does not reset PostgreSQL buffers or the connection pool.
  Saved views cover default and relevance sorts; inbox covers the first page and
  unread count separately.
- Evidence paths: public read of a persisted four-rule assessment; preview read
  of a persisted private one-rule assessment; preview dashboard of its existing
  preparation workspace; five hybrid search hits from a single indexed synthetic
  notice with 100 chunks and 64-dimensional mock embeddings. Preview endpoints
  were exercised through their real local-only bearer guard and this does not
  imply public or production exposure. PDF I/O, extraction, writes to account
  workspaces, and external model latency are excluded.
- Dispatch: service calls use the actual default batch, an advisory transaction
  lock, and the seeded database. The first dispatch is one sample from fresh
  alert state. Later dispatches use the committed cursor/deduplication state at a
  fixed logical time; they can create new notifications as saved-search pages and
  watches advance. This is not a Celery scheduling or worker concurrency test.
- Timings are sequential in-process ASGI calls (including middleware, JWT/owner
  SQL and JSON serialization/parsing where applicable) or the real dispatch
  service with transaction commit. No reverse proxy, real user/browser network,
  or pool contention. One unreported warmup per request workload, then nearest
  rank p50/p95. SQL counts are SQLAlchemy cursor executions, not a count of
  commits, pool pre-pings, Valkey commands or bind rows in batch execution.
- Catalog fixture statistics are refreshed with `ANALYZE`. JSON output includes
  up to two representative read-only `EXPLAIN (ANALYZE, BUFFERS)` plans per
  workload, selected by cursor duration among distinct read-only statements of
  the first measured sample; plans run outside the timed interval. The
  query-only retrieval CLI emits one full plan for each mode and chunk
  scale; its two tenders share a corpus with exactly 10% of chunks belonging
  to the requested tender. Its seeded clauses/embeddings are intentionally
  repetitive, and it does not explicitly `ANALYZE` after seeding.
- Memory figures distinguish Python runner process peak RSS and PostgreSQL
  database size from whole-stack peak memory. A single `docker stats` reading
  is only an instantaneous snapshot, not a high-water mark.

## Measured application workloads

December 5, 2026: worktree based on `6ae2c74`, with Phase 12 alert cursor
migration `0014_alert_scan_progress`; Python 3.12.9 on macOS arm64, PostgreSQL
17.12 and Valkey 8.1.12 in the dedicated Docker Desktop loopback stack. The host
was busy and low on free disk during these runs. Use the SQL counts and plan
shapes to spot workload growth; do not infer a production latency budget from
these wall-clock tails.

| Workload | 1k p50 ms | 1k p95 ms | 1k SQL | 10k p50 ms | 10k p95 ms | 10k SQL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Catalog listing | 16.30 | 34.33 | 2 | 23.40 | 45.23 | 2 |
| Catalog filters | 21.51 | 78.57 | 2 | 36.72 | 310.43 | 2 |
| Catalog full-text | 26.47 | 78.22 | 2 | 30.03 | 46.55 | 2 |
| Recommendations, Valkey miss | 165.08 | 339.78 | 15 | 102.71 | 260.27 | 15 |
| Recommendations, Valkey hit | 31.60 | 840.43 | 5 | 18.75 | 53.18 | 5 |
| Saved list, default | 234.11 | 1,359.84 | 12 | 44.56 | 295.34 | 12 |
| Saved list, relevance | 147.58 | 316.44 | 12 | 57.22 | 220.91 | 12 |
| Inbox list | 16.34 | 88.20 | 2 | 7.20 | 11.02 | 2 |
| Inbox unread count | 18.96 | 75.36 | 2 | 5.47 | 6.66 | 2 |
| Public eligibility read | 38.67 | 105.12 | 9 | 11.84 | 16.21 | 9 |
| Preview eligibility read | 32.80 | 410.68 | 8 | 12.37 | 20.83 | 8 |
| Preview preparation dashboard | 40.80 | 535.86 | 9 | 13.29 | 22.38 | 9 |
| Preview hybrid search | 34.79 | 214.62 | 2 | 11.98 | 27.57 | 2 |
| Subsequent alert dispatch | 4,141.63 | 9,639.44 | 741–844 | 1,012.37 | 2,328.75 | 375–382 |

Each application row includes 30 samples except the first alert dispatch,
which is a single sample at each scale: **4,735.54 ms** / 843 SQL / 324
notifications at 1k, and **1,783.66 ms** / 379 SQL / 320 notifications at
10k. Subsequent dispatches created 0–258 notifications per tick at 1k and
240–261 at 10k. Seeded database size was 11.41 MiB at 1k and 23.42 MiB at
10k. Python runner peak RSS was 134.45 MiB at 1k and 166.56 MiB at 10k.
An instantaneous reading during the earlier 1k request workloads was
95.5 MiB for PostgreSQL and 9.5 MiB for Valkey. The quieter 10k host pass
produced lower wall-clock tails for several account paths; treat both
passes as observations, not a capacity guarantee.

At 1k, the default page used `ix_tenders_closing_id` and returned 20 rows
without a catalog sort; the total counted 924 visible tenders with a sequential
scan. The representative filter and broad keyword queries also chose
sequential scans; their catalog scan nodes produced 123 and 149 matching rows,
respectively. The inbox page used `ix_notifications_user_created`. Cached
recommendations still revalidate against PostgreSQL; one plan loaded the 10
cached tender IDs using a bitmap scan on `pk_tenders`.
At this scale the preview hybrid query itself took 1.880 ms in its one
representative plan (34 shared buffer hits). The preview route additionally
loaded the tender once, which accounts for the second SQL statement.

The clearest optimization target remains dispatch. At 10k the first tick
still spent most of its time in application SQL around saved-search matches
and watches (379 cursor calls for 320 notifications), while the default
catalog page continued to use `ix_tenders_closing_id` and the exact total
still scanned 9,231 visible rows. Broad filters and keyword queries also
remained sequential scans (1,170 and 1,490 matching rows in the measured
plans). No index change was justified from these measured plans alone;
rerun after any dispatch or catalog change before claiming an improvement.

## Measured query-only retrieval

December 5, 2026, Docker Desktop Linux arm64 (8 VM CPUs and 5.79 GiB configured
memory), existing pgvector 0.8.7/PostgreSQL 17 image. Each row is 30 sequential
requests after one warmup, with one application SQL execution per request.

| Corpus / target chunks | Mode | p50 ms | p95 ms | EXPLAIN execution ms |
| --- | --- | ---: | ---: | ---: |
| 1,000 / 100 | Keyword | 7.98 | 21.34 | 5.938 |
| 1,000 / 100 | Semantic | 20.32 | 52.50 | 14.355 |
| 1,000 / 100 | Hybrid | 23.83 | 47.53 | 4.786 |
| 10,000 / 1,000 | Keyword | 16.32 | 50.40 | 5.037 |
| 10,000 / 1,000 | Semantic | 8.12 | 18.85 | 6.032 |
| 10,000 / 1,000 | Hybrid | 24.13 | 59.89 | 26.013 |

Both hybrid plans used nested loops and returned five rows; the root had 335
shared buffer hits at 1k corpus size and 5,120 at 10k, with no reads. These are
single plan executions, not a server-side percentile. Redo on a quieter
environment before concluding that the smaller semantic workload is slower.
The 100,000-chunk corpus did **not** produce samples: two attempts with client
statement timeouts of 10s and 120s both timed out in the synthetic
`document_chunks` insert. This is a fixture-seeding limit in this run, not a
measured retrieval latency. Host free space fell from 3.4 GiB to under 200 MiB
during parallel work; no unrelated Docker resources were removed.
