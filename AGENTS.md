# TenderPilot development guide

## Autonomous execution and workspace boundaries

- Treat the TenderPilot repository root as the authorized workspace. Resolve
  absolute paths and symlink targets before file operations. Get explicit user
  approval before reading, creating, modifying, or deleting files outside the
  workspace, including unrelated repositories, personal files, system settings,
  and credentials. Get approval before changing global configuration or
  installing system-wide dependencies.
- Work independently within the assigned scope without routine confirmations.
  Read, create, edit, rename, and delete project files as needed. Run terminal
  commands, scripts, tests, linters, formatters, migrations, and builds, and
  install project-specific dependencies when needed.
- Diagnose errors, fix their causes, and validate changes. Continue until the
  task is complete and verified or genuinely blocked.
- Ask for approval when additional permissions are required, an operation
  crosses the workspace boundary or risks irreversible data loss, or a
  significant decision falls outside the assigned task. Follow sandbox, OS,
  and security controls throughout.

## Docker

- Use Docker and Docker Compose independently for routine TenderPilot work
  within the active permission controls. Build images, start, stop, or restart
  project containers, inspect logs and configuration, execute commands inside
  containers, and manage project containers, networks, images, and volumes.
  Run migrations and tests in containers and troubleshoot failures as needed.
- Get explicit approval before modifying unrelated Docker resources, mounting
  unauthorized host directories, running global Docker cleanup, or deleting
  persistent database volumes.

## Git and GitHub

- Read-only Git commands are permitted, including `git status`, `git diff`,
  `git log`, `git show`, `git branch --list`, and `git remote -v`.
- Get explicit authorization before staging with `git add`, creating,
  switching, or deleting branches, merging or rebasing, resetting or
  discarding changes, creating pull requests or releases, or changing Git
  configuration or remote repositories.
- Leave all commits and pushes to the user. Never execute `git commit` or
  `git push`. Suggest a commit message in the completion summary.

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
- Never expose or commit secrets, including API keys, passwords, tokens, and
  private environment values. Keep them out of build contexts, logs, error
  responses, browser-visible environment, and task payloads. Print environment
  values only when necessary and safe.
- Keep CORS narrowly scoped to the deployed frontend origins. Prefer verified
  service TLS for hosted connections and use separate migration privileges.
- Keep health responses free of internal exception details.

## Working conventions

- Use Codex as the sole AI coding agent for new TenderPilot work. Preserve
  accurate tool attribution in historical evidence and label any new Codex
  verification with its own date and repository revision.
- Follow the requested development phase. Preserve existing user changes and
  unrelated work. Reuse existing modules and add abstractions only when they
  remove real complexity.
- Document configuration changes in the environment examples and README.
  Update architectural records when a decision changes and describe the
  consequences for local development and deployment.

## Completion and reporting

- Review the final changes, run relevant tests, linting, and build checks,
  verify that existing functionality still works, and fix regressions caused
  by the task before reporting completion.
- Summarize the changes and files created or modified, the commands and checks
  actually run, test and build results, remaining issues or blockers, and a
  suggested commit message. Distinguish verified runtime behavior from
  deployment options and future product work.
