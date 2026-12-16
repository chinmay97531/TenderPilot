# TenderPilot development guide

## Workspace and permissions

- Work independently inside the TenderPilot repository. Resolve absolute paths and symlink targets first. Get explicit approval before reading or changing anything outside the repository, including personal files, credentials, unrelated repositories and system settings. Ask before changing global configuration or installing system-wide dependencies.
- Within the assigned scope, read, create, edit, rename and delete project files, install project dependencies and run commands, scripts, tests, linters, formatters, migrations and builds. Diagnose failures, fix causes and verify until complete or genuinely blocked.
- Follow sandbox, OS and security controls. Ask before actions requiring extra permissions, risking irreversible loss or involving significant decisions outside the task. Do not access or change production data or infrastructure without explicit authorization.
- Follow the requested phase. Preserve user changes and unrelated work. Reuse existing modules and add abstractions only when they reduce complexity.

## Docker

- Use Docker and Compose independently within active permissions. Build images, start, stop and restart project containers, inspect logs and configuration, execute commands, run migrations and tests, troubleshoot and manage project containers, networks, images and volumes.
- Get explicit approval before modifying unrelated Docker resources, mounting unauthorized host directories, running global cleanup or deleting persistent database volumes.

## Git and attribution

- Read-only Git commands are allowed. Get explicit authorization before staging, creating, switching or deleting branches, merging, rebasing, resetting, discarding changes, creating pull requests or releases, or changing Git configuration or remotes.
- **Never run `git commit` or `git push`.** The user owns commits and pushes.
- Use Codex as the sole AI coding agent for new work. Preserve accurate historical tool attribution. Label new Codex verification with its own date and repository revision.

## Architecture and security

- Keep the frontend and backend in this monorepo. The backend is a modular monolith. Celery workers run separately and share the backend code.
- Keep HTTP entrypoints under `backend/app/api/v1/endpoints/`, business rules in their modules and persistence and external adapters at clear boundaries.
- Use async SQLAlchemy for API operations. Scope sessions and transactions to the owning operation. Keep blocking I/O out of async paths. Run Alembic explicitly.
- Use existing PostgreSQL, pgvector and Valkey interfaces. Coordinate provider changes with the deployment guide. Document configuration changes in environment examples and README. Update architectural records when decisions change, including local and deployment consequences.
- Never expose or commit secrets. Keep them out of build contexts, logs, errors, browser-visible environment and task payloads. Print environment values only when necessary and safe.
- Restrict CORS to deployed frontend origins. Prefer verified service TLS for hosted connections and use separate migration privileges. Keep internal exceptions out of health responses.

## Development and completion

- Use Python 3.12 with uv and Node.js 24 with npm. Use `npm install` locally and `npm ci` for CI and production builds. Keep lockfiles synchronized, including `frontend/package-lock.json` for frontend dependency changes.
- Use typed Python, strict TypeScript, accessible components and the `@/` alias for cross-directory frontend imports.
- Run `make setup`, `make infra-up` and `make migrate`. Start components with `make backend`, `make frontend` and `make worker`.
- Exercise normal entrypoints and failure paths. Run relevant lint, formatting, type, test and build checks with `make lint`, `make format`, `make typecheck`, `make test` and disposable `make test-integration` as appropriate. Review the final diff, verify existing functionality and fix regressions.
- Summarize changed files, commands, checks, tests, build results and blockers. Distinguish verified behavior from deployment options and future work. Suggest a commit message.
