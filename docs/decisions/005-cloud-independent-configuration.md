# ADR-005 Cloud-independent configuration

**Status** Accepted

## Context

Local development and future hosting providers differ in credentials,
networking, TLS policy, and process limits.

## Decision

Use environment configuration and portable containers. Keep hostnames, provider
credentials, and storage settings outside application logic. Support separate
database URLs for application and migration traffic.

## Consequences

Deployments can change endpoints and credentials without source edits. Each
environment needs to supply compatible services, TLS trust, network access,
and appropriately scoped credentials.
