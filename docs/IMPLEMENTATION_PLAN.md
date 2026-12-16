# TenderPilot implementation plan

TenderPilot helps Indian businesses and first-time bidders find public tenders,
understand published requirements, and prepare a bid. Public discovery is free
and anonymous. Personal data and bid workspaces require sign-in. TenderPilot
does not submit bids, collect payments, or guarantee procurement outcomes.

## Repository assessment

The repository already provides FastAPI lifespan and versioned routing,
SQLAlchemy async sessions, Alembic, pgvector, Valkey, Celery, Pydantic AI,
Next.js App Router, npm, and Docker Compose. Phase 1 extends the existing
application and keeps health and readiness compatible. Ingestion adds public
source metadata with provenance, and the UI distinguishes published metadata
from interpretation.

## Roadmap

| Track | Phase | Deliverable and acceptance |
| --- | --- | --- |
| Database and domain | 1–4 | Add migrations in dependency order. Build sources, categories, tenders, document links, corrigenda, change history, and ingestion jobs first. Add users, business profiles, saves, chunks, requirements, eligibility, AI analysis, business documents, workspaces, checklists, audit results, and notifications alongside their workflows. |
| Tender ingestion | 1, 5 | Normalize permitted sources, preserve IDs and links, track refreshes and failures, deduplicate, and detect updates. Verify each source independently before enabling scheduling. |
| Discovery and search | 1, 3 | Deliver anonymous keyword and reference search with filters, stable pagination, and official links. Add pgvector retrieval once grounded chunks exist. |
| Frontend | 1–5 | Deliver landing, explore, and details first. Add guidance and informational pages, then accessible dashboard and feature routes as their APIs land. |
| Accounts and profiles | 2 | Add secure authentication, profile onboarding for businesses and individuals, saved tenders, explanations for recommendations, and authenticated dashboard. Verify resource isolation. |
| Document processing | 3 | Download permitted files with SSRF controls, validate size and type, extract PDF text and OCR, preserve page metadata, and create chunks. Verify against representative documents. |
| AI intelligence | 3 | Add configurable provider, embeddings, validated requirements and summaries, grounded assistant, and configurable budgets. Preserve provenance and offline behavior. |
| Eligibility | 3 | Match requirements to profile evidence with rule-based statuses and optional grounded explanations. Cover unknowns, exemptions, and ineligibility. |
| Vault and bid preparation | 4 | Implement private document storage, authorized uploads and deletion, bid statuses, tasks, notes, and reusable checklists. Verify user isolation end to end. |
| Pre-submission audit | 4 | Report missing, expired, inconsistent, and unverified evidence with severity, remediation, and citations. Test required documents, dates, amounts, and corrigenda. |
| Notifications and automation | 4 | Schedule idempotent in-app alerts and make preferences configurable. Keep external providers optional. |
| Security, testing and deployment | 1–5 | Verify each slice in isolation before the next phase. Add role-protected administration, source health, rate and resource limits, performance checks, deployment runbooks, and challenge evidence. |

## Phase 1 progress and handoff

- [x] Inspect the existing foundation and identify the tender domain gap.
- [x] Validate the tender schema and migration on disposable PostgreSQL.
- [x] Verify an attributable NICSI GeM snapshot and duplicate-safe imports.
- [x] Verify anonymous search and detail APIs, including absent information.
- [x] Build landing, discovery, and detail pages and verify the production build.
- [x] Verify the built frontend's catalog, filters, detail, and empty states
  against a local HTTP fixture.
- [x] Record source decisions, test evidence, and follow-up work.
- [ ] Complete the combined Compose API, worker, and frontend smoke test.
- [ ] Verify permitted direct GeM synchronization, stable automated pagination,
  and formal corrigendum retrieval.

The API and catalog layers passed their checks. Docker Desktop storage errors
interrupted the combined smoke test after the first image builds. Phase 2
follows the Phase 1 integration checks. Additional live sources require an
independently verified access method. See the
[evidence pack](evidence/build-with-codex.md) for validation details.

## December delivery roadmap

**Baseline** 3 December 2026 IST, checkout `a73a380`
[Platform audit and finding IDs](PLATFORM_AUDIT.md) · [Feature status](FEATURE_STATUS.md)

The audit found no confirmed P0 blocker after Docker recovered. P1 delivery
starts with source coverage and dependable catalog ingestion.

### Delivery sequence

| Milestone | Priority and dependencies | Work and acceptance | Complexity |
| --- | --- | --- | --- |
| 0. Keep end-to-end verification repeatable | P2 · TP-001, TP-002, TP-003, TP-015 | The audit passed the disposable Compose smoke, online migrations, real NICSI import and replay, and host Beat. Make this workflow repeatable on an agreed runner with recorded builds, isolated tests, and no writes to the existing development catalog. | M |
| 1. Make catalog ingestion operational | P1 · TP-004, TP-005, TP-006, TP-008, TP-011 | Retain the snapshot import. Verify a permitted automated interface before adding an adapter for each source. Measure field coverage and normalize only supported values. Add explicit migration readiness, worker and Beat deployment, permitted documents, durable provenance, and formal amendment tracking. Acceptance covers replay, old and new observations, multi-page retrieval where authorized, one failed source alongside a healthy source, and persisted job outcomes. | XL |
| 2. Establish identities and personalization | P1 · TP-016, TP-017 · TP-021 content gates public enrollment | Implement secure authentication, session lifecycle, role and owner checks, and onboarding for businesses and individuals. Replace example profile, dashboard, saves, and recommendations with real user-scoped data. Acceptance covers session invalidation, cross-account denial, saved-tender persistence, and recommendations with attributable reasons. | XL |
| 3. Supply cited intelligence and eligibility | P1 · TP-018, TP-019 · after milestones 1 and 2 · TP-027 required before download processing | Add asynchronous file retrieval, PDF extraction, OCR, chunks and embeddings. Validate a configurable provider and structured requirements with page-level evidence. Implement rules-based eligibility, optional AI explanations, and a grounded assistant that reports insufficient evidence. Acceptance uses representative official documents and verifies page citations, handling of untrusted document text, provider outage behavior, and private-source isolation. | XL |
| 4. Enable private bid preparation and audit | P1 · TP-023, TP-024 · after identity and sourced requirements | Implement a private vault, authorized uploads and downloads, durable workspaces, checklist state, notes and audit findings. Protect object keys and apply supported file validation. Acceptance covers ownership, expired or missing documents, amended requirements, traceable remediation, and appropriate duplicate handling. Submission stays on the official portal. | XL |
| 5. Operations, notifications and release readiness | P2 · after milestones 1–4, with earlier security prerequisites as noted below | Replace demo alerts with idempotent scheduled notifications and preferences. Add restricted source and job administration, validate accessibility and security, benchmark catalog workloads, and exercise release and rollback in the chosen environment. | L–XL |

### Cross-cutting improvements

| Priority | Findings | When and completion condition |
| --- | --- | --- |
| P1 | TP-004, TP-005, TP-006, TP-008, TP-011 | Treat source provenance, catalog schema readiness, and worker replay as gates for expanding live coverage. Sign off per-source access and completeness separately. |
| P2 | TP-001, TP-002, TP-003, TP-015 | Resolve toolchain bootstrap and document isolated build recovery early. Automate the passing container and browser smoke checks in CI. |
| P2 | TP-007, TP-012 | After durable source execution, make observations deterministic and reconcile abandoned jobs. Measure SQL on production-like data before changing indexes or pagination. |
| P2 | TP-009, TP-010, TP-027 | Before public production traffic or private uploads, verify least-privilege access, TLS, query budgets, file limits, and publisher-specific outbound policies. |
| P2 | TP-013, TP-021, TP-026, TP-029 | Fix the missing-tender HTTP status and add a regression check. Review accessibility as product screens become live, publish legal and help material before enrollment, and keep prototype access disabled in production. |
| P2 | TP-020, TP-025 | Launch protected operations and user alerts when ingestion and account isolation are proven. Verify error recovery and notification recipient authorization. |
| P3 | TP-014, TP-022, TP-028 | Standardize request correlation based on operational needs, prune unused runtime dependencies after implementation decisions, and complete the evidence pack against the organizer's rubric. |

### Release evidence

Every milestone records commands, test results, checks that failed or were
blocked, and fixture versus live evidence. Keep public catalog behavior
working as account and AI features land. Restrict data migrations,
failure injection, exploratory imports, and test fixtures to disposable
environments. Product releases require explicit current evidence for every
new private or provider-facing boundary.
