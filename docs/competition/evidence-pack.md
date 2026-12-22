# TenderPilot — Codex Evidence Pack

**22 December 2026 · Codex · 9494fd0 plus local edits** · [Start here](JUDGE_START_HERE.md) · [Implementation and limits](implementation-progress.md#terminal-upgrade) · [Before and after](screenshots/README.md#local-terminal) · [Four additional trials](model-selection.md#terminal-transfer-study) · [Local measurements](performance.md#terminal-measurements) · [Reproduction](automation.md#terminal-workflows). This Markdown pack supersedes the frozen HTML and PDF for this candidate. The release and submission remain with the owner.

[OpenAI Model Evaluation & Reasoning-Effort Study](model-evaluation.md) · [PDF](model-evaluation.pdf)

**22 December 2026 · Codex · 8107186 plus local changes** · [Execution ledger](execution.md) · [Catalog benchmark](performance.md#catalog-and-cache-follow-up) · [Field study](evaluation/README.md#expanded-field-sample--22-december-2026--codex--8107186-plus-changes) · [Trial protocol](model-exercises.md#transfer-exercise--22-december-2026--codex--8107186-plus-changes). This is a follow-up to the published baseline. There is no submission receipt or workshop date in the repository.

**16 December 2026 · Codex · 8c66fc4 + local changes** · [Judge start](JUDGE_START_HERE.md) · [Observed session](optimization-session.md) · [Measured dispatch improvement](performance.md#controlled-dispatch-study) · [Three-document pilot](evaluation/README.md) · [Model trial controls](model-exercises.md) · [Release inventory](submission-checklist.md#publication-review). The earlier snapshots below describe prior releases. The hosted demo is reachable. Public GitHub now includes the prior audit. This optimization pass remains local.

## Evidence by topic

**15 December 2026 · Codex · `744f9e8` with working changes**

[Historical index](evidence-index/README.md) · [Ledger](codex-sessions.md) · [Model selection](model-selection.md) · [Effort](model-selection.md#task-records) · [Lifecycle](lifecycle-matrix.md) · [Capabilities](lifecycle-matrix.md#capability-fit) · [Human input](lifecycle-matrix.md#human-decisions) · [Debugging](debugging-case-studies.md) · [Automation](automation.md) · [Progress](implementation-progress.md) · [Review](final-review.md)

[Start the judge tour](demo/judge-walkthrough.md) · [Watch the recording](demo/assets/tour.mp4) · [Review bidder logic](bidder.md) · [Investigate catalog freshness](freshness.md) · [Recompute evaluation scores](evaluation/README.md) · [Compare performance](performance.md) · [Read the scorecard](final-scorecard.md) · [Remaining actions](submission-checklist.md#release-procedure)

## Historical snapshots

The HTML and PDF exports describe earlier builds.


**GeeksforGeeks × OpenAI · Build with Codex · Month-long challenge**  
**Original production snapshot** · 8 December 2026 IST · `a63f831` (main)

**Earlier local verification by Codex** · 15 December 2026 IST · working tree based on `a428277`

**Latest local verification by Codex** · 15 December 2026 IST · `744f9e8` plus working changes. [Judge tour](demo/judge-walkthrough.md) · [Recorded walkthrough](demo/assets/tour.mp4) · [Test results](final-review.md) · [Offline metrics](evaluation/report.md) · [Performance](performance.md) · [Internal rubric assessment](final-scorecard.md). The following production snapshot predates this work.

**Audit update** · [Completion audit](final-review.md#completion-audit) · [Checklist](submission-checklist.md). Four project-scoped thread records show `gpt-6.3-astra` at `medium` on 15 December. These are thread settings. Historical configuration, per-turn overrides and cross-model comparisons are unavailable. The [eight-stage trace](lifecycle-matrix.md) uses working labels for the six middle stages. The [attribution record](coding-agent-attribution.md) distinguishes the Phase 10 contributions. The [demo](demo/judge-walkthrough.md) uses scripted answers and exported assessments. Real-document quality remains unknown.

**Builder:** Chinmay Mittal · Solo submission

| Live product | URL |
| --- | --- |
| Frontend | https://tenderpilot-india.vercel.app/ |
| Backend API | https://tenderpilot-api-eight.vercel.app/ |
| GitHub | https://github.com/chinmay97531/TenderPilot |

**Quick verification (8 Dec 2026):** API `GET /api/v1/health` → `200 {"status":"ok"}`; `GET /api/v1/ready` → `200 {"status":"ready"}`; public Explore catalog → `200` with live GeM notices.

---

## 1. Cover and project identity

**TenderPilot** is an AI-assisted workspace that helps Indian MSMEs and first-time government bidders move from a public tender notice to a preparation plan—with citations back to the source document.

It combines:

- public tender discovery (GeM-oriented catalog),
- multi-document AI Q&A with validated citations,
- reviewed eligibility guidance with deterministic rule evaluation,
- bid-preparation checklists that survive corrigenda,
- recommendations and deadline alerts.

**Stack (production):** Next.js 16 (Node.js 24) frontend on Vercel · FastAPI backend on Vercel Functions · Neon PostgreSQL + pgvector · Aiven Valkey · private AWS S3 · Google OAuth / email auth · Gemini for authorized generation and embeddings · serverless ingestion cron (no permanent Celery on Hobby).

**Competition artifacts:** this Evidence Pack · [Evidence index](evidence-index/README.md) · [Screenshot gallery](screenshots/README.md) · [Submission readiness](submission-readiness.md) · [AGENTS.md](../../AGENTS.md)

---

## 2. Executive summary

Government bidding fails early when notices, PDFs, corrigenda, and eligibility rules stay disconnected. TenderPilot closes that gap with a single authenticated workflow: discover → ask with evidence → assess eligibility → prepare the bid → watch for changes.

**Claims recorded at the December 8 snapshot**

| Claim | Status | Proof |
| --- | --- | --- |
| Live frontend and API | **Production verified** | Vercel URLs above; health/ready 200 |
| Public GeM catalog browsing | **Production verified** | Explore page lists GeM references (e.g. `GEM/2026/R/…`) |
| Auth, profiles, S3, Neon, Valkey, Gemini wiring | **Implemented + hosted** | [Production deployment](../architecture/production-deployment.md); Phase 15 hosted dependency checks |
| Cited assistant + hybrid retrieval | **Locally verified** (synthetic + offline corpus) | [Evaluation](evaluation.md); Phase 8–9 & 15 reports |
| Deterministic eligibility + preparation | **Locally verified** | Phase 9–10 reports |
| Budgeted / serverless GeM ingestion | **Implemented**; live runs **operator-gated** | Commits `5afdd37`, `a63f831`; [build-with-codex MVP path](../evidence/build-with-codex.md) |
| Corpus scale (operator Neon DB) | **Operator-verified snapshot** | ~1,040 GeM tenders · ~1,020 stored PDFs · embeddings drain in progress (Gemini free-tier daily cap) |

**Five-minute judge path:** open the live Explore catalog → open this pack’s architecture diagrams → skim lifecycle table → review one debugging case study → open GitHub history and AGENTS.md.

---

## 3. Problem statement and customers

**Problem.** First-time and small bidders must reconcile listing metadata, multi-page PDFs, amendments, and personal capability before deciding whether to bid. Portals publish notices; they do not guide a bidder through cited requirements, personal fit, and preparation continuity when documents change.

**Customers**

- MSME owners and first-time GeM / government bidders,
- small bid desks that need faster triage with audit trails,
- operators who need bounded, observable ingestion—not unbounded scraping.

**Why it matters.** Missed clauses, outdated corrigenda, and informal eligibility guesses create wasted bids and compliance risk. TenderPilot keeps answers and readiness tied to document versions the bidder can open.

---

## 4. Competitor analysis and differentiation

| Alternative | Strength | Gap vs TenderPilot |
| --- | --- | --- |
| Issuer / GeM portals | Authoritative notices and PDFs | No personal eligibility workspace, cited Q&A, or corrigendum-aware checklist |
| Aggregators (e.g. TenderTiger listings/alerts) | Broad discovery and alerts | Not an evidence-grounded preparation system with deterministic assessment |
| Generic chatbots on PDFs | Fast answers | Weak provenance; no versioned requirements or stale-workspace reconciliation |

**Differentiation:** integrated path from **catalog → cited clause → reviewed requirement → personal assessment → preparation checklist → alerts**, with source adapters and budgets so a licensed feed can replace the MVP GeM connector later ([GeM access study](../GEM_DATA_ACCESS.md)).

*Positioning statement—not a claim of market share or feature parity audits of every competitor product.*

---

## 5. Product capabilities

| Capability | User outcome | Verification |
| --- | --- | --- |
| Explore tenders | Search/filter public notices; open official source links | **Production** Explore page |
| Accounts & profiles | Email auth, sessions, business profile, avatars | Implemented; Google OAuth when client credentials set ([auth](../architecture/authentication.md), [avatars](../architecture/account-avatars.md)) |
| Document pipeline | Acquire → store (S3) → extract → chunk → embed (pgvector) | Integration tests + operator corpus; serverless cron for Hobby |
| AI assistant | Multi-document Q&A with page citations or abstention | Synthetic evaluations; Gemini path optional/authorized |
| Eligibility | Candidate extraction + human review + deterministic rules | Phase 9 synthetic suite |
| Bid preparation | Checklist, evidence register, finance/timeline, reconciliation | Phase 10 local + browser |
| Recommendations & alerts | Explainable ranking, saved searches, deadline/change notices | Phase 12 local + Beat |
| Admin ingestion | Budgets, diagnostics, bounded run / drain controls | UI + API (`a63f831`) |

Screenshots: [screenshots/](screenshots/) — production Explore capture plus labeled **synthetic** workspace captures.

---

## 6. System architecture

### 6.1 Runtime topology (production Hobby)

```mermaid
flowchart LR
  User["Bidder browser"] --> Web["Next.js · Vercel<br/>tenderpilot-india"]
  Web --> API["FastAPI · Vercel Functions<br/>tenderpilot-api-eight"]
  Cron["Vercel Cron · daily"] -->|"Bearer CRON_SECRET"| API
  API --> Neon[("Neon PostgreSQL + pgvector")]
  API --> Valkey[("Aiven Valkey")]
  API --> S3[("AWS S3 private docs")]
  API --> Gemini["Gemini · authorized only"]
  API --> Google["Google OAuth · optional"]
```

Persistent Celery worker/Beat are supported for non-Hobby topologies; Hobby uses `INGESTION_EXECUTION_MODE=serverless` ([production deployment](../architecture/production-deployment.md)).

### 6.2 Document intelligence

```mermaid
flowchart LR
  Notice["Listing / reference"] --> Acquire["Budgeted acquisition"]
  Acquire --> Store["Immutable PDF · S3"]
  Store --> Extract["Page text / tables"]
  Extract --> Index["Chunks + FTS + embeddings"]
  Index --> Assist["Cited assistant"]
  Index --> Elig["Eligibility candidates"]
```

Judge-oriented diagrams also live in [architecture.md](architecture.md).

---

## 7. Development lifecycle (Understand → Automate)

Official month-long challenge: build across **eight lifecycle stages from Understand to Automate**, submit a public GitHub repo with history + `AGENTS.md`, a Codex Evidence Pack of stages/models used, and a live URL or runnable release. Judging weights: Lifecycle 30 · Capability 25 · Reasoning 20 · Craft 15 · Originality 10.  
Sources: [Build with Codex](https://www.geeksforgeeks.org/build-with-codex) · [Access / challenge brief](https://www.geeksforgeeks.org/build-with-codex-access-code).

**Note:** the public pages name the continuum endpoints (Understand → Automate) and the five weights; they do **not** publish the exact eight stage titles. Rows below are **project evidence categories** along that continuum—not invented official stage names. Map to the starter-kit labels when your invite provides them.

| Continuum | What was done | Models / tools | Evidence |
| --- | --- | --- | --- |
| Understand | MSME bidding pain; GeM access constraints | Research + Codex planning | [GEM_DATA_ACCESS.md](../GEM_DATA_ACCESS.md), [build-with-codex.md](../evidence/build-with-codex.md) |
| Scope | Modular monolith, uv/npm, AGENTS boundaries | Codex + owner constraints | [AGENTS.md](../../AGENTS.md), [decisions/](../decisions/) |
| Design | Auth, retrieval, eligibility, serverless ingestion | Architecture ADRs | [architecture docs](../architecture/), [competition architecture](architecture.md) |
| Implement | Catalog → RAG → eligibility → preparation → alerts → Vercel | Codex primary; see attribution | Git history `8ba937a`…`a63f831` |
| Verify | Pytest, Vitest, synthetic evals, Chromium walkthroughs | Codex verification and historical Phase 10 results | [evaluation.md](evaluation.md) |
| Debug | Readiness timeouts, citation filters, Gemini schema, RA PDF URLs | Codex sessions | §10 case studies |
| Release | Judge nginx rehearsal; hosted Vercel + Neon + Valkey + S3 | Codex packaging + owner deploy | [release-verification.md](release-verification.md), live URLs |
| Automate | Budgeted GeM sync, serverless cron cycle, ingestion admin | Codex | `5afdd37`, `d8e3d83`, `a63f831` |

Workshop checkpoints (**Explain · Diagram · Test · Fix · PR**) are separate live-session artifacts; this pack covers the month-long build.

---

## 8. Codex prompts, sessions, and outputs

Codex is the **sole AI coding agent for current TenderPilot development** ([AGENTS.md](../../AGENTS.md), [attribution](coding-agent-attribution.md)). Git authorship alone does not prove tool identity; the rows below cite repository-backed session records.

### 8.1 Representative Codex prompts (paraphrased for sharing)

1. Validate the GeM listing/CSRF contract **without** bypassing access controls; keep acquisition budgeted and observable.  
2. Measure Neon/Valkey latency before changing readiness budgets; keep diagnostics sanitized.  
3. Keep candidate extraction separate from **approved** eligibility rules; use Decimal-safe finance checks.  
4. Run a Gemini smoke test on **synthetic** data with a ₹0 billing cap; fix structured-output rejection.  
5. Build an offline preparation workspace that reconciles corrigenda without losing owner notes.  
6. Add serverless ingestion for Vercel Hobby (no Celery Beat) with lease-protected bounded cycles.  
7. Use `/showradocumentPdf/` for reverse-auction PDFs; keep bid PDFs on `/showbidDocument/`.  
8. Add ingestion failure diagnostics and safe multi-run admin controls for demos.

### 8.2 Session-linked outputs

| Date (IST) | Baseline | Outcome |
| --- | --- | --- |
| 5 Dec 2026 | `1fcd2c1` | Competition packaging; independent citation a11y re-check; integration/frontend tests ([audit](../architecture/final-repository-audit.md)) |
| 5 Dec 2026 | Phase 13 | Docs reorganization, publication risk review, nginx judge rehearsal ([publication-audit](publication-audit.md)) |
| 6 Dec 2026 | `23cc8c7`+ | Phase 15 document-intelligence verification on Neon/S3/Valkey config; synthetic PDF corpus Recall@5 / citation checks ([phase-15](../architecture/phase-15-verification.md)) |
| 5–7 Dec 2026 | `23cc8c7`→`a63f831` | GeM acquisition, serverless mode, RA PDF fix, ingestion diagnostics |

### 8.3 Eligibility flag for organizer review

Codex rechecked the Phase 10 citation link on 5 December 2026. The initial checks and accessible-name fix are excluded from Codex credit. See [coding-agent-attribution.md](coding-agent-attribution.md). Confirm with GeeksforGeeks whether disclosure is required and whether it affects eligibility before final submission.

---

## 9. Engineering decisions and trade-offs

| Decision | Choice | Trade-off |
| --- | --- | --- |
| Backend shape | Modular monolith + optional worker | Simpler deploy; scale workers later |
| Vectors | pgvector beside OLTP | One operational database; watch Neon cold starts |
| Cache/broker | Valkey (Aiven in prod) | Celery needs compatible broker semantics |
| AI orchestration | PydanticAI + exact citation validation | Slower answers; fewer hallucinations |
| Eligibility | Deterministic engine after human-reviewed requirements | Needs review workflow; not fully automatic advice |
| Hosting | Vercel Hobby + serverless ingestion | Daily cron only; no always-on worker |
| GeM access | Gated flags + budgets; study official routes first | No unbounded scrape; coverage depends on authorization |
| Embeddings | Gemini free tier | Daily request caps; drain must honor RetryInfo |

---

## 10. Debugging and problem-solving case studies

### A. Cloud readiness vs cold Neon

**Symptom:** `SELECT 1` ~6.3 s; readiness 503 ~5 s.  
**Fix:** Concurrent checks, separate connect/query/readiness budgets, pool reuse, sanitized diagnostics.  
**Evidence:** [deployment.md](../architecture/deployment.md)

### B. Citations dropping valid clauses

**Symptom:** Packaging/inspection answers failed support checks; missing synonym.  
**Fix:** Stable RRF tie-break, scoped matching, disqualification synonym.  
**Result:** 34/34 factual support + 4/4 abstentions on the synthetic set.  
**Evidence:** [document-retrieval](../architecture/document-retrieval.md), [private-eligibility verification](../architecture/private-eligibility.md#verification-and-limitations)

### C. Gemini nested schema HTTP 400

**Symptom:** Structured extraction rejected by provider.  
**Fix:** Smaller provider envelope; full backend validation retained.  
**Evidence:** [gemini.md smoke](../architecture/gemini.md#phase-95-smoke-results)

### D. Reverse-auction PDF `invalid_pdf`

**Symptom:** RA documents fetched via bid URL path.  
**Fix:** `showradocumentPdf` for `/R/` references (`8856ed5`).  
**Evidence:** Git history; ingestion diagnostics (`a63f831`)

### E. Serverless without Celery

**Symptom:** Hobby cannot run permanent Beat/worker.  
**Fix:** `INGESTION_EXECUTION_MODE=serverless`, cron + admin bounded cycle, leases (`5afdd37`).  
**Evidence:** [production-deployment](../architecture/production-deployment.md#vercel-serverless-api-hobby)

### F. Embedding free-tier exhaustion

**Symptom:** 429 `EmbedContentRequestsPerDayPerProjectPerModel-FreeTier`.  
**Fix:** Parse Google `RetryInfo`; pause Valkey quota key for the stated window; scheduled drain script.  
**Evidence:** `backend/app/ai/gemini_quota.py`; operator drain log under `backend/local-data/drain_embeddings.log` (local operator artifact, not published secrets)

---

## 11. Retrieval, citations, and deterministic eligibility

**Retrieval.** Keyword + semantic ranks fused with Reciprocal Rank Fusion; version- and embedding-profile filters; exact passage/page validation; abstain when unsupported ([document-retrieval](../architecture/document-retrieval.md)).

**Eligibility.** Models may propose candidates; humans approve requirements; typed deterministic rules (including Decimal finance and exemptions) produce findings; assessments go stale on profile/source/deadline change ([private-eligibility](../architecture/private-eligibility.md)).

**Preparation.** Checklist + evidence register + reconciliation by stable requirement ID across corrigenda ([bid-preparation](../architecture/bid-preparation.md)).

---

## 12. Testing, evaluation, and benchmarks

### Local regression checks · 15 December 2026

Codex checked the working tree based on `a428277`. The GeM backfill test now holds a committed serverless lease across sessions, checks that a competing worker makes no download, and verifies that processing resumes after release. The duplicate-invocation test now uses the isolated database fixture.

Gemini tests verify that a rate limit schedules a retry without another immediate request, while a rejected request stays terminal. Separate clients distinguish a provider response from a shared Valkey pause and check the remaining retry window.

| Local check | Result |
| --- | --- |
| `make test` | Backend 183 passed, 54 skipped. Frontend 85 passed across 27 files. |
| `make test-integration` | 234 passed, 3 skipped, 0 failures on disposable PostgreSQL, pgvector and Valkey. |
| `make lint` | Ruff, ESLint and formatting passed. All six frontend formatting warnings cleared. |
| `make typecheck` | mypy passed for 144 source files. Next.js route types and TypeScript passed. |
| `npm run build` | Next.js production build passed. |
| `make build` | Docker built the API, worker, scheduler and frontend images. |

The integration run includes the offline backend tests. Two live AI checks require explicit opt-in and one demo check requires a dedicated seeded database. The Gemini simulation raised a Pydantic AI deprecation warning about the HTTP client. No external AI calls or deployment were part of this verification.

### Historical benchmarks

Earlier synthetic results from [evaluation.md](evaluation.md) remain listed below.

| Suite | Result | Scope |
| --- | --- | --- |
| Backend offline | 136 passed | Phase 12 |
| Backend integration | 172 passed, 3 skipped | Disposable PG/Valkey |
| Frontend | 53 Vitest passed | Phase 12 |
| Hybrid Recall@5 | 0.961 (Phase 8); Phase 15 offline corpus 56/56 expected refs | Synthetic labels |
| Assistant support / abstain | 34/34 · 4/4 | After Phase 9 fixes |
| Eligibility | 52/52 overall · 0 false-positive eligibility | Synthetic |
| Preparation readiness | 45/45 · 0 false-positive `checklist_completed` | Synthetic |
| Catalog p50 listing | ~16–23 ms (1k–10k synthetic) | Local Docker bench |

**These are not live production accuracy claims.** Gemini live smoke used a no-billing project with operator confirmation.

---

## 13. Automation and ingestion architecture

```mermaid
flowchart TD
  Flags{"FETCH_DATA ∧ GEM_LIVE_AUTHORIZED"} -->|no| Serve["Serve stored docs only"]
  Flags -->|yes| Coord["Coordinate listing / budgets"]
  Coord --> Lease["Serverless or worker lease"]
  Lease --> Acquire["Bounded PDF GETs"]
  Acquire --> S3Store["Checksum-addressed S3"]
  S3Store --> Extract["Extract / index / analyze"]
  Extract --> Admin["Admin diagnostics + failure codes"]
```

- Bid PDFs: `/showbidDocument/{id}` · Reverse auctions: `/showradocumentPdf/{id}`  
- Daily request / batch / byte budgets; failure breakdown for demos  
- MVP vs licensed-feed strategy: [build-with-codex.md](../evidence/build-with-codex.md)  
- **Do not claim continuous live GeM polling on Hobby**—cron is daily; flags remain operator-controlled.

Operator snapshot (8 Dec 2026, application DB): ~1,040 GeM tenders, ~1,020 stored acquisitions; index/embed backlog subject to Gemini daily quota.

---

## 14. Production deployment evidence

| Layer | Service | Evidence |
| --- | --- | --- |
| Web | Vercel · `tenderpilot-india.vercel.app` | HTTPS 200 on `/tenders`; `/` → `/sign-in` |
| API | Vercel · `tenderpilot-api-eight.vercel.app` | `/api/v1/health` & `/ready` → 200 |
| DB | Neon PostgreSQL + pgvector | Ready check; Phase 15 hosted connect |
| Cache | Aiven Valkey (`rediss://`) | Ready check; Phase 15 PING |
| Objects | AWS S3 `us-east-2` private bucket | Phase 15 `GetBucketLocation` |
| Auth | Cookie sessions + optional Google OAuth | [authentication.md](../architecture/authentication.md) |
| AI | Gemini key server-side | Configured; quota-aware transport |
| Ingestion | Serverless cron + admin run | `backend/vercel.json` + docs |

Full runbook: [production-deployment.md](../architecture/production-deployment.md).

---

## 15. Product screenshots

### Production (live)

![Production Explore tenders](screenshots/20-production-explore-tenders.png)

*Live Explore catalog (8 Dec 2026) showing GeM notices on Vercel.*

![Production sign-in](screenshots/19-production-sign-in.png)

*Live sign-in shell on Vercel.*

### Synthetic / local workspace (clearly labeled)

| View | Desktop | Mobile |
| --- | --- | --- |
| Sign-in | ![](screenshots/01-sign-in-desktop.png) | ![](screenshots/02-sign-in-mobile.png) |
| Dashboard | ![](screenshots/04-dashboard-desktop.png) | ![](screenshots/05-dashboard-mobile.png) |
| Explore | ![](screenshots/07-explore-tenders-desktop.png) | ![](screenshots/08-explore-tenders-mobile.png) |
| Tender detail | ![](screenshots/09-tender-detail-desktop.png) | ![](screenshots/10-tender-detail-mobile.png) |
| Assistant | ![](screenshots/11-assistant-desktop.png) | ![](screenshots/12-assistant-mobile.png) |
| Citations | ![](screenshots/13-assistant-citations.png) | |
| Multi-document | ![](screenshots/15-assistant-multi-document.png) | |
| Profile avatar | ![](screenshots/16-profile-avatar-editor.png) | |

Full index: [screenshots/README.md](screenshots/README.md).

**Still to capture manually:** Google OAuth consent, authenticated production dashboard, eligibility, bid prep, notifications, admin ingestion, production mobile Explore.

---

## 16. Security and responsible AI

- Argon2id passwords; rotating refresh; host-only HTTP-only cookies; same-origin write checks  
- Account isolation for saves, reports, conversations (tested with synthetic users)  
- Private S3 documents; short-lived signed access  
- Gemini behind server keys, Valkey request budgets, and quota pause  
- Assistant **abstains** without supporting citations  
- Eligibility is **guidance**—human review of requirements; not automated legal advice  
- `FETCH_DATA` / `GEM_LIVE_AUTHORIZED` default off until authorized  
- Secrets excluded from Git and Docker contexts ([publication-audit](publication-audit.md))

---

## 17. Limitations and roadmap

**Known limitations**

- Repository private at the original snapshot. Anonymous access confirmed on 15 December at 744f9e8. The new work is local.
- Exact eight official lifecycle stage titles not listed on the public GfG pages.  
- Hobby cron ≠ continuous ingestion; large PDF/index work may span invocations.  
- Gemini free-tier embedding/generation caps; backlog drains after reset.  
- Email delivery for verification/reset not production-verified.  
- No published real-tender eligibility accuracy study.  
- Confirm Phase 10 disclosure requirements with the organizer.

**Roadmap**

1. Public repo + license decision  
2. Finish embedding drain after quota reset  
3. Production screenshots for authenticated flows  
4. Licensed/official data partnership beyond MVP GeM connector  
5. Persistent worker tier if product traffic requires sub-daily automation  

---

## 18. Links and supporting evidence

| Resource | Link |
| --- | --- |
| Live app | https://tenderpilot-india.vercel.app/ |
| Live API | https://tenderpilot-api-eight.vercel.app/ |
| GitHub | https://github.com/chinmay97531/TenderPilot |
| AGENTS.md | [../../AGENTS.md](../../AGENTS.md) |
| Evidence index | [evidence-index/README.md](evidence-index/README.md) |
| Readiness report | [submission-readiness.md](submission-readiness.md) |
| Evaluation | [evaluation.md](evaluation.md) |
| Attribution | [coding-agent-attribution.md](coding-agent-attribution.md) |
| Official challenge | https://www.geeksforgeeks.org/build-with-codex |
| Challenge brief | https://www.geeksforgeeks.org/build-with-codex-access-code |

**Suggested public submission link (after publishing the candidate):**
`https://github.com/chinmay97531/TenderPilot/blob/main/docs/competition/evidence-pack.md`

---

*End of Evidence Pack · TenderPilot · Build with Codex*
