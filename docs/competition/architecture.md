# TenderPilot architecture for judges

## Overall system

```mermaid
flowchart LR
  Judge["Judge browser"] -->|"HTTPS Basic Auth"| Gateway["nginx demo gateway"]
  Gateway --> DemoWeb["Next.js synthetic demo"]
  DemoWeb -->|"Server-side demo token and bidder session"| DemoAPI["FastAPI demo allowlist"]
  DemoAPI --> DemoDB[("Isolated PostgreSQL and pgvector")]
  DemoAPI --> DemoCache[("Isolated Valkey")]
  DemoBeat["Optional demo Beat"] --> DemoCache
  DemoCache --> DemoWorker["Optional demo worker"]
  DemoWorker --> DemoDB
  Browser["Regular browser"] --> Web["Next.js App Router"]
  Web --> API["FastAPI public, account and gated preview routes"]
  API --> DB[("PostgreSQL and pgvector")]
  API --> Valkey[("Valkey")]
  Beat["Celery Beat"] --> Valkey
  Valkey --> Worker["Celery worker"]
  Worker --> DB
```

The demo uses the same application with a narrow route allowlist, separate
data, mock providers, and internal networks. The ordinary private preview
has its own authorization path. [Demo security](../judge-demo.md#boundaries)

## Tender document pipeline

```mermaid
flowchart LR
  Notice["Tender and document reference"] --> Import["Authorized acquisition or operator-supplied local PDF"]
  Import --> Version["Versioned original and hash"]
  Version --> Extract["Bounded PDF extraction"]
  Extract --> Pages["Extracted pages, tables and OCR-needed status"]
  Pages --> Queue["Selected document-version index job"]
  Queue --> Chunks["Stable, page-linked chunks"]
  Chunks --> Lexical[("PostgreSQL full-text index")]
  Chunks --> Embed["Offline mock or authorized embedding provider"]
  Embed --> Vectors[("Provider- and dimension-scoped vectors")]
```

[Document processing](../architecture/document-processing.md) · [Retrieval](../architecture/document-retrieval.md)

## Hybrid retrieval and assistant

```mermaid
flowchart LR
  Question["Authorized tender question"] --> Scope["Tender and current-version filters"]
  Scope --> Lexical["Keyword ranks"]
  Scope --> Semantic["Compatible vector ranks"]
  Lexical --> RRF["Reciprocal Rank Fusion"]
  Semantic --> RRF
  RRF --> Agent["PydanticAI tender-scoped tools and evidence selection"]
  Agent --> Validate["Validate exact passage, chunk, version and page"]
  Validate --> Answer["Cited answer or abstention"]
```

The demo uses the mock provider. The optional real Gemini path has separate
permissions and shared rate/quota controls. [Assistant](../architecture/tender-assistant.md) · [Gemini](../architecture/gemini.md)

## Reviewed requirement extraction

```mermaid
flowchart LR
  Clauses["Authorized indexed clauses"] --> Candidates["Offline or authorized Gemini candidates"]
  Candidates --> Exact["Typed validation and exact-source checks"]
  Exact --> Review["Protected administrator review"]
  Review --> Revision["Versioned reviewed requirements and exemptions"]
  Review --> Pending["Unresolved or rejected candidates"]
```

## Deterministic eligibility

```mermaid
flowchart LR
  Revision["Current reviewed revision"] --> Engine["Typed deterministic rules"]
  Profile["Account-owned profile"] --> Engine
  Sources["Coverage and document versions"] --> Engine
  Engine --> Outcome["Findings, applicable exemptions and cited actions"]
  Outcome --> History["Saved assessment and stale-state detection"]
```

[Review and assessment design](../architecture/private-eligibility.md)

## Preparation and reconciliation

```mermaid
flowchart LR
  Assessment["Owned assessment and reviewed rules"] --> Plan["Checklist, evidence register, finance and timeline"]
  Plan --> Status["Deterministic readiness and personal report"]
  Change["New source, deadline, corrigendum or profile change"] --> Stale["Mark workspace stale"]
  Stale --> Reassess["Run the current assessment"]
  Reassess --> Reconcile["Reconcile by stable requirement ID"]
  Reconcile --> Plan
  Reconcile --> History["Retain prior revision and notes"]
```

[Bid preparation](../architecture/bid-preparation.md)

## Recommendations and notifications

```mermaid
flowchart LR
  Preferences["Profile preferences, saves and saved searches"] --> Rank["Explainable ranking and reason codes"]
  Catalog["Visible, open catalog candidates"] --> Rank
  Rank --> Validate["Cache and visibility revalidation"]
  Validate --> Dashboard["Owned dashboard"]
  Beat["Celery Beat"] --> Broker["Valkey broker"]
  Broker --> Scan["Celery alert scan"]
  State["Saved watches, search pages, dates and corrigenda"] --> Scan
  Scan --> Persist["Locked scan progress and idempotent writes"]
  Persist --> Inbox["Account-owned in-app inbox"]
```

[Recommendations and alerts](../architecture/recommendations-alerts.md)

## Hosted application and bidder workflows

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

**Recorded on 8 December:** Vercel frontend + API, Neon, Valkey, S3, Gemini keys, Google OAuth.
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

### 5. Corrigendum processing

```mermaid
flowchart LR
  Version["New source version"] --> Stale["Flag stale assessment"]
  Stale --> Review["Review changed clauses"] --> Assess["Reassess"]
  Assess --> Compare["Compare checklist versions"] --> Action["Preserve progress and recheck tasks"]
  Version --> Scan["Scheduled alert scan"] --> Notice["Deduplicated in-app notice"]
```

## Anonymous terminal · 22 December 2026 · Codex · 9494fd0 plus local edits

The [judge tour](../../frontend/src/app/judge/page.tsx) uses local state, the historical IIT Kanpur rule set and browser-generated reports. It neither delegates to the authenticated assistant nor queues work. Original source pages load only on request. The [engineering explorer](../../frontend/src/app/engineering/page.tsx) consumes a [checked export](../../scripts/competition/dashboard.py) of public records. Earlier /judges, /real and /demo paths remain available.

The regular homepage reads the server-side overview once. It renders even when the API fails. The separate signed-in reader checks publication and session rights on every request. Literal text search is bounded and uses page results. Only an explicit action requests a signed inline PDF. Published pages retain a text fallback. Private account work never enters the anonymous tour.

The Next 16 and React 19 frontend keeps existing Tailwind and Lucide components. The [lazy-loaded shader](../../frontend/src/features/terminal/liquid.ts) uses native WebGL. The theme, keyboard controls and static SVG work independently of graphics acceleration. Local JetBrains Mono uses the [SIL Open Font License](https://github.com/JetBrains/JetBrainsMono/blob/master/OFL.txt). [Lucide licensing](https://lucide.dev/license) · [Tailwind license](https://github.com/tailwindlabs/tailwindcss/blob/main/LICENSE) · [Next lazy loading](https://nextjs.org/docs/app/guides/lazy-loading).
