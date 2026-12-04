# TenderPilot feature status

**Baseline** 3 December 2026 IST, checkout `a73a380`. Requirements come from
the end-to-end platform brief, the [implementation plan](IMPLEMENTATION_PLAN.md),
and the approved public redesign and prototype brief. [Audit findings](PLATFORM_AUDIT.md)

## Status and evidence

**Fully functional** means the stated capability works within its present
scope and has relevant evidence. **Partially implemented** means some required
behavior or integration is missing. **Frontend only** and **backend only**
identify an implemented layer without its counterpart. **Mocked** means the
screen uses illustrative data or local-only actions. **Broken** marks observed
failure of an implemented path or current operational boundary. **Not
implemented** means no working capability or partial implementation was found.

Evidence is independent of status. **HTTP** means requests to this checkout's
running backend, including deliberately degraded dependencies. **Fixture**
means the real Next.js application used an isolated catalog fixture. **Unit**
includes pytest and Vitest cases. **Snapshot** means parsing a saved official
page, without a database write. **Static** means code, configuration, or SQL
inspection. **Historical** means earlier repo evidence. **Blocked** means
current service-dependent behavior could not be reproduced.

| Capability | Status | Evidence and boundary | Findings |
| --- | --- | --- | --- |
| Free anonymous public discovery | Partially implemented | Real landing, search, and detail routes are wired to the live API. Live Compose verified anonymous browse and real catalog results. Coverage is limited to one issuer capture. | TP-001, TP-004 |
| Public landing, latest tenders, and instructional/resources sections | Fully functional | Fixture verified latest entries and guidance. The route uses the upstream catalog API and a live request to the landing page succeeded. | TP-001 |
| Separate public About, Contact, beginner guide, Privacy and Terms pages | Not implemented | Static. Landing has guidance and official source links. No separate routes or published policies. | TP-021 |
| Explore keyword search and tender reference lookups | Fully functional | Live HTTP verified exact reference search and the combined filters. The integration suite exercised PostgreSQL keyword search. | TP-001, TP-012 |
| Semantic search and hybrid retrieval | Not implemented | Static. pgvector extension DDL is present. No vector column, embeddings, or search endpoint. | TP-018 |
| Region, city, department, category, source, value, EMD, publication, close date, status, and MSME filters | Partially implemented | Static API contract and wired controls; fixture covers interaction and validation states. Source notices lack several corresponding fields. | TP-005, TP-012 |
| Sorting, shareable filters, filter removal, list and card views | Fully functional | Fixture and unit verify URL state and frontend-only view selection. Static API supports sorting. | TP-012 |
| Stable API pagination and UI navigation | Partially implemented | Live API returned seven real records across three pages without overlap. Fixture verified UI controls. Paging under concurrent edits remains unverified. | TP-001, TP-012 |
| Tender details, official sources, deadline, and deposit fields | Fully functional | Live PostgreSQL, API, and Next.js detail rendering passed. Fixture also exercised absent-data rendering. | TP-001, TP-005 |
| Missing tender detail HTTP response | Broken | Live upstream API returned 404. Next.js rendered a not-found page with status 200. | TP-029 |
| Published documents and official linkouts | Fully functional | Live detail exposed document links. Two official links yielded PDF bytes, with one complete download. In-app retrieval and file storage are absent. | TP-006 |
| Tender-specific technical, eligibility, financial, required document, and terms extraction | Not implemented | Static. The public detail page links to published source material. | TP-018 |
| Corrigenda | Partially implemented | Static model and public response plus fixture rendering. No adapter actually synchronizes formal corrigenda. | TP-006 |
| Public AI summary and eligibility controls | Not implemented | Static public unavailable states. No live summary or eligibility analysis endpoint. | TP-018, TP-019 |
| NICSI issuer-specific GeM snapshot ingestion | Partially implemented | Live import persisted seven real notices. Replay changed zero rows. Collection and broader source coverage remain manual. | TP-001, TP-004 |
| Direct GeM portal ingestion, automated source pagination, incremental source checkpoints | Not implemented | Static. Operator supplies visible NICSI pages. File-level observation timestamps and replay exist. | TP-004 |
| CPPP, IREPS, AAI source adapters | Not implemented | Static. Source policy assessment exists and no adapter modules were found. | TP-004 |
| Tender deduplication, stale snapshot guard, change fingerprints | Backend only | Live SQL confirmed no duplicates after replay. The integration tests covered revisions and stale observations. | TP-001, TP-007 |
| Background ingest task, broker, Redis result, and Beat configuration | Partially implemented | The Compose probe worked. A host worker and Beat ran a scheduled import against containerized Valkey and PostgreSQL. No Compose Beat service. | TP-001, TP-008 |
| Ingestion job history, retry, and operational visibility | Backend only | Static job table, states, and limited retry configuration. No UI/API operations surface or orphan reconciliation. | TP-007, TP-020 |
| Database migrations, catalog relational models, full-text index | Backend only | Offline and live migration, downgrade and re-upgrade, model drift check, and pgvector operator passed. | TP-001, TP-011, TP-012 |
| Liveness, readiness, OpenAPI, structured request IDs | Fully functional | HTTP verified liveness, OpenAPI, normal request IDs, and healthy/degraded readiness. Schema readiness and the preflight request ID gap remain. | TP-011, TP-014 |
| Current local production Compose execution | Fully functional | Docker recovered after an initial daemon failure. All five services ran, browser-facing catalog HTTP returned real data, and the worker probe passed. Hosted execution is separate. | TP-001 |
| Local dependency bootstrap and builds | Partially implemented | The current host lacked uv on PATH and its existing npm install lacked native SWC. The locked npm install and production build passed in a clean copy. | TP-002, TP-003 |
| Login, registration, session management, logout | Mocked | Fixture confirms opt-in auth screens. Form controls are disabled. No live account, token, or session endpoints. | TP-016 |
| Business profile, individual applicants, onboarding | Mocked | Fixture and unit verify representative local choices and navigation. No account API, storage, or profile completion. | TP-016 |
| Authenticated dashboard, account navigation, settings | Mocked | Browser checked gallery navigation and command palette. Dashboard metrics are labeled examples. Public preferences persist independently. | TP-016, TP-017 |
| Saved tenders and personalized recommendations | Mocked | Separate sample screens with static fixtures. No saves, ranker, or profile-driven queries. | TP-017 |
| PDF retrieval service, type/size validation, OCR, document chunks | Not implemented | Static. Official links and configured storage mode are the available pieces. | TP-018 |
| AI provider execution, embeddings, extracted requirements and summaries | Not implemented | Static plus runtime configuration present but provider, models, and key unset. No provider call path. | TP-018, TP-022 |
| Eligibility rules, requirement explanations, citations and next actions | Mocked | Sample eligibility panel in gallery. No rules service, persisted assessment, or verified supporting citations. | TP-019 |
| Document vault, upload, secure access, verification, reuse and deletion | Mocked | Preview filter/list/grid interactions verified in unit tests. Uploads and private access are absent by design. | TP-023 |
| Bid workspaces, status, deadlines, checklist progress, notes | Mocked | Local sample task interactions verified. No authenticated workspace persistence, notes, or live status changes. | TP-023 |
| Pre-submission audit, evidence-linked findings and remediation | Mocked | Example findings rendered in independent preview. No live risk engine or document evidence. | TP-024 |
| Document-grounded AI assistant, chat history, streaming, copy and citations | Mocked | Static example dialogue and citation, disabled composer. No retrieval, generation, stream, write, or actual citation. | TP-019 |
| Deadline, corrigenda, document, or analysis notifications and preferences | Mocked | Gallery displays fictional alerts. No real scheduler for notifications, subscriptions, or preferences. | TP-025 |
| Protected operations dashboard and administrative job controls | Not implemented | Static. Job rows and worker probe exist but no role or admin route. | TP-020 |
| Glass theme, accessible navigation, layout, cards and dialogs | Fully functional | Browser, unit, and prior screenshot evidence. Current audit identified accessibility coverage gaps rather than claiming conformance. | TP-013 |
| Preview shell and review deployment gate | Frontend only | Fixture HTTP verifies disabled and unknown routes and all opt-in pages. Gallery examples are independent from data services. | TP-026 |
| Automated bid submission, payments, subscriptions and paywalls | Not implemented | Deliberately excluded by the original product brief. | No issue |
| Vercel/AWS/Neon deployment and security/performance readiness | Partially implemented | Static options and Dockerfiles, local validation evidence. Hosted delivery, capacity benchmarks, and security sign-off are pending. | TP-001, TP-009, TP-010, TP-015, TP-027 |
| OpenAPI, project documentation, and challenge evidence | Partially implemented | HTTP OpenAPI and tracked documentation exist. Full platform evidence and official eight-stage rubric remain pending. | TP-028 |
