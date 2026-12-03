# ADR-001 Modular monolith

**Status** Accepted

## Context

Tender ingestion, discovery, and eligibility will share data and need room to
evolve while the domain is established.

## Decision

Use one FastAPI application with domain modules and shared infrastructure in one
repository. Keep API routing, persistence, and external adapters at explicit
boundaries. Run the Celery worker independently from the same Python codebase.

## Consequences

A single backend release and database schema simplify early development. Modules
should own their domain rules and minimize cross-module imports. Keep the worker's
deployment and resource allocation independent of HTTP traffic.
