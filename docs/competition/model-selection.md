# Selecting a configuration

[16 December session](optimization-session.md) · [Reproducible A/B/C exercises and exact prompts](model-exercises.md). The exercise suite was tested with control solutions. No comparative model results are available.

[Recorded settings](codex-sessions.md) were inherited. No switching control was used and there is no controlled cross-model result. Product Gemini settings do not identify the coding model. Below are prospective choices if controls become available. Start with a small fast model for isolated changes. Spend more latency and compute on multi-module invariants or irreversible operations. Increase effort after a reproducible failure, then verify against the same fixtures. Report actual wall time, failures and metered cost if available.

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

See [task records](reasoning-effort.md). A future comparison should randomize configuration order, repeat the same bounded fixture from a clean baseline and keep every failed run.
