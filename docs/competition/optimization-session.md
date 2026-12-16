# Codex engineering session · 15 December 2026

Opening observation at 13:47:51 UTC. Clean main at `8c66fc4aedcb7210bead70dc2a8023278305433a`. The owner requested “Final Engineering Excellence and Competition Optimization” following the readiness review. Measure alert dispatch and cold ranking under comparable conditions, preserve correctness, strengthen evaluation and accessibility, and prepare a local release without publishing.

The [existing ledger](codex-sessions.md) associates this continuing conversation with a thread configured as `gpt-6.3-astra`, medium. The current interface does not independently attest the serving model or effort for this turn. Configuration was inherited. No selection rationale, switch or timing comparison can be inferred. For a future controlled run I recommend high effort for database invariants and medium for bounded regression tasks.

At start, used project instructions, Git inspection and shell reads. Verification plan before editing application code: run the existing three-scale disposable benchmark alone, trace SQL and repeat the same workload, exercise negative cases, replay retrieval labels and browser interactions, then run release gates separately. Record failures and keep private material outside publication paths.

## Execution record · 16 December 2026 handoff

The 15 December [controlled study](performance.md#controlled-dispatch-study) records two Docker runs, PostgreSQL plan inspection, batching, cache behavior, regression tests and adverse results. Prior measurements remain available. The [private pilot](evaluation/README.md) exposed page mismatches in mock answers, leading to a page-text guard and replay. [Exercise controls](model-exercises.md) validate the model-trial harness. No live model experiment ran.

Production builds and Playwright exercised Chromium, Firefox and WebKit. Axe found a mismatch between avatar initials and menu name, a branding link name mismatch, and transient contrast during theme switching. The first brand label edit still failed. The final link uses the visible wordmark and a hidden home suffix. The first catalog test looked for a theme button hidden inside mobile navigation. It now opens the menu by keyboard. [Release inventory](submission-checklist.md#publication-review) covers checks and privacy boundaries. All work remained local.
