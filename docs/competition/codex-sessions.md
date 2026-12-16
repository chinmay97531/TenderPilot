# Session ledger

Codex · 15 December 2026 · baseline 744f9e8. Read-only exact working-directory match in the local Codex thread index. Selected creation time, model, effort and short Git revision only. Four matches at inspection. Times are UTC. Model and effort describe recorded thread configuration, with no per-turn tracing. Task mapping follows the current conversation and dispatch order.

|Created|Task|Model|Effort|Evidence|
|---|---|---|---|---|
|08:57:01|Competition upgrade and verification|gpt-6.3-astra|medium|[Audit](final-review.md#baseline-audit)|
|09:02:48|Judge walkthrough|gpt-6.3-astra|medium|[Route](../../frontend/src/app/demo/)|
|09:02:53|Bidder workflows|gpt-6.3-astra|medium|[Account components](../../frontend/src/features/account/)|
|09:02:58|Offline evaluation|gpt-6.3-astra|medium|[Tests](../../backend/tests/)|

Direct user instruction excerpt “Prioritize authentic evidence over presentation.” No earlier matches in this index. No repository Codex configuration found. The settings above cannot establish settings for older commits. No transcripts or private reasoning exported.

## Provenance boundaries

- Observed in this run — commands, dispatch, index metadata and local outputs.
- Git corroborates implementation sequence, e.g. 701ee8a retrieval, 57765e3 assistant, f8172d6 reviewed eligibility, 2381804 preparation, d8e3d83 coordination and 5afdd37 serverless scheduling. Git timestamps describe commits only.
- User-supplied — initial four counts, independently reproduced in [freshness](freshness.md). Prior operator claims remain dated in the pack.
- Retrospective — engineering trade-offs in [ADR 006](../decisions/006-bidder-workflow.md).
- Unavailable — historical model choices, effort changes, complete prompts and CI for the unpublished changes. [Earlier public CI](final-review.md#completion-audit) covers older code. Preserve [Phase 10 attribution](coding-agent-attribution.md).
