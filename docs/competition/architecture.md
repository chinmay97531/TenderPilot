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
