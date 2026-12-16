# Catalog investigation · Codex · 15 December 2026 IST · 744f9e8

Read-only [public endpoint](https://tenderpilot-api-eight.vercel.app/api/v1/tenders/overview) and three GETs under /api/v1/tenders with page_size=1 reproduced all four user observations.

|Filter|Observed|Meaning|
|---|---:|---|
|overview|1040|316 bids plus 724 reverse auctions|
|status=active|283|Source status and current deadline|
|published_from=2026-12-09&published_to=2026-12-15&sort=recent|0|Actual publication dates only|
|status=active&closing_from=2026-12-15&closing_to=2026-12-21|229|Seven inclusive India calendar days|

[SQL projection](../../backend/app/repositories/tenders.py) puts GeM start days in starts_on and leaves published_on empty. A catalog of these rows always yields zero for publication filters. This explains why that metric cannot diagnose a scheduler outage. The [dashboard](../../frontend/src/features/tenders/pulse.ts) now uses imported_from, imported_to and sort=imported on created_at. This is first storage, potentially before public release. It includes older notices and excludes updates. Publication filters remain available separately. Deadline comparison uses an exclusive midnight end in Asia/Kolkata. The frontend coalesces reads per render and requests uncached responses. Reload to refresh an open page.

## Reading the signals

GET /api/v1/tenders/overview adds freshness for up to ten largest visible sources. Counts and observation bounds refer to visible notices. The most recent completed linked document timestamp excludes private tenders. Source job times and outcomes describe listing work, including private imports. A partial job has record failures. A job still marked running after an hour sets `attempt_overdue` without guessing whether it failed. This operational warning is independent of catalog age. The public `latest_public_sync` is the maximum visible row sync timestamp, distinct from observation time and source job completion. Admins can expand Recent GeM listing jobs for counts and partial failures. A missing observation, one older than 36 hours or a timestamp over five minutes ahead triggers a warning. The threshold allows a half-day margin on a daily schedule. Older rows may remain stale even after a recent observation. No full coverage guarantee. No raw errors, documents or job IDs exposed. Admin GET /api/v1/admin/ingestion/status includes ten recent listing summaries and existing queue, lease, pause and budget diagnostics.

## Operator verification still needed

1. Check authorized schedule invocations against [vercel.json](../../backend/vercel.json) at 02:00 UTC and inspect the protected status endpoint. Check cron authentication, execution mode, daily allowance, request spacing, source pauses and the runtime budget under the 300-second limit. Never copy keys into the report.
2. Verify the current listing checkpoint and time of the last public snapshot. [Connector ingestion](../../backend/app/services/source_ingestion.py) can insert private records. Only publish through approved public ingestion. A source job alone does not imply new public rows.
3. Compare listing outcomes, failed rows, pending acquisitions and extraction times. Head scan and active backfill have distinct cursors. Advisory locks and expiring serverless leases limit overlap. Unique source IDs and document hashes suppress duplicates. Retryable PDF failures now add up to 25% jitter to capped exponential delays while honoring later Retry-After deadlines. Recheck changed files and review amendments before relying on a bid.
4. Follow [operator configuration](../architecture/gem-document-pipeline.md). Deploy backend before frontend. No production flags, execution logs or private timestamps were inspected. No external fetch or deployment performed.

### Read-only follow-up · Codex · 16 December 2026 · 8c66fc4 plus local changes

The hosted overview exposed 1,040 notices and a stale GeM source. The latest source observation was 7 December at 22:50 UTC. The most recent listing job was marked failed. This warrants operator investigation of the private status and schedule. These fields alone cannot identify the cause. No manual ingestion, GeM network request or production write was attempted.
