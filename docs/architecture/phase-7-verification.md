# Phase 7 verification

## Environment and data

Docker Desktop was operational. PostgreSQL and Valkey were healthy, and
Compose maps PostgreSQL to `127.0.0.1:15432`. The prior frontend Docker build
was retried successfully before Phase 7 changes. Alembic added revision
`0007_ai_intelligence` with a new `tender_analyses` table. The upgrade,
downgrade and re-upgrade were exercised on disposable PostgreSQL. The
existing development database was upgraded without downgrading it.

The existing **100 GeM tenders remained private**. The public catalog still
returned zero records. A new separately named **synthetic demonstration
tender** was added to the private local database. The existing PDF worker
processed its generated two-page document. It was not attached to any real
GeM tender. No authorized real GeM PDF was present in the workspace, and
no new GeM or paid model requests were made.

## Integration matrix

| Capability | Backend | API | Frontend | Verification |
| --- | --- | --- | --- | --- |
| PydanticAI extraction | One structured Agent call per bounded batch | Durable job behind development analysis routes | Authorized analysis overview and section navigation | Deterministic mock, plus mocked OpenAI SDK HTTP contract |
| Eligibility, finance, checklist and technical requirements | Typed findings and clause validation | Consolidated result | Dedicated sections, original and normalized values | Annotated fixtures and synthetic PDF |
| Exemptions, dates and risks | Conditional evidence, comparable-day conflicts, risk labels | Consolidated result | Separate sections and conflict/coverage states | Annotated fixtures; date discrepancy unit test |
| Application roadmap | Nine staged guidance entries tied to supported findings | Consolidated result | Application roadmap and links | Synthetic browser demonstration |
| Citation navigation | Tender-, document-, version- and batch-scoped quote validation | Existing protected document and page routes | Evidence excerpt linked to the source page | Cross-tender denial and synthetic citation interaction |
| Queue, cache and historical versions | PostgreSQL leases, per-tender fingerprint and budget reservation | Protected GET/POST and historical version GET | Polling, reuse, stale state and historical controls | Database-backed tests, synthetic demo and real local worker |
| Usage monitoring | Input/output/cache token counts, requests, cost, duration and rejection totals | Protected analysis metrics GET | Ingestion monitoring | Synthetic demo, no billed costs |
| Public browsing | Existing public queries and PDF routes | Public API unchanged | Public catalog and tender browser | Zero GeM rows visible, private analysis endpoints unavailable publicly |

## Local PDF-to-analysis verification

The PostgreSQL-backed worker completed one mock request in **0.516 seconds**
and persisted eight findings covering all eight categories. Both PDF pages
were represented, and there were zero rejected citations. The local SDK
reported 193 mock input tokens and 187 mock output tokens. Repeated requests
reused the same job without another model request. A second processed
version of the synthetic PDF marked the first analysis stale and preserved
its historical result and source pages. The dashboard reported one stale
analysis.

The browser verified desktop analysis sections, a tablet application roadmap,
and mobile citation navigation to page 2 in the protected extracted-document
viewer. It also verified the private monitoring page. The checked sequence
reported no browser or hydration errors. The screenshots contain synthetic
evidence and remain in the ignored local directory.

## Offline evaluation

Nine synthetic documents and zero real documents were evaluated. The mock
matched 16 of 16 expected findings, 9 of 9 numerical fields, 7 of 7 annotated
unconditional mandatory requirements, 2 of 2 checklist claims, and the
single conditional exemption. All 16 citations passed validation. There
were zero unsupported findings against the fixture annotations and all
three missing-field checks passed. This is deterministic fixture
conformance, not accuracy of a paid model.

The observed offline evaluation took approximately 0.13 seconds, with 9
mock requests, 962 estimated input tokens and 412 estimated output tokens.
There were **zero live model calls**. Accuracy, unsupported-claim rates on
real tenders, live latency and billed cost remain unmeasured.

## Validation commands

- Backend pytest with disposable PostgreSQL and Valkey: **107 passed**.
  Ruff lint, Ruff formatting and mypy passed.
- Frontend Vitest: **33 passed**. ESLint, Prettier and TypeScript passed.
- Alembic upgrade, schema comparison, downgrade to the previous head and
  re-upgrade in disposable PostgreSQL.
- Production builds of backend and frontend Docker images.
- Authorized browser and HTTP checks against the existing local database
  with the mock provider. Private screenshots are kept only under ignored
  `local-data/phase7-verification/screenshots/`.

## Changed code and operator commands

The backend adds `app/ai/`, the analysis model/migration, development API,
queue/worker CLI and evaluator. The existing settings, runtime dependency
manifest, lock and requirements export now include the provider and budget
configuration. The frontend adds the analysis application page and
same-origin bridge, analysis panels, citation navigation, and ingestion
metrics. The README links exact CLI commands and configuration.

[Startup and worker commands](../development.md#ai-tender-intelligence) ·
[Provider setup](ai-intelligence.md) · [Evaluation](ai-evaluation.md)

Real-world validation requires the approximately 45-page GeM bid PDF
previously examined, the actual corresponding tender reference, applicable
corrigenda, an approved model and permission to transmit the document.
The existing real GeM records were not used as mock sample tenders.
