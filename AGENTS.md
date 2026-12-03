# TenderPilot development guide

## Architecture

- Keep frontend and backend in this monorepo. The backend is a modular monolith
  and the Celery worker is a separate process sharing the backend code.
- Put HTTP entrypoints under `backend/app/api/v1/endpoints/`. Keep business
  rules in their modules and persistence and external adapters at clear boundaries.
- Use async SQLAlchemy sessions for API database operations. Scope sessions and
  transactions to the operation that owns them. Run Alembic explicitly.
- Use PostgreSQL, pgvector, and Valkey through their existing interfaces.
  Coordinate provider-specific changes with the deployment guide.

## Development

- Use Python 3.12 and uv, and Node.js 24 with npm.
- Use `npm install` for local frontend dependencies and `npm ci` for CI and
  production builds. Include `frontend/package-lock.json` in dependency changes.
- Run `make setup`, `make infra-up`, and `make migrate`.
- Start components with `make backend`, `make frontend`, and `make worker`.
- Use `make lint`, `make format`, `make typecheck`, `make test`, and
  `make test-integration` as appropriate. Keep dependency lockfiles in sync.
- Keep async paths free of blocking I/O. Use strict TypeScript, typed Python,
  accessible components, and the `@/` alias for cross-directory frontend imports.

## Testing and security

- Exercise normal application entrypoints and cover relevant failure paths.
  Use disposable integration services through `make test-integration`.
- Keep real credentials out of Git, build contexts, logs, error responses,
  browser-visible environment, and task payloads.
- Keep CORS narrowly scoped to the deployed frontend origins. Prefer verified
  service TLS for hosted connections and use separate migration privileges.
- Keep health responses free of internal exception details.

## Working conventions

- Follow the requested development phase and keep unrelated changes out of
  edits and commits. Reuse existing modules and add abstractions only when
  they remove real complexity.
- Document configuration changes in the environment examples and README.
  Update architectural records when a decision changes and describe the
  consequences for local development and deployment.
- Report the checks actually run and distinguish verified runtime behavior
  from deployment options and future product work.
