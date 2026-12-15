# Pre-change audit · Codex · 15 December 2026 IST

Clean 744f9e8, 20 migrations through 0020, separate frontend and backend CI, five ADRs, historical HTML/PDF and screenshots. Read-only hosted GET / returned 200 and /api/v1/tenders/overview returned 1,040 notices (316 bids and 724 reverse auctions), 283 upcoming deadlines. No private job records, deployment flags or execution logs supplied. No P0 failure observed. Status here describes the baseline. Follow [progress](implementation-progress.md) for dispositions.

|ID|Severity|Observed issue and files|Criterion|Correction and verification|Initial status|
|---|---|---|---|---|---|
|A1|P1|docs/competition/evidence-pack.md confuses Node and Next versions and lacks per-task effort proof|Model, capability|Check lockfile and project records, capture future metadata safely|Open|
|A2|P1|backend/vercel.json schedules daily but repositories/tenders.py overview lacks sync chronology|Craft|Separate observed data from job completion and verify public scope on fixtures|Open|
|A3|P1|backend/tests/phase15_corpus.py synthetic results cannot validate real answers|Craft|Add hash-bound importer and metric checks, retain failures|Open|
|A4|P1|frontend/src/features/account/eligibility-panel.tsx requires knowledge of review states|Originality|Explain gaps and actions, test missing evidence|Open|
|A5|P2|features/account/onboarding.tsx and preparation/workspace.tsx leave beginner and amendment interpretation to bidder|Originality|Show explicit evidence and changed obligations, exercise version transitions|Open|
|A6|P1|docs/judge-demo.md requires HTTPS setup and credentials|Lifecycle|Add isolated walkthrough, keyboard and mobile regression checks|Open|
|A7|P2|.github/workflows and scripts/test-integration.sh omit judge path and populated migration gate in CI|Capability|Wire repeatable commands, check failures propagate|Open|
|A8|P2|docs/architecture/production-performance.md older corpus, uncertain cold start cost|Craft|Run isolated benchmark and retain conditions|Open|
|A9|P2|README.md mixes dated deployment reports and current instructions, lacks usability evidence|Lifecycle|Label snapshots, test links, collect consent before research|Open|

## Existing controls to retain

FastAPI endpoints use operation-scoped async sessions. Catalog list bounds and indexes coexist with separate aggregate queries for distributions. Detail has fixed document and amendment reads. Private operations check current sessions and owner IDs, admin and cron have distinct guards. The same-origin cookie bridge limits forwarded routes. Sanitized error responses, rate limits and provider budgets need continuing regression tests. GeM checkpoints, acquisition leases, digest versions, reviewed releases, stale assessment fingerprints, scoped retrieval and in-app change deduplication already exist. See the [platform audit](../PLATFORM_AUDIT.md), [authentication](../architecture/authentication.md), [pipeline](../architecture/gem-document-pipeline.md) and [evaluation](evaluation.md). Local tests cannot establish remote execution, corpus completeness or buyer acceptance.
