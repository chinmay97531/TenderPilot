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
