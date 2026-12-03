# ADR-003 Pydantic AI

**Status** Accepted

## Context

Future AI-assisted workflows will need typed inputs and outputs and configurable
providers.

## Decision

Use Pydantic AI for orchestration. Install the slim distribution for the
foundation and add provider extras when their integrations are implemented.
Expose provider, model, credential, timeout, and retry settings through
Pydantic Settings.

## Consequences

Startup and health checks can run without AI credentials. Future integrations
can select providers independently of domain logic and should define
evaluation cases before relying on generated output.
