# TenderPilot development roadmap

**Baseline** 3 December 2026 IST, checkout `a73a380`  
[Platform audit and finding IDs](PLATFORM_AUDIT.md) · [Feature status](FEATURE_STATUS.md)

The audit found no confirmed P0 blocker after Docker recovered. P1 delivery
starts with source coverage and dependable catalog ingestion.

## Delivery sequence

| Milestone | Priority and dependencies | Work and acceptance | Complexity |
| --- | --- | --- | --- |
| 0. Keep end-to-end verification repeatable | P2 · TP-001, TP-002, TP-003, TP-015 | The audit passed the disposable Compose smoke, online migrations, real NICSI import and replay, and host Beat. Make this workflow repeatable on an agreed runner with recorded builds, isolated tests, and no writes to the existing development catalog. | M |
| 1. Make catalog ingestion operational | P1 · TP-004, TP-005, TP-006, TP-008, TP-011 | Retain the snapshot import. Verify a permitted automated interface before adding an adapter for each source. Measure field coverage and normalize only supported values. Add explicit migration readiness, worker and Beat deployment, permitted documents, durable provenance, and formal amendment tracking. Acceptance covers replay, old and new observations, multi-page retrieval where authorized, one failed source alongside a healthy source, and persisted job outcomes. | XL |
| 2. Establish identities and personalization | P1 · TP-016, TP-017 · TP-021 content gates public enrollment | Implement secure authentication, session lifecycle, role and owner checks, and onboarding for businesses and individuals. Replace example profile, dashboard, saves, and recommendations with real user-scoped data. Acceptance covers session invalidation, cross-account denial, saved-tender persistence, and recommendations with attributable reasons. | XL |
| 3. Supply cited intelligence and eligibility | P1 · TP-018, TP-019 · after milestones 1 and 2 · TP-027 required before download processing | Add asynchronous file retrieval, PDF extraction, OCR, chunks and embeddings. Validate a configurable provider and structured requirements with page-level evidence. Implement rules-based eligibility, optional AI explanations, and a grounded assistant that reports insufficient evidence. Acceptance uses representative official documents and verifies page citations, handling of untrusted document text, provider outage behavior, and private-source isolation. | XL |
| 4. Enable private bid preparation and audit | P1 · TP-023, TP-024 · after identity and sourced requirements | Implement a private vault, authorized uploads and downloads, durable workspaces, checklist state, notes and audit findings. Protect object keys and apply supported file validation. Acceptance covers ownership, expired or missing documents, amended requirements, traceable remediation, and appropriate duplicate handling. Submission stays on the official portal. | XL |
| 5. Operations, notifications and release readiness | P2 · after milestones 1–4, with earlier security prerequisites as noted below | Replace demo alerts with idempotent scheduled notifications and preferences. Add restricted source and job administration, validate accessibility and security, benchmark catalog workloads, and exercise release and rollback in the chosen environment. | L–XL |

## Cross-cutting improvements

| Priority | Findings | When and completion condition |
| --- | --- | --- |
| P1 | TP-004, TP-005, TP-006, TP-008, TP-011 | Treat source provenance, catalog schema readiness, and worker replay as gates for expanding live coverage. Sign off per-source access and completeness separately. |
| P2 | TP-001, TP-002, TP-003, TP-015 | Resolve toolchain bootstrap and document isolated build recovery early. Automate the passing container and browser smoke checks in CI. |
| P2 | TP-007, TP-012 | After durable source execution, make observations deterministic and reconcile abandoned jobs. Measure SQL on production-like data before changing indexes or pagination. |
| P2 | TP-009, TP-010, TP-027 | Before public production traffic or private uploads, verify least-privilege access, TLS, query budgets, file limits, and publisher-specific outbound policies. |
| P2 | TP-013, TP-021, TP-026, TP-029 | Fix the missing-tender HTTP status and add a regression check. Review accessibility as product screens become live, publish legal and help material before enrollment, and keep prototype access disabled in production. |
| P2 | TP-020, TP-025 | Launch protected operations and user alerts when ingestion and account isolation are proven. Verify error recovery and notification recipient authorization. |
| P3 | TP-014, TP-022, TP-028 | Standardize request correlation based on operational needs, prune unused runtime dependencies after implementation decisions, and complete the evidence pack against the organizer's rubric. |

## Release evidence

Every milestone records commands, test results, checks that failed or were
blocked, and fixture versus live evidence. Keep public catalog behavior
working as account and AI features land. Restrict data migrations,
failure injection, exploratory imports, and test fixtures to disposable
environments. Product releases require explicit current evidence for every
new private or provider-facing boundary.
