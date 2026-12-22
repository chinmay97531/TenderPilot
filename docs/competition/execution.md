# Codex execution ledger

22 December 2026 IST · Local changes based on `8107186` · [Machine record](execution.json)

Owner requested a separate feature branch, independent review, a real-document walkthrough and reproducible no-cost tests. No staging, publishing, deployment or external inference. Ship here means local packaging. Timestamps mark ledger capture, not inferred event times. No workshop date or submission receipt was available.

Specialists inherited the active Codex session to keep repository context. Exact parent identifier, effort and token usage were unavailable. The four new controlled trials used fresh contexts and explicit model and effort overrides recorded separately.

|Stage|Specialist and task|Outcome|
|---|---|---|
|TP22-1 · Understand|Architecture · Inspect route isolation, cache ownership and packaging.|Found a first-review cache gap and a tracked-file packaging constraint.|
|TP22-2 · Plan|Procurement · Check the actual fee, minimums and deadlines.|Two historical contracts and one verified extension. All 15 tests passed.|
|TP22-3 · Build|UI and performance · Build the dashboard and archive. Batch catalog facets and recheck first reviews.|Self-contained local routes. Seven overview queries fell to four.|
|TP22-4 · Test|QA and evaluation · Replay assistant failures and compare citations on public documents.|110 frontend tests, 252 integration passes. Six anonymous browser combinations and 90 automated scans.|
|TP22-5 · Review|Independent review · Challenge claims, personal waiver handling and CI coverage.|Added negative waiver tests, first-review regression and both CI browser modes.|
|TP22-6 · Document|Evidence · Separate historical records, additional trials and provisional data.|Four one-pass solutions, 32 task gates. No API calls.|
|TP22-7 · Ship|Local release · Build a clean frontend-only kit.|Clean ZIP extraction installed, type-checked, built and passed the Chromium tour.|
|TP22-8 · Automate|CI · Enforce source consistency and SQL budgets.|Offline tests and snapshots run locally. CI is configured only.|

## Controlled follow-up

Luna and Sol were selected to extend the 17 December pilot with the same models at two effort levels. The launch selector offered nine model IDs. Low and high were supported by both trial models. Each received the same eight tasks in a fresh directory, with one implementation pass and no access to the scoring tests under the trial instructions. I read every submission before running it. Bars represent roughly three seconds per block.

|Model|Effort|Gates|Command span|Elapsed seconds|
|---|---|---|---|---|
|`gpt-6-luna`|low|8/8|▰▰▰▰▰▰▰|21|
|`gpt-6.2-sol`|high|8/8|▰▰▰▰▰▰▰▰▰▰▰▰▰▰|41|
|`gpt-6-luna`|high|8/8|▰▰▰▰▰▰▰▰▰▰|30|
|`gpt-6.2-sol`|low|8/8|▰▰▰▰▰|15|

Low was sufficient on the sampled tasks, including a small API handler and an HTML renderer. The architectural choices were constrained. No gate failures, retries, unrelated edits or human corrections were observed. Concurrent work, one run per setting and unblinded review preclude a ranking. No token or cost inference. The two earlier documentation and SQL exercises remain distinct.

[Prompt and checks](../../scripts/competition/transfer.py) · [Raw outcomes](evaluation/replay.json) · [Reproduction](model-exercises.md)

## Verification and decisions

**Understand** · [proxy.ts](../../frontend/src/proxy.ts) · [release.py](../../scripts/competition/release.py)

The original authenticated gateway stays locked. Anonymous routes use the frontend-only path. Linked and unrelated untracked files stay excluded.

`git status --short` · `git log --oneline` · `git diff`

**Plan** · [engine.ts](../../frontend/src/features/real/engine.ts) · [engine.test.ts](../../frontend/src/features/real/engine.test.ts)

A fee concession does not establish deposit relief. We left the second publication date unknown. The issuer decides technical qualification.

`git ls-files` · `cd frontend && npx vitest run src/features/real/engine.test.ts`

**Build** · [page.tsx](../../frontend/src/app/judges/page.tsx) · [archive-review.tsx](../../frontend/src/features/real/archive-review.tsx) · [report.ts](../../frontend/src/features/real/report.ts) · [tenders.py](../../backend/app/repositories/tenders.py) · [recommendations.py](../../backend/app/eligibility/recommendations.py) · [catalog-study.json](../../docs/competition/benchmarks/catalog-study.json)

Rejected a new public API dependency. Snapshot checks detect stale data. The initial 50k P95 rose despite lower median latency. An interrupted repeat was excluded.

`python3 scripts/competition/dashboard.py --check` · `make benchmark`

**Test** · [evidence.py](../../backend/app/assistant/evidence.py) · [competition_evaluation.py](../../backend/tests/competition_evaluation.py) · [archive.mjs](../../frontend/scripts/archive.mjs) · [field-study.json](../../docs/competition/evaluation/field-study.json) · [globals.css](../../frontend/src/app/globals.css) · [demo.mjs](../../frontend/scripts/demo.mjs)

Field acquisition stalled during delegation. The parent completed collection and evaluation. 24 scans need OCR. The answer labels remain drafts. A frontend timeout passed alone, then in a bounded full suite. Firefox reported transient 1.05:1 contrast on Reset demo when themes changed. Reduced motion now disables transitions. A browser assertion covers the control.

`make verify` · `make test-browsers` · `make model-probe` · `sh scripts/test-integration.sh -q tests/competition_evaluation.py::test_field_sample`

**Review** · [test_evaluation_metrics.py](../../backend/tests/test_evaluation_metrics.py) · [test_phase12_worker_data.py](../../backend/tests/test_phase12_worker_data.py) · [frontend.yml](../../.github/workflows/frontend.yml)

Rejected broad negative exemption matching. Reinstated the basic Chromium timer and viewport tests alongside the extended suite. Unseen new ranking candidates may still wait for cache expiry.

`git diff` · `make test-integration`

**Document** · [model-exercises.md](../../docs/competition/model-exercises.md) · [replay.json](../../docs/competition/evaluation/replay.json) · [transfer.py](../../scripts/competition/transfer.py) · [README.md](../../README.md)

The first three tasks remain in the original study. No claims about hidden reasoning or a speed winner.

`python3 scripts/competition/transfer.py score d22a` · `python3 scripts/competition/check.py`

**Ship** · [release.py](../../scripts/competition/release.py) · [package-lock.json](../../frontend/package-lock.json) · [submission-checklist.md](../../docs/competition/submission-checklist.md)

The owner requested local work only. The hosted release has not been verified against this branch.

`make judge-kit` · `npm ci --offline --no-audit` · `npm run typecheck` · `npm run build` · `npm run test:e2e`

**Automate** · [Makefile](../../Makefile) · [backend.yml](../../.github/workflows/backend.yml) · [frontend.yml](../../.github/workflows/frontend.yml) · [performance.py](../../scripts/competition/performance.py) · [dashboard.py](../../scripts/competition/dashboard.py) · [execution.py](../../scripts/competition/execution.py) · [check.py](../../scripts/competition/check.py)

The full benchmark is manual in CI to limit runner use. No public workflows or paid calls were started.

`make competition-check` · `make model-eval-offline`
