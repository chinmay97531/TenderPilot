# Reproduction and automation

Use Python 3.12, uv, Node 24, npm, Docker Compose and Make. Run from the repository root after [setup](../../README.md#run-locally). Install the matching Chromium shell once with `(cd frontend && npx playwright install chromium --only-shell)`. CI uses npm ci. No production credentials required.

|Command|What it verifies|
|---|---|
|make competition-check|Offline local Markdown paths and headings, selected publication risks, demo export consistency, evaluation snapshot recomputation|
|make test-migrations|Empty and populated upgrades, schema drift and downgrade checks|
|make test-integration|Offline and service-backed pytest in a random Compose project|
|make test-judge|Service-backed synthetic owner journey using dedicated loopback ports 18433 and 18680|
|make evaluate|Synthetic thresholds and private importer fixture|
|make judge-kit|Build a source ZIP for [local rehearsal](submission-checklist.md#release-procedure). The frontend workflow also checks archive integrity.|
|make demo|Local development server. Open http://127.0.0.1:3000/demo|
|make test-e2e|Production build and Chromium walkthrough using loopback|
|make verify|Lint, type checks, unit, migrations, integration, evaluation, evidence and browser checks|
|make benchmark|Three disposable scales. Requires local backend image and fixture images per [benchmark](performance.md)|
|make competition-report|Run four local gates and write ignored .verification/readiness.md with explicit skips|
|python3 scripts/competition/report.py --full|Also run isolated services, browser and benchmark gates|

The [backend](../../.github/workflows/backend.yml) and [frontend](../../.github/workflows/frontend.yml) jobs use path filters. Remote Actions results require a subsequent owner push.

## Opt-in capture

```sh
python3 scripts/competition/evidence.py --task freshness --stage verify --check diff --artifact docs/competition/freshness.md
```

Supply --model and --effort only from a known record. Values are operator supplied. Omission records unavailable. Output includes UTC time, Git baseline, safe tracked changes and explicitly selected untracked text artifacts, exit code and omitted count. No arbitrary command or environment dump. The diff check covers tracked edits only. Redirect the JSON into an ignored folder for review. Identifiers in paths, unusual formats and screenshots require human inspection even after pattern checks. No command uploads results. Production scheduling is covered [separately](freshness.md).

## Additional local verification · 16 December 2026

- Install the optional engines with `(cd frontend && npx playwright install chromium --only-shell && npx playwright install firefox webkit)`. Run `make test-browsers` after npm ci. The broader suite uses axe-core with WCAG A/AA tags including target size, records incomplete checks and fails on violations. CI retains its shorter Chromium path.
- [Private evaluation](evaluation/README.md) uses `make review-corpus`, `make compile-corpus` and `make evaluate-real`. Never run private inputs in CI. [Retrieval replay](../competition/evaluation/README.md) uses the published synthetic snapshots.
- [Model trial workspaces](model-exercises.md) and [kit packaging](submission-checklist.md#publication-review) are local. Run benchmarks separately from builds and tests. The default competition report only runs its four quick gates.
