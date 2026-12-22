# Working-tree review · Codex · 15 December 2026 · 744f9e8

[16 December follow-up](implementation-progress.md#optimization-handoff) · The prior open performance issue now has a [controlled case study](performance.md#controlled-dispatch-study). A [private pilot](evaluation/README.md) identified a second defect in quote support. Earlier measurements below remain historical.

This [audit](#baseline-audit) follow-up separates historical observations and the local release candidate. Parallel Codex implementation included bidder, demo and AI review. The coordinating pass rechecked the cross-module changes, CI and evidence. There was no independent human audit.

|Area|Finding, correction and proof|Residual risk|
|---|---|---|
|Backend · A2|Reproduced four public counts, corrected import semantics and added bounded [freshness](freshness.md). A full-suite failure exposed an assumption that every GeM fixture was old. A dedicated transaction now exercises private rows, partial jobs, stale, fresh and future observations.|A successful private slice cannot demonstrate public coverage. An abandoned job retains its recorded status with a new warning after one hour.|
|UI · A4–6|[Browser run](../../frontend/scripts/demo.mjs) exercised all three personas, two lots, unknown deadline, page modal, Escape, assessment, checklist retention, amendment, reset and reload. Chromium tested 360, 390, 768, 1024, 1440 and 1920 pixels in light and dark. Corrected a selector that also matched the Next.js route announcer. [Screenshots](demo/assets/) show actual local states.|Overflow assertions apply to the walkthrough. Other screens have targeted tests and historical captures. No formal accessibility certification.|
|AI · A3|[Scoring](evaluation/README.md) verifies label coverage, scope, version and page text. Seven extra citations have page support beyond the 56 required references. Four metric tests include recomputing the published report.|The extractive proxy and tiny corpus cannot establish real semantic accuracy.|
|Domain · A4–5|[Review](bidder.md) found cached positive recommendations could survive document changes. Recheck release revisions in batches. The first bypass broke the cold-cache test. The corrected version passes. Four mocked 360px outcomes and the service-backed owner test cover distinct boundaries.|Amendments need review and reconciliation. No automated waiver or arbitrary PDF semantic diff.|
|Infrastructure · A7–8|[Benchmark](performance.md) and migration runs used disposable databases. After Docker stopped responding, the interrupted fixture occupied the last available subnet. Only that test project was removed. Rehearsals passed after recovery.|Cold recommendation variance, alert query volume and one upstream PydanticAI Google transport deprecation remain.|
|Evidence · A1|[Ledger](codex-sessions.md) separates four observed thread configurations from earlier commits. The utility limits untracked paths to explicitly reviewed artifacts and rejects linked or sensitive inputs.|Earlier effort unavailable. No controlled switch experiment or remote CI result for this tree. Review binary assets manually.|
|Judge experience · A6, A9|Homepage entry, [tour](demo/judge-walkthrough.md), [recording](demo/assets/walkthrough.webm) and [study protocol](user-research/research-plan.md) are available locally.|A judge still needs the new frontend published or a local Node installation. External study pending.|

## Verification ledger

- Empty and populated migrations through 0020 passed, including downgrade and model drift checks. No migration added.
- Full isolated suite passed 240 tests, skipped three. The dedicated service-backed judge scenario passed separately with `make test-judge` (same underlying --judge script). The two remaining skips require explicit external AI authorization. The synthetic evaluation and generated import fixture both passed separately. Counts overlap other test runs.
- Node 24 npm ci and the production build with loopback API URL passed. Vitest initially passed 89 tests in 28 files. The audit rerun passed 92 in 29 files with three workers after six worker startup timeouts during concurrent load. Offline pytest passed 188 with 55 skipped. Ruff, mypy, ESLint, Prettier and TypeScript passed. See [reproduction](automation.md). The anonymous demo uses local state, no account layout and no backend dependency. Network assertions reject external, API and non-GET requests during interactions. The Playwright clock advances through the 15-minute reset. An overlapping measurement run exposed a fixed-port conflict. The runner now uses an ephemeral port and checks its own startup before testing. The serial rerun passed.
- [Performance data](benchmarks/results.json) covers 30 samples per repeated workload. Results are local and the summary retains unfavorable comparisons. [Remaining actions](submission-checklist.md#release-procedure) identify what cannot be concluded from these checks.

## Independent completion pass

[Phase results and gaps](#completion-audit) · [progress and reruns](implementation-progress.md). Rechecked provenance and public access, added missing admin history presentation, distinguished old running jobs from public row age, and strengthened the extractive scorer. The new [benchmark repeat](performance.md) reached 12,010.74 ms P95 for alert dispatch at 50k during variable host load. Inspect saved search pagination, preference lookups, repeated notification writes and recommendation queries under controlled load. The runner measures the combined operation and cannot attribute that time to any individual query. The [judge archive](submission-checklist.md#release-procedure) used a clean production build with the API intentionally unavailable during the isolated walkthrough.

## Baseline audit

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

### Existing controls to retain

FastAPI endpoints use operation-scoped async sessions. Catalog list bounds and indexes coexist with separate aggregate queries for distributions. Detail has fixed document and amendment reads. Private operations check current sessions and owner IDs, admin and cron have distinct guards. The same-origin cookie bridge limits forwarded routes. Sanitized error responses, rate limits and provider budgets need continuing regression tests. GeM checkpoints, acquisition leases, digest versions, reviewed releases, stale assessment fingerprints, scoped retrieval and in-app change deduplication already exist. See the [platform audit](../PLATFORM_AUDIT.md), [authentication](../architecture/authentication.md), [pipeline](../architecture/gem-document-pipeline.md) and [evaluation](evaluation.md). Local tests cannot establish remote execution, corpus completeness or buyer acceptance.

## Completion audit

Historical audit of 744f9e8. [16 December follow-up](implementation-progress.md#optimization-handoff) supersedes the release status and evaluation inventory. Preserve the original phase estimates as recorded.

**NOT READY for submission.** Baseline `744f9e8` plus unstaged and new files. The public code and hosted application do not contain this candidate. A new deployment is optional if the owner supplies a runnable release. See [owner checklist](submission-checklist.md), [release procedure](submission-checklist.md#release-procedure) and [independent score](final-scorecard.md).

### Independent checks

- Anonymous reads of [GitHub metadata](https://api.github.com/repos/chinmay97531/TenderPilot), [main](https://api.github.com/repos/chinmay97531/TenderPilot/commits/main) and file contents showed a public repository at 744f9e8 with AGENTS.md and the earlier Evidence Pack. The demo page was absent. [Actions](https://github.com/chinmay97531/TenderPilot/actions) showed frontend success at 744f9e8 and backend success at ea6013e. Neither covers local changes.
- [Hosted demo](https://tenderpilot-india.vercel.app/demo) returned 404. [Ready](https://tenderpilot-api-eight.vercel.app/api/v1/ready) returned 200. [Overview](https://tenderpilot-api-eight.vercel.app/api/v1/tenders/overview) returned 1,040 total and 283 upcoming deadlines without freshness. [Earlier same-day filter replay](freshness.md) separately counted active, published and closing. Private schedules and database timestamps cannot be inferred from those totals.
- Rechecked [configuration records](codex-sessions.md) by exact repository directory. Four threads, one observed model and effort. No retrospective assignment to commits. Retain [historical attribution](coding-agent-attribution.md).
- Reviewed the tracked diff, new source, tests, lockfile, aggregate JSON, video properties and sampled frames. The 1440×900 VP9 [recording](demo/recording-guide.md#original-recording) is 179.96 seconds and silent. Narration is separate. The older HTML and PDF pack and December 8 readiness report are archival.
- Verified extraction, displayed findings and citation linkage independently of the generic answer introduction. See [scoring limits](evaluation/README.md). No approved private manifest was present. Import fixtures do not count as real documents.
- The [judge kit](submission-checklist.md#release-procedure) built from a fresh extraction with Node 24, npm ci and a loopback API URL. Chromium exercised the production build, including synthetic account responses, mobile overflow checks, unexpected network requests and the timed reset. The service smoke is a separate run. No claim of full-stack browser coverage for private accounts.

### Requirements by phase

Estimated engineering completion is **89.4%** (1,610 points divided by 18 equal phases, rounded to one decimal). Percentages are review estimates in five-point steps. 100 means the requested deliverable was demonstrated within its stated scope. 90–95 means small verification or handoff gaps, 80–85 indicates material coverage limits and 50 marks a working framework missing its primary dataset. A dash means no additional gap identified in that category. The [rubric score](final-scorecard.md) uses separate organizer weights.

|Phase|Completion %|Verified|Partial|Missing|Implemented but untested here|External blocker|Owner participation|
|---|---:|---|---|---|---|---|---|
|0 Audit|100|[Baseline, severity and repro](#baseline-audit), Git and public reads|—|—|—|—|—|
|1 Evidence|80|[Four scoped records](codex-sessions.md), history and attribution|Historical prompts|Earlier configuration records|—|Unavailable records|Provide authentic exports if available|
|2 Model discipline|90|[Task matrix](model-selection.md), observed medium and capture checks|Recommendations only for other settings|Controlled comparisons|Actual switching|No alternate runs observed|Record future decisions at execution|
|3 Lifecycle|90|[Eight mappings](lifecycle-matrix.md), decisions and debug cases|Retrospective rationale|Confirmed middle labels|—|Workshop materials|Confirm terminology|
|4 Freshness|85|[Date semantics](freshness.md), public isolation, partial, stale and overdue jobs, admin history|Public snapshot separate from connector|Hosted proof|Scheduled run and publication|Source permission and private logs|Authorize and inspect schedule|
|5 Evaluation|50|[Five synthetic PDFs](evaluation/report.md), importer fixture, scoring negatives|Small extractive corpus|Reviewed real strata and provider results|Real importer on approved inputs|PDF rights, labels and budget|Supply permitted data and independent review|
|6 Can I Bid|90|[Reviewed rules and reasons](bidder.md), 52 decisions and four browser outcomes|Reviewed notices only|Representative real cases|Hosted private journey|Reviewed releases|Validate cases|
|7 First-time mode|90|[Eight choices and glossary](../../frontend/src/features/account/bidder-guide.test.tsx), reviewed filters|Displayed shortlist only|Novice observations|Full onboarding in hosted browser|Participants|Recruit with consent|
|8 Corrigenda|80|[Revision comparison](../../frontend/src/features/preparation/revision-comparison.tsx), task retention, stale checks and duplicate prevention|Reviewed changes only|Real amendment set|Every change class through browser and alerts|Reviewed amendments|Approve changes and check delivery|
|9 Judge demo|95|[Three personas](demo/judge-walkthrough.md), two lots, reset, isolation and clean kit|Fixed answers and exported assessments|Public candidate URL|Hosted route|Publication restriction|Publish release or host|
|10 UX|85|[Six widths, two themes](demo/assets/), Escape and focused component tests|Tour has widest coverage|Full private route matrix|Assistive technology and cross-browser flows|Device and account access for hosted checks|Check target devices|
|11 Performance|90|[Three scales and navigation](performance.md), sample counts and measured regressions|Serial local workload|Controlled capacity measurements|Hosted concurrency|Approved isolated load environment|Set capacity budget|
|12 Automation|95|[Local gates](automation.md), workflow paths, report and archive checks|CI definitions verified locally|Green candidate SHA|GitHub runner execution|No push|Inspect both workflows|
|13 Research preparation|100|[Consent, tasks, form and analysis templates](user-research/research-plan.md)|—|—|Study execution outside preparation|No outreach permitted|Conduct study if desired|
|14 README|95|[Setup, diagrams, screenshots and evidence](../../README.md), clean frontend build|Local candidate links|Immutable public revision|Clean full hosted install|Publication restriction|Test signed-out links|
|15 Video|100|[Timed take, storyboard and narration](demo/recording-guide.md), browser replay|—|—|Optional voiced edit|—|Review before release|
|16 Review|100|[Seven review areas](final-review.md), score and owner actions|—|—|—|—|—|
|17 Verification|95|[Verification ledger](final-review.md), disposable migrations, regressions and fresh build|Provider and real cases excluded|External result set|Live providers|Permissions and data|Authorize separate work if wanted|

## Follow-up assessment

Codex · 22 December 2026 IST · `8107186` plus local changes · [Execution ledger](execution.md) · [Score and deductions](final-scorecard.md#follow-up-score)

**Priority order.** Close the gap between simulated and real decisions, prevent unsupported assurances, and make the strongest evidence directly inspectable. Then check query counts, cache validity, release packaging and reproducible model use. [Progress](implementation-progress.md#judge-follow-up--22-december-2026-ist--codex--8107186-plus-changes) tracks remaining work.

### Public comparison

These are public README observations on 22 December. They describe each project's own claims. No competitor code ran locally and no relative placing is inferred.

|Project|Public evidence|TenderPilot response and remaining gap|
|---|---|---|
|[Mandi Pulse](https://github.com/deepakkmeena9414/mandi-pulse)|Offline comparisons, freshness workflow and per-session settings|[Ledger](execution.md) and first-review regression. Less historical effort evidence and no new hosted freshness check.|
|[QA Pitstop](https://github.com/AyushmaanSingh21/QA-Pitstop)|Repeat confirmation of browser failures|[Archive checks](../../frontend/scripts/archive.mjs) exercise actual downloads and transitions. Manual screen-reader checks remain open.|
|[SlipSplit](https://github.com/Techfrontiers/slipsplit)|Anonymous local OCR, deterministic arithmetic and export|[Archive](../../frontend/src/features/real/engine.ts) separates fees from deposits and exports local PDFs. Scanned document extraction remains limited.|
|[RowRecall](https://github.com/KRISHNA-KHARAT/RowRecall)|No-install example with contrasting outcomes|Profile changes show why the result changes. The source kit still needs Node and npm.|
|[IncidentForge](https://github.com/DeepakWagle/incidentforge-public)|Tracebacks linked to an approved source revision|[Hash-bound documents](evaluation/field-sources.json) and revision-pinned evidence links. External issuer files can still change.|

### Reproduction and boundaries

- `make verify` passed after limiting concurrent jsdom workers to three. A summary lookup timed out on the first run, then passed alone and in the full suite with identical assertions. Backend unit run 198 passed and 57 skipped. Docker integration run 252 passed and three skipped, plus a PydanticAI Google client deprecation warning. These runs overlap. Empty and populated migration checks, the service-backed judge flow, synthetic and import fixtures passed. Frontend tests passed 110/110.
- `make test-browsers` exercises the anonymous routes at 390 and 1440 pixels across Chromium, Firefox and WebKit plus existing sample flows. A rerun caught 1.05:1 contrast on Reset demo in Firefox as the theme switched. Reduced motion now disables transitions, with a new browser assertion. The 90 automated scans still flag manual contrast checks. No screen reader was tested. The standard Chromium run separately covers 12 viewport/theme combinations and expiry.
- `make field-evaluate` after [preparing the data](evaluation/README.md#reproduce-the-field-sample) measures actual file processing with offline providers. `make model-probe` exercises regression fixtures. Unreviewed references, related templates and OCR gaps preclude a real accuracy score.
- `make benchmark` validates SQL budgets in disposable infrastructure. [Catalog measurements](performance.md#catalog-and-cache-follow-up) show seven to four queries per overview and mixed tail latency. Cached listing IDs recheck newly published reviews. New matching tenders outside the cached page can still wait for expiry. The load is serial, with no hosted concurrency claim.
- `make judge-kit` packages the frontend. A local clean extraction passed `npm ci`, type checking and a production build. Other application routes require the backend. The public gateway and production services were unchanged.
- [The official brief](https://www.geeksforgeeks.org/build-with-codex-access-code) sets a one-month workshop-relative window. The workshop date and whether the owner submitted an earlier SHA are unknown. Treat this as a local follow-up until the organizer confirms eligibility. The [deployment guide](../architecture/production-deployment.md) is conditional. The kit adds no hosting or inference costs. A production quote requires traffic, storage, database, cache, worker and provider choices. [Cost scenarios](model-evaluation.md#08--cost-at-scale) cover inference and indexing only.
