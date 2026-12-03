# ADR-002 PostgreSQL and pgvector

**Status** Accepted

## Context

Tender data will be relational. Future document search may need vector queries.

## Decision

Use PostgreSQL with asynchronous SQLAlchemy and enable pgvector through Alembic.
Use UUIDs for future entity identifiers and timezone-aware UTC timestamps.
Apply migrations explicitly with a migration connection that may differ from
the API connection.

## Consequences

Application data and future vector data can share a transactional database.
Hosting options must support the extension. Choose vector dimensions and indexes
once an embedding model, corpus size, and retrieval requirements are known.
