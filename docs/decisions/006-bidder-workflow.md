# ADR 006 · Evidence and operating boundaries

Retrospective synthesis by Codex, 15 December 2026, 744f9e8. This does not reconstruct original prompts or claim a dated decision meeting.

FastAPI and typed Python let API and worker use one rule implementation. Next.js and strict TypeScript validate responses at the UI boundary. The trade-off is two schema surfaces, exercised by API and frontend tests. See [monolith](001-modular-monolith.md), [PostgreSQL and pgvector](002-postgresql-pgvector.md), [PydanticAI](003-pydantic-ai.md), [Valkey and Celery](004-valkey-celery.md) and [configuration](005-cloud-independent-configuration.md).

Hybrid search preserves exact clause terms alongside semantic matches. Scoped pages and digest versions keep prior evidence identifiable. Candidate extraction requires explicit review before deterministic comparisons, at the cost of leaving unknowns visible. See [retrieval](../architecture/document-retrieval.md) and [private eligibility](../architecture/private-eligibility.md).

GeM limits favor resumable checkpoints and bounded head scans over full refreshes. Worker hosts can schedule frequent slices. The checked-in Vercel schedule allows only one daily trigger and depends on configured authorization, leases and time budgets. A successful slice cannot establish complete coverage. Separate readiness from liveness to surface cold database connections without revealing failures. See [production readiness](../architecture/production-readiness.md) and [GeM pipeline](../architecture/gem-document-pipeline.md).
