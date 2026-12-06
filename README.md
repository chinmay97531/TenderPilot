# TenderPilot

TenderPilot helps Indian small businesses and first-time bidders turn a
government tender notice into a preparation plan. A bidder can find a
relevant tender, open the source clause behind an answer, check reviewed
requirements against a business profile, and keep track of what still needs
to be prepared when the notice changes.

| Start here | What you get |
| --- | --- |
| [Run the judge demo](docs/judge-demo.md) | Local HTTPS, two synthetic bidder accounts, a fictional tender and a repeatable corrigendum |
| [Four-minute walkthrough](docs/competition/demo-script.md) | Recommendations, a cited assistant answer, eligibility, financial preparation, a report and change reconciliation |
| [Competition evidence pack](docs/competition/evidence-pack.md) | Development history, engineering decisions, measured results and remaining submission checks |
| [Architecture diagrams](docs/competition/architecture.md) | System boundaries and the document, decision and alert flows |
| [Developer runbook](docs/development.md) | Setup, local data, API, migrations, workers and troubleshooting |
| [Full-stack user journey](docs/architecture/full-stack-user-journey.md) | Google sign-in, published sources, the catalog assistant and account workflows |
| [GeM document pipeline](docs/architecture/gem-document-pipeline.md) | Authorized acquisition, backfill, and ingestion monitoring |
| [Document storage](docs/architecture/document-storage.md) | Local PDF storage and the optional dedicated S3 document bucket |
| [Account avatars](docs/architecture/account-avatars.md) | Private profile pictures, Google restore, and S3 cleanup |
| [Production deployment](docs/architecture/production-deployment.md) | Vercel, independent backend processes, private S3, gated source acquisition, and operating costs |
| [Final repository audit](docs/architecture/final-repository-audit.md) | Cleanup, migration rehearsal, release verification and remaining issues |

Codex is TenderPilot’s sole AI coding agent for current development. Historical
contributions retain their original attribution. [Development and evidence policy](AGENTS.md#working-conventions)

![TenderPilot catalog on a synthetic fixture](docs/evidence/redesign/after-catalog-light-1440x900.png)

## What the walkthrough shows

- **Discovery and recommendations.** Search and filter observed notices,
  save tenders and searches, and inspect the reasons a tender was ranked.
- **Cited tender intelligence.** Hybrid retrieval combines keyword and vector
  results. The assistant cites source document versions and pages and can
  abstain when evidence is missing.
- **Eligibility and preparation.** A deterministic engine assesses reviewed
  requirements and documented exemptions. The preparation workspace tracks
  documents, deadlines, expenses, refundable securities and progress.
  Changes can invalidate assessments and require checklist reconciliation.
- **In-app alerts.** Saved-search matches, approaching deadlines and
  corrigenda are delivered to the signed-in bidder's workspace.

## Run locally

For the full isolated workflow start with the [judge demo runbook](docs/judge-demo.md).
It uses Docker Compose, nginx and HTTPS Basic Auth at the edge, a separate
bidder sign-in and a disposable synthetic dataset. The assistant and
embeddings use deterministic mock providers. The demo requires no Gemini
key and makes no live GeM requests.

For ordinary development, install Docker Compose, Python 3.12 and uv,
Node.js 24 and npm, Make, and OpenSSL. From the repository root:

```sh
make setup
make infra-up
make migrate
```

Run `make backend` and `make frontend` in separate terminals. Start
`make worker` when exercising background jobs. The frontend opens at
`http://localhost:3000` and the API docs at `http://localhost:8000/docs`.
Use isolated local settings for migrations.

The application opens at sign-in for visitors and routes signed-in accounts
to their workspace. New accounts complete business onboarding. The product
overview remains available at `/about`, and published tenders at `/tenders`.
Open the assistant from its launcher or use the full-screen view at `/assistant`.

## Stack, tests and configuration

Next.js and TypeScript serve the frontend. FastAPI and SQLAlchemy serve the
API. PostgreSQL and pgvector store catalog, account and document data. Valkey
backs caching, limits and Celery. Celery workers and Beat process scheduled
work. PydanticAI orchestrates the assistant. Gemini is optional, authorized
separately, and configured only on the backend. The assistant requires both
`ASSISTANT_ENABLED` and `RAG_ENABLED` plus the Gemini data permissions.
Use the [production environment example](backend/production.env.example) for
the deployed backend.

```sh
make test
make test-integration
make lint
make typecheck
```

See the [configuration reference](docs/configuration.md), [Gemini setup](docs/architecture/gemini.md)
and [verification results](docs/competition/evaluation.md) for exact settings
and measured results.

## Security and limits

Public catalog, private preview and the synthetic judge environment have
separate access paths. Bidder workflows are account-owned. Source documents
and AI-generated candidates require review before they can drive a
deterministic assessment. TenderPilot is independent of issuing authorities.
Eligibility and readiness are advisory and cannot guarantee bid acceptance.
Live GeM access rights, real-tender accuracy, production email delivery and
hosted release validation remain open. A repository-level license has not
been established. Bundled third-party notices remain in their source paths.

## Scheduled GeM ingestion

The coordinator can refresh recent listings every four hours and resume a
backfill across runs. Live access stays disabled until the issuer's approved
limits are configured. The protected ingestion page shows acquisition budgets,
queue progress and pause controls.
[Configuration and pilot runbook](docs/architecture/gem-document-pipeline.md#phase-16a-scheduled-synchronization)

## Additional developer references

- <a id="local-preview-for-private-tender-records"></a>[Private preview](docs/development.md#local-preview-for-private-tender-records)
- <a id="tender-coverage-and-local-documents"></a>[Tender coverage and document worker](docs/development.md#tender-coverage-and-local-documents)
- <a id="ai-tender-intelligence"></a>[AI tender analysis](docs/development.md#ai-tender-intelligence)
- <a id="accounts-and-eligibility"></a>[Accounts and eligibility](docs/development.md#accounts-and-eligibility)
- <a id="populate-the-public-catalog"></a>[Populate the public catalog](docs/development.md#populate-the-public-catalog)
