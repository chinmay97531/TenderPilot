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
