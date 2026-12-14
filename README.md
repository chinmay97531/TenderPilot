<p align="center">
  <img src="frontend/public/brand/tenderpilot-india.png" alt="TenderPilot India" width="250" />
</p>

<h1 align="center">TenderPilot</h1>

<p align="center"><strong>Discover. Understand. Qualify. Prepare.</strong></p>

<p align="center">
  An AI-assisted workspace that helps Indian MSMEs and first-time government bidders
  move from a public tender notice to an evidence-backed preparation plan—
  with citations tied to real document pages, deterministic eligibility checks,
  and checklists that survive corrigenda.
</p>

<p align="center">
  <a href="https://tenderpilot-india.vercel.app/"><img src="https://img.shields.io/badge/Live_App-tenderpilot--india.vercel.app-2563eb?style=for-the-badge" alt="Live application" /></a>
  <a href="docs/competition/evidence-pack.md"><img src="https://img.shields.io/badge/Evidence_Pack-Build_with_Codex-0f172a?style=for-the-badge" alt="Evidence Pack" /></a>
  <a href="docs/judge-demo.md"><img src="https://img.shields.io/badge/Judge_Demo-Local_HTTPS-059669?style=for-the-badge" alt="Judge demo" /></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Next.js-16-black?logo=nextdotjs&logoColor=white" alt="Next.js" />
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL pgvector" />
  <img src="https://img.shields.io/badge/Valkey-Redis--compatible-DC382D?logo=redis&logoColor=white" alt="Valkey" />
  <img src="https://img.shields.io/badge/AWS_S3-Private_docs-FF9900?logo=amazon-s3&logoColor=white" alt="AWS S3" />
  <img src="https://img.shields.io/badge/Gemini-Authorized_AI-8E75B2?logo=googlegemini&logoColor=white" alt="Gemini" />
  <img src="https://img.shields.io/badge/Vercel-Hosted-000000?logo=vercel&logoColor=white" alt="Vercel" />
  <img src="https://img.shields.io/badge/Codex-Primary_agent-10a37f" alt="Built with Codex" />
</p>

<p align="center">
  <a href="https://tenderpilot-india.vercel.app/">Live frontend</a>
  ·
  <a href="https://tenderpilot-api-eight.vercel.app/api/v1/health">API health</a>
  ·
  <a href="https://github.com/chinmay97531/TenderPilot">GitHub</a>
  ·
  <a href="docs/competition/evidence-pack.md">Evidence Pack</a>
  ·
  <a href="docs/judge-demo.md">Judge demo</a>
  ·
  <a href="AGENTS.md">AGENTS.md</a>
</p>

---

## Table of contents

- [Why TenderPilot](#why-tenderpilot)
- [Bidder journey](#bidder-journey)
- [Product screenshots](#product-screenshots)
- [Features](#features)
- [Architecture](#architecture)
- [Engineering results](#engineering-results)
- [Technology stack](#technology-stack)
- [Built with Codex](#built-with-codex)
- [Current project status](#current-project-status)
- [Run locally](#run-locally)
- [Stack tests and configuration](#stack-tests-and-configuration)
- [Security and limits](#security-and-limits)
- [GeM ingestion notes](#gem-ingestion-notes)
- [Documentation map](#documentation-map)
- [Author](#author)

---

## Why TenderPilot

**The problem.** Government notices, multi-page PDFs, corrigenda, and personal capability checks live in separate places. First-time and MSME bidders lose time reconciling clauses, miss exemptions, and restart work when documents change.

**How TenderPilot differs from listing platforms.** Aggregators and issuer portals publish notices and sometimes alerts. TenderPilot connects **discovery → cited document intelligence → reviewed eligibility → bid preparation → change alerts** in one authenticated workspace, with provenance back to document versions and pages.

| Conventional listing tools | TenderPilot |
| --- | --- |
| Search and open notices | Search, save, and rank with explainable recommendations |
| Manual PDF reading | Hybrid RAG assistant with validated citations or abstention |
| Informal “are we eligible?” guesses | Deterministic assessment over human-reviewed requirements |
| Ad-hoc checklists | Preparation workspace with finance, documents, and corrigendum reconciliation |

---

## Bidder journey

1. **Discover** — Browse and filter the public catalog (including GeM-oriented notices on the hosted app).
2. **Understand** — Ask the floating or full-screen assistant across one tender, selected documents, or wider catalog context; open cited pages.
3. **Qualify** — Complete business onboarding; run deterministic eligibility (EMD, turnover, exemptions) against reviewed rules.
4. **Prepare** — Track documents, financial obligations, and deadlines; reconcile when corrigenda invalidate prior work.
5. **Stay current** — Receive in-app notifications for saved-search matches, deadlines, and document changes.

---

## Product screenshots

### Production (live Vercel)

| Live sign-in | Live Explore tenders |
| :---: | :---: |
| ![Production sign-in](docs/competition/screenshots/19-production-sign-in.png) | ![Production Explore](docs/competition/screenshots/20-production-explore-tenders.png) |

*Captured 8 December 2026 against https://tenderpilot-india.vercel.app/. Google OAuth reports `available: true` on the hosted API.*

### Workspace gallery (synthetic demonstration data)

> **Label:** The following captures use **synthetic** account, tender, and assistant fixtures on local production builds unless noted. They demonstrate UI and workflows—not live production accuracy.

| Dashboard | Explore | Tender detail |
| :---: | :---: | :---: |
| ![Dashboard](docs/competition/screenshots/04-dashboard-desktop.png) | ![Explore](docs/competition/screenshots/07-explore-tenders-desktop.png) | ![Tender detail](docs/competition/screenshots/09-tender-detail-desktop.png) |

| AI assistant | Citations | Multi-document |
| :---: | :---: | :---: |
| ![Assistant](docs/competition/screenshots/11-assistant-desktop.png) | ![Citations](docs/competition/screenshots/13-assistant-citations.png) | ![Multi-document](docs/competition/screenshots/15-assistant-multi-document.png) |

| Mobile sign-in | Mobile dashboard | Profile avatar |
| :---: | :---: | :---: |
| ![Mobile sign-in](docs/competition/screenshots/02-sign-in-mobile.png) | ![Mobile dashboard](docs/competition/screenshots/05-dashboard-mobile.png) | ![Avatar editor](docs/competition/screenshots/16-profile-avatar-editor.png) |

More captures: [docs/competition/screenshots/](docs/competition/screenshots/README.md).

---

## Features

Verified against the current repository and hosted checks (8 Dec 2026).

| Area | Capabilities |
| --- | --- |
| Discovery | Tender search and filtering; list/card views; official source links |
| Personalization | Explainable recommendations; saved tenders; saved searches |
| Accounts | Email/password auth; **Google OAuth** (hosted status `available: true`); sessions; business onboarding and profiles |
| Media | Private **S3** avatar storage; Google picture restore |
| AI assistant | Floating launcher and full-screen `/assistant`; single-tender, multi-tender, selected-document, and catalog-scoped queries |
| Retrieval | Hybrid keyword + vector RAG (pgvector); evidence-backed citations; streaming responses; conversation history; abstention when unsupported |
| Eligibility | Deterministic assessment; EMD, turnover, and exemption analysis over reviewed requirements |
| Preparation | Bid workspace; financial obligations; document checklists; corrigendum reconciliation |
| Alerts | In-app notifications for matches, deadlines, and changes |
| Operations | GeM ingestion coordination, budgets, and admin monitoring (operator-gated live access) |
| UI | Responsive glassmorphism workspace; light/dark themes |

---

## Architecture

### 1. High-level system (hosted Hobby topology)

```mermaid
flowchart LR
  Bidder["Bidder browser"] --> Web["Next.js on Vercel<br/>tenderpilot-india"]
  Web --> API["FastAPI on Vercel Functions<br/>tenderpilot-api-eight"]
  Cron["Vercel Cron"] -->|"CRON_SECRET"| API
  API --> Neon[("Neon PostgreSQL + pgvector")]
  API --> Valkey[("Aiven Valkey")]
  API --> S3[("AWS S3 private objects")]
  API --> Gemini["Gemini · authorized"]
  API --> Google["Google OAuth"]
```

**Deployed today:** Vercel frontend + API, Neon, Valkey, S3, Gemini keys, Google OAuth.  
**Also supported locally / alternate hosts:** Celery worker + Beat for sub-daily automation.  
**Hobby limit:** serverless ingestion cron is daily—not continuous polling.

### 2. Document ingestion and indexing

```mermaid
flowchart LR
  Flags{"FETCH_DATA ∧ GEM_LIVE_AUTHORIZED"} -->|off| Stored["Serve / process stored PDFs only"]
  Flags -->|on| List["Budgeted listing coordination"]
  List --> Get["Bounded PDF GET<br/>bid or RA URL"]
  Get --> Put["Checksum-addressed S3 object"]
  Put --> Extract["Page text / tables"]
  Extract --> Index["Chunks · FTS · embeddings"]
```

Bid PDFs use `/showbidDocument/{id}`; reverse-auction PDFs use `/showradocumentPdf/{id}`. Live GeM HTTP remains **off** until operator authorization.

### 3. Multi-document RAG

```mermaid
flowchart LR
  Q["Authorized question"] --> Scope["Tender / document / catalog scope"]
  Scope --> KW["Keyword ranks"]
  Scope --> Vec["Compatible vector ranks"]
  KW --> RRF["Reciprocal Rank Fusion"]
  Vec --> RRF
  RRF --> Agent["PydanticAI tools"]
  Agent --> Val["Exact passage · version · page checks"]
  Val --> Out["Cited answer or abstention"]
```

### 4. Eligibility and bid preparation

```mermaid
flowchart LR
  Docs["Indexed clauses"] --> Cand["Model candidates"]
  Cand --> Review["Human requirement review"]
  Review --> Rules["Typed deterministic engine"]
  Profile["Business profile"] --> Rules
  Rules --> Assess["Findings · exemptions · actions"]
  Assess --> Prep["Checklist · finance · timeline"]
  Change["Corrigendum / profile / deadline"] --> Stale["Mark stale · reconcile"]
  Stale --> Prep
```

Judge-oriented diagrams: [docs/competition/architecture.md](docs/competition/architecture.md).

---

## Engineering results

### Phase 15 synthetic document evaluation

**Codex · 6 December 2026 IST · baseline `23cc8c7`+** · five fictional PDFs · offline/mock embeddings · real local extraction + PostgreSQL/pgvector.

| Metric | Result |
| --- | ---: |
| Evaluation questions | 54 (49 answerable + 5 designed negatives) |
| Hybrid Recall@5 | **56/56** expected references |
| Citation verification | **63/63** excerpts matched page, document, tender, version |
| Correct abstentions | **5/5** |
| Answerable evidence coverage | 49/49 |

Full write-up: [docs/architecture/phase-15-verification.md](docs/architecture/phase-15-verification.md).

> These results measure grounding on a **synthetic** corpus. They are **not** live production accuracy on real tenders or free-form Gemini answer quality.

### Broader verification (synthetic / disposable infra)

| Suite | Recorded result | Scope |
| --- | --- | --- |
| Backend offline | 136 passed | Phase 12 |
| Backend integration | 172 passed, 3 skipped | Disposable PostgreSQL + Valkey |
| Frontend | 53 Vitest passed | Phase 12 |
| Assistant support / abstain (earlier set) | 34/34 · 4/4 | After Phase 9 citation fixes |
| Eligibility | 52/52 overall · 0 false-positive eligibility | Phase 9 synthetic |
| Preparation readiness | 45/45 | Phase 10 synthetic |
| Catalog listing p50 | ~16–23 ms (1k–10k synthetic) | Local Docker bench |
| Migration rehearsal | Base↔head on disposable PG | Final repository audit |

Details: [docs/competition/evaluation.md](docs/competition/evaluation.md).

---

## Technology stack

| Layer | Choices (from repository dependencies) |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind-oriented styling, TanStack Query, next-themes, react-markdown, Zod · Node.js 24 |
| Backend API | Python 3.12, FastAPI, Uvicorn, SQLAlchemy asyncio, Pydantic v2, Alembic, httpx |
| Data | PostgreSQL + pgvector, asyncpg |
| Cache / jobs | Valkey/Redis, Celery (local and non-Hobby hosts) |
| Storage | AWS S3 via boto3; Pillow for avatars |
| Documents | pdfplumber / pypdf extraction path |
| AI | PydanticAI (Google/OpenAI extras), optional Gemini embeddings & generation |
| Auth | Argon2id, PyJWT, Google OAuth |
| Hosting | Vercel (frontend + serverless API), Neon, Aiven Valkey, AWS S3 |

---

## Built with Codex

TenderPilot was built for the **GeeksforGeeks × OpenAI Build with Codex** month-long challenge. **Codex is the sole AI coding agent for current development** ([AGENTS.md](AGENTS.md)).

| Journey | What Codex-driven work covered | Where to look |
| --- | --- | --- |
| Architecture & planning | Modular monolith, RAG/eligibility boundaries, serverless Hobby mode | [docs/decisions](docs/decisions/), Evidence Pack §7–9 |
| Implementation | Catalog → retrieval → eligibility → preparation → alerts → Vercel ingestion | Git history through `a63f831` |
| Debugging | Readiness budgets, citation filters, Gemini schema, RA PDF URLs, quota pauses | Evidence Pack §10 |
| Testing | Integration suites, Phase 15 corpus eval, judge nginx rehearsal | [evaluation.md](docs/competition/evaluation.md) |
| Automation | Budgeted GeM sync, serverless cron cycle, admin diagnostics | [gem-document-pipeline.md](docs/architecture/gem-document-pipeline.md) |

**Evidence:** [Competition Evidence Pack](docs/competition/evidence-pack.md) · [Evidence index](docs/competition/evidence-index/README.md) · [Attribution policy](docs/competition/coding-agent-attribution.md) · [Judge demo](docs/judge-demo.md)

Historical Phase 10 **Cursor** verification (and one citation accessible-name fix) remains disclosed separately and is **not** claimed as Codex-authored.

---

## Current project status

| Item | Status |
| --- | --- |
| Hosted frontend | **Live** — https://tenderpilot-india.vercel.app/ |
| Hosted backend | **Live** — health/ready `200` on https://tenderpilot-api-eight.vercel.app/ |
| Google OAuth | **Hosted available** (`/auth/google/status` → `{"available":true}`) |
| Neon + pgvector, Valkey, S3, Gemini wiring | **Hosted / configured** |
| Catalog, auth, assistant, eligibility, preparation, alerts | **Implemented**; core paths **locally verified** with synthetic data |
| Serverless ingestion mode | **Implemented** for Vercel Hobby cron + admin bounded runs |
| Automatic live GeM polling | **Not claimed as always-on** — requires `FETCH_DATA` + `GEM_LIVE_AUTHORIZED`; Hobby cron is daily |
| Email delivery for verify/reset | **Not production-verified** |
| Real-tender eligibility accuracy study | **Pending** |
| GitHub visibility | Confirm public before contest form submit |
| Repository license | **Not selected** — owner decision required |

---

## Run locally

For the isolated competition walkthrough, start with the [judge demo runbook](docs/judge-demo.md). It uses Docker Compose, nginx, HTTPS Basic Auth, synthetic bidders, and mock AI providers—**no Gemini key and no live GeM requests**.

For ordinary development, install Docker Compose, Python 3.12 and uv, Node.js 24 and npm, Make, and OpenSSL. From the repository root:

```sh
make setup
make infra-up
make migrate
```

In separate terminals:

```sh
make backend
make frontend
make worker      # when exercising background jobs
make scheduler   # when exercising Beat schedules
```

- Frontend: http://localhost:3000  
- API docs: http://localhost:8000/docs  

Visitors can explore the public catalog from `/` without an account. Returning sessions continue to onboarding or the workspace. Use `/sign-in` for direct access. The product guide lives at `/about`, published notices at `/tenders`, and the assistant at `/assistant` or in the floating panel.

The interface defaults to dark mode and remembers light, dark or system preferences. Use Ctrl/⌘ K to search. Dashboard counts link to their catalog filters and use seven calendar days in India, including today. The saved count shows a lower bound when the workspace returns its 20-item limit. [See the design audit and browser captures](docs/evidence/ux/README.md).

Deep setup, local data, and troubleshooting: [docs/development.md](docs/development.md).

---

## Stack tests and configuration

```sh
make test
make test-integration
make lint
make typecheck
make format
make build
```

Configuration: [docs/configuration.md](docs/configuration.md) · Gemini: [docs/architecture/gemini.md](docs/architecture/gemini.md) · Production env example: [backend/production.env.example](backend/production.env.example)

Use isolated local settings for migrations. Hosted backends should follow [docs/architecture/production-deployment.md](docs/architecture/production-deployment.md).

---

## Security and limits

- Public catalog, private account workflows, and the synthetic judge environment use separate access paths.
- Bidder data is account-owned; documents and AI candidates require review before driving deterministic assessments.
- TenderPilot is independent of issuing authorities. Eligibility and readiness are **advisory** and do not guarantee bid acceptance.
- Live GeM rights, production email delivery, and commercial licensing remain owner decisions.
- A repository-level license has **not** been established. Third-party notices remain in their source paths.

---

## GeM ingestion notes

Listing coordination, PDF acquisition, extraction, and indexing are implemented with budgets, leases, and admin diagnostics. **Live HTTP access stays disabled** until `FETCH_DATA` and `GEM_LIVE_AUTHORIZED` are explicitly enabled under approved limits.

- Serverless Hobby path: daily cron + admin “bounded run” (no permanent Celery).  
- Persistent worker/Beat path: supported for non-Hobby hosts.  
- Monitoring: protected ingestion UI and status APIs.

Runbook: [docs/architecture/gem-document-pipeline.md](docs/architecture/gem-document-pipeline.md) · Competition MVP narrative: [docs/evidence/build-with-codex.md](docs/evidence/build-with-codex.md)

---

## Documentation map

| Start here | What you get |
| --- | --- |
| [Evidence Pack](docs/competition/evidence-pack.md) | Competition narrative, case studies, live links |
| [Judge demo](docs/judge-demo.md) | Local HTTPS synthetic walkthrough |
| [Demo script](docs/competition/demo-script.md) | Four-minute feature narration |
| [Architecture diagrams](docs/competition/architecture.md) | System and pipeline diagrams |
| [Developer runbook](docs/development.md) | Setup, API, migrations, workers, troubleshooting |
| [Full-stack user journey](docs/architecture/full-stack-user-journey.md) | Google sign-in and account workflows |
| [GeM document pipeline](docs/architecture/gem-document-pipeline.md) | Acquisition, backfill, monitoring |
| [Document storage](docs/architecture/document-storage.md) | Local and S3 document storage |
| [Account avatars](docs/architecture/account-avatars.md) | Private pictures and Google restore |
| [Production deployment](docs/architecture/production-deployment.md) | Vercel, Neon, Valkey, S3, serverless ingestion |
| [Evaluation](docs/competition/evaluation.md) | Tests and synthetic benchmarks |
| [Final repository audit](docs/architecture/final-repository-audit.md) | Release verification and remaining issues |

Anchors preserved for existing deep links:

- <a id="local-preview-for-private-tender-records"></a>[Private preview](docs/development.md#local-preview-for-private-tender-records)
- <a id="tender-coverage-and-local-documents"></a>[Tender coverage and document worker](docs/development.md#tender-coverage-and-local-documents)
- <a id="ai-tender-intelligence"></a>[AI tender analysis](docs/development.md#ai-tender-intelligence)
- <a id="accounts-and-eligibility"></a>[Accounts and eligibility](docs/development.md#accounts-and-eligibility)
- <a id="populate-the-public-catalog"></a>[Populate the public catalog](docs/development.md#populate-the-public-catalog)

---

## Author

**Chinmay Mittal**  
Software Engineer | Full-Stack Developer

- Portfolio: https://www.chinmaymittal.dev/  
- GitHub: https://github.com/chinmay97531  

Codex is TenderPilot’s sole AI coding agent for current development. Historical tool attribution is preserved in [docs/competition/coding-agent-attribution.md](docs/competition/coding-agent-attribution.md).
