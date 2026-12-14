# Build with Codex evidence

The official event page describes five live-session checkpoints and provides
no list of the eight required lifecycle stages mentioned in this brief. These
headings are project evidence categories. Map them to the organizer's starter
kit or submission rubric when available.
[Build with Codex](https://www.geeksforgeeks.org/build-with-codex)

## Problem understanding

First-time bidders need to discover relevant notices, verify requirements and
deadlines, and assemble a compliant bid. Phase 1 connects public search to an
attributable notice and official document links.

## Competitor and ecosystem research

Government portals publish authoritative notices. TenderTiger advertises
tender listings, alerts, and qualification details when available.
TenderPilot's planned product distinction is a free workflow from public
discovery through a documented bid audit. The current catalog covers an issuer
subset. [TenderTiger tender notices](https://static.tendertiger.com/Services.aspx?id=2)
[Source assessment](../architecture/tender-sources.md)

## Product requirements

The roadmap defines separate acceptance tracks for public discovery, onboarding,
document intelligence, eligibility, private bid preparation, audit, and
operations. [Implementation plan](../IMPLEMENTATION_PLAN.md)

## Architecture

FastAPI, SQLAlchemy, PostgreSQL, Valkey, and Celery remain the backend
foundation. Next.js renders the public catalog. The catalog uses PostgreSQL
full-text search and can add pgvector retrieval when document chunks exist.
[Architecture decisions](../decisions)

## Implementation decisions

The NICSI adapter preserves the GeM reference and issuer link. Unpublished
fields remain null. Observed changes and formal corrigenda have separate
records. The browser URL preserves search filters and pages.
[Source access and provenance](../architecture/tender-sources.md)

## Testing and debugging

- `alembic downgrade 0001_enable_pgvector`, `alembic upgrade head`, and
  `alembic check` succeeded against disposable PostgreSQL.
- Pytest reported **16 passed** with PostgreSQL and Valkey, including parser
  validation, duplicate imports, stale captures, revision history, search,
  detail, and the existing health checks. Ruff and mypy passed.
- After a Celery task-registration fix, the unit rerun reported **13 passed**
  and **four service-backed tests skipped** while Docker was unavailable.
- Frontend ESLint, Prettier, TypeScript, and **15 Vitest tests** passed.
  Next.js built locally with webpack. Docker Compose built the backend and
  frontend production images.
- A public NICSI snapshot produced **seven official notices**. A repeated
  import created or updated **zero** records.
- The standalone frontend passed HTTP smoke checks against a local fixture
  for the landing page, catalog, filters, detail, empty state, and missing
  tender. Docker storage I/O errors blocked the combined API, worker, and
  frontend smoke test after the first successful container builds.

## Security and performance

The importer bounds file size and validates links. Search uses parameterized
SQL, typed filters, bounded pagination, and PostgreSQL indexes. Load testing
and security verification for private documents belong to later phases.

## Automation and follow-up

Celery can schedule imports of a configured local capture. Countrywide source
coverage, automated amendments, semantic search, accounts, AI interpretation,
eligibility, and bid preparation remain roadmap items.

## MVP data strategy

TenderPilot’s current ingestion path is intentionally bounded and observable:

- Public BidPlus listing coordination and document acquisition run only when
  `FETCH_DATA` and `GEM_LIVE_AUTHORIZED` are enabled.
- Daily request, per-batch document, and byte budgets protect the source and the
  demo environment from uncontrolled load.
- Serverless mode on Vercel runs a lease-protected bounded cycle (coordinate →
  acquire → extract/index when time remains) without a permanent Celery worker.
- Reverse-auction PDFs use `/showradocumentPdf/{id}`; bid PDFs use
  `/showbidDocument/{id}`.

This is the MVP path for competition demos and early users. Production scale is
planned through licensed or official data APIs and partnerships once budget and
written authorization are available. The product architecture already separates
source adapters, acquisition budgets, and catalog visibility so a paid feed can
replace or supplement the current connector without rewriting the bidder
workflow.

## Competition demo runbook

1. Confirm admin sign-in on `/admin/ingestion` and that status loads.
2. Pre-run checks:
   - `FETCH_DATA` and `GEM_LIVE_AUTHORIZED` are true
   - Budget ready / Acquisition enabled are Yes
   - Lease active is No
   - Requests today is below the daily limit
3. Capture a before snapshot (pending downloads, failed downloads, recent error
   codes).
4. Click **Run bounded ingestion batch**, or **Run until drained** when the
   pending queue is large and budget remains.
5. Capture an after snapshot. Expect pending downloads to drop and acquired
   counts to rise until the queue or daily budget is exhausted.
6. If `budget_exhausted` is true, explain the guardrail and wait for the UTC
   day reset (or raise `GEM_APPROVED_REQUESTS_PER_DAY` only in a dedicated demo
   environment).
7. Use Failure breakdown to narrate residual failures (`empty_document`,
   `unverified_reference`, transport errors) as known source/ops cases rather
   than silent defects.
8. Show searchable tenders and document-backed assistant answers for records
   that completed extract/index.

## Frontend refinement

[Codex verification on 14 December 2026](ux/README.md) covers the public entry page, live procurement overview, authenticated workspace, discovery, tender details, assistant and authentication. The screenshots compare the working tree with base revision `4645ecf`. Earlier evidence remains unchanged.

## Integration follow-up

On 15 December 2026, Codex verified the working tree based on `a428277`. All four backend issues from the [14 December review](ux/README.md) were resolved, including the missing fixture. The six frontend files passed Prettier. See [Evidence Pack section 12](../competition/evidence-pack.md#12-testing-evaluation-and-benchmarks) for counts, skips and build scope.
