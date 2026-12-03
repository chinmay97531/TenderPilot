# ADR-004 Valkey and Celery

**Status** Accepted

## Context

Document and ingestion jobs will need independent execution, and the API will
need an asynchronous cache.

## Decision

Use Valkey through the Redis protocol for the cache, Celery broker, and probe
results. Configure JSON messages, time limits, retry defaults, UTC, and late
acknowledgement. Separate cache, broker, and result data in local development.

## Consequences

Local development needs only one Valkey process. Deployments may allocate
separate instances. Jobs that use late acknowledgement must be safe to replay
and should explicitly classify transient errors before retrying.
