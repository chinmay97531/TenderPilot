# Selecting a configuration

[22 December follow-up](execution.md#controlled-follow-up) · [Eight additional task types](model-exercises.md#transfer-exercise--22-december-2026--codex--8107186-plus-changes). Low and high effort tied on bounded controls. No live application model was called.

[OpenAI Model Evaluation & Reasoning-Effort Study](model-evaluation.md) · [PDF](model-evaluation.pdf)

[16 December session](optimization-session.md) · [Reproducible A/B/C exercises and exact prompts](model-exercises.md). On 17 December, six independent Codex runs passed the same test suite. Low effort sufficed on the bounded exercises.

[Recorded settings](codex-sessions.md) were inherited. The later controlled subagent trials are separate from this historical record. Product Gemini settings do not identify the coding model. Below are prospective choices if controls become available. Start with a small fast model for isolated changes. Spend more latency and compute on multi-module invariants or irreversible operations. Increase effort after a reproducible failure, then verify against the same fixtures. Report actual wall time, failures and metered cost if available.

|Work|Suggested model class / effort|Risk and acceptance gate|
|---|---|---|
|Documentation|small / low|Stale links, validate paths|
|UI adjustment|small / low|Mobile clipping, check both themes|
|Routine CRUD|general / medium|Ownership, two-account test|
|API integration|general / medium|Contract drift, negative schema tests|
|Database migration|reasoning / high|Data loss, populated rollback rehearsal|
|Architecture|reasoning / high|Coupling, trace deployment boundaries|
|Complex debugging|reasoning / high|False cause, failing reproducer first|
|Retrieval evaluation|reasoning / high|Leakage, hold out questions by tender|
|Eligibility calculations|reasoning / high|False positives, missing evidence cases|
|Performance|reasoning / high|Noise, match workload and cache state|
|Testing|general / medium|False confidence, exercise adverse cases|
|Deployment preparation|reasoning / high|Isolation and recovery, disposable smoke|

See [task records](#task-records). A future comparison should randomize configuration order, repeat the same bounded fixture from a clean baseline and keep every failed run.

## Task records

15 December 2026 · `744f9e8`

See the [dated follow-up](optimization-session.md) for inherited settings, tooling and verification under 8c66fc4. No additional configuration is inferred.

Rationales describe engineering choices under inherited settings. Alternatives were considered, without a model experiment.

|Task|Lifecycle stage|Observed model|Observed effort|Engineering rationale|Alternative considered|Capability used|Verification|Evidence link|Evidence confidence|
|---|---|---|---|---|---|---|---|---|---|
|Trace zero new notices|Debug|gpt-6.3-astra|medium|Compare actual filter boundaries with persisted dates|Assume missed cron|Public GET and repository search|Replay three filters|[Investigation](freshness.md)|Direct, cause of scheduler state unknown|
|Scope judge work|Design|gpt-6.3-astra|medium|Isolate read-only fixtures from owner sessions|Provision shared demo account|Parallel Codex work|Review demo data flow|[Walkthrough](demo/judge-walkthrough.md)|Direct thread metadata|
|Recover provenance|Understand|gpt-6.3-astra|medium|Minimize data read|Infer from Git authorship|Read-only scoped SQL|Four matching rows|[Ledger](codex-sessions.md)|Direct|
|Phase 10 citation fix|Debug|Unavailable|Unavailable|Accessible page names|Unavailable|Browser accessibility inspection|Historical browser checks|[Credit](coding-agent-attribution.md)|Historical report|

## Terminal transfer study

22 December 2026 · Codex · local edits on `9494fd0`. The parent session exposed no reliable exact identifier, effort, token count or cost. Three specialists inherited its settings for the judge route, workspace and source reliability. I took over the OCR work. The following **explicit subagent launch settings** were used only for the [frozen exercise](../../scripts/competition/transfer.py). No runtime provider was invoked.

|Model|Effort|Command span|Checks|Citation contract|
|---|---|---:|---:|---|
|gpt-6.3-astra|low|17 s|8/8|Pass|
|gpt-6.1-terra|high|15 s|8/8|Pass|
|gpt-6.3-astra|high|17 s|8/8|Pass|
|gpt-6.1-terra|low|13 s|8/8|Pass|

[Raw outcomes and hashes](evaluation/terminal-trials.json). A fresh context for each setting received only its own prepared directory and identical instructions. Each recorded Unix time before reading and immediately after writing once. I inspected each solution before scoring with Python 3.12. Two overlapping pairs, one observation per setting, no retries or owner corrections. The gates caught no failures. These times exclude launch and scoring. They cannot establish relative speed, cost or production answer accuracy.

To replicate, run `python3 scripts/competition/transfer.py prepare fresh-id`, then give a fresh session access only to that directory and its instructions. Require one write to solution.py and no tests or network. Review the file before running `backend/.venv/bin/python scripts/competition/transfer.py score fresh-id`. Retain failures. Keep individual solutions private.

**Recommendations, not measured rankings.** Start with low effort for small documentation, UI and extraction changes with exact checks. Increase effort for complex debugging, architecture and independent review where the test oracle is incomplete. Keep deadline and money comparisons deterministic. For runtime retrieval, verify version, page and excerpt before answering and abstain on missing evidence. Evaluate a provider on independently labelled documents before selecting it.
