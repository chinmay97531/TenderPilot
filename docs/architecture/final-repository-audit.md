# Final repository audit

December 5, 2026. Reviewed the TenderPilot worktree based on `1fcd2c1`.
Runtime checks used disposable local services and synthetic data.

## Findings and fixes

| Finding | Resolution |
| --- | --- |
| The isolated migration runner replaced its database URLs but still loaded the application's dotenv and inherited settings. Unrelated hosted settings could fail validation before the local rehearsal started. | The test runner now provides explicitly isolated Alembic settings and requires a loopback `tenderpilot_test` target without URL query overrides. The ordinary CLI still loads and validates deployment settings. See [test runner](../../scripts/test-integration.sh), [fixture](../../backend/tests/release_migration_fixture.py), and [Alembic environment](../../backend/alembic/env.py). |
| Production validation accepted spellings of the Valkey certificate mode that the async Redis client rejects before connecting. | Validate the spelling supported by each client, document the portable `required` value, and cover early rejection with a sanitized regression test. See [settings](../../backend/app/core/config.py), [configuration tests](../../backend/tests/test_config.py), and [deployment guide](deployment.md). |
| A cache write helper had only a test caller. | Remove the helper and exercise the real Redis client with the same round-trip and TTL assertions. See [cache client](../../backend/app/core/cache.py) and [integration test](../../backend/tests/test_integration.py). |
| Local logs and Finder metadata could enter Docker build contexts. | Exclude those files and local audit and data directories from both contexts. Preserve existing caches and evidence in the workspace. See [backend ignore rules](../../backend/.dockerignore) and [frontend ignore rules](../../frontend/.dockerignore). |
| The Phase 10 report distinguishes the original checks and citation-link fix from the later Codex verification. | Current instructions name Codex as the sole coding agent. Keep the documented credit and record subsequent verification independently. See [attribution and competition remediation](../competition/coding-agent-attribution.md). |

## Verification

| Area | Observed result |
| --- | --- |
| Migration chain and schema | One head at `0014_alert_scan_progress`. Base-to-head migration, empty downgrade to base, populated upgrades from `0012` through `0013` to head, and rollback and re-upgrade passed on PostgreSQL with pgvector. Alembic reported no new upgrade operations at every head consistency check. Existing synthetic tenders, users, saves and preparation records survived as asserted. The rollback across `0013` intentionally dropped alert data created by that revision. Previously applied revision files were preserved. |
| Backend, database and cache | `sh scripts/test-integration.sh` finished with 173 passes, three opt-in skips and one PydanticAI deprecation warning. The skipped pytest cases require live Gemini, external retrieval evaluation or a separately seeded demo environment. The suite exercised startup, PostgreSQL and pgvector queries, readiness, Valkey round trip and TTL, local ingestion, and a worker task published by Beat. Ruff lint and format checks and mypy passed. |
| Frontend | ESLint, Next.js route type generation, TypeScript, Prettier, all 53 Vitest cases, and the webpack production build passed. Tests cover workspace routing and API contracts, error and loading behavior, and the citation's accessible name. The production build enumerated the public, development, account and preview routes. |
| Chromium | Independent walkthrough of the synthetic preparation workspace verified sign-in, profile selection, eligibility, checklist updates, deadlines, finances, readiness, citation navigation, the offline assistant and report export. The corrigendum triggered reconciliation while preserving the owner's note. A second account's request for the first account's report returned 404. The workspace fit 390 px and 1440 px viewports without horizontal overflow. No page errors or hydration warnings appeared in the inspected preparation session. |
| Dependencies | `uv lock --check --offline` passed. Offline re-exports matched both checked-in requirements files after excluding the generated command header. Docker reused the `npm ci` layer for the existing lockfile. |
| Judge release | Development and demo Compose configuration validation passed. Both application images built from a clean source snapshot with the worktree fixes. The official nginx image enforced Basic Auth over verified local HTTPS. Both synthetic accounts signed in, saved-tender isolation held, and the repeated seed and advance workflow produced the expected owner notification. API, PostgreSQL and Valkey reported healthy. The Celery worker and Beat came up. |
| Links and working tree | Checked 209 relative Markdown link targets and ran `git diff --check`. Reviewed repository files and hidden configuration, excluding generated dependencies, caches, local data and private dotenv values. |
| Secret review | Scanned current repository text and reachable Git blobs for common key shapes and inline credentials. Flagged strings were local or synthetic fixtures. This pattern-based check has limited coverage. Local environment files were excluded from the scan and from Git and build contexts. |

Two overlapping runs encountered local service timeouts, including a PostgreSQL
recovery response. The final integration rerun ran separately and passed with
the original test assertions and timeouts.

Security review covered session cookies and refresh revocation, same-origin
mutation checks, account and profile ownership, development and judge route
gates, private document access, and source document URL handling. Tests used
local fixtures and simulated upstream responses. Hosted credentials, live
providers and third-party procurement rights remain outside these results.

## Remaining items

- The PydanticAI 2.x Google provider emits a deprecation warning for the
  HTTPX client used by the shared quota transport. Before moving to PydanticAI
  3, migrate the transport and revalidate shared request limits, quota pause,
  TLS and the offline wire contract.
- The browser runner reported that its Chromium installation lagged its
  stable patch level. Browser verification used loopback fixtures only.
- The verified release target is the isolated nginx judge stack. Public
  account enrollment and recovery still need email delivery. Hosted worker
  topology and durable storage still require deployment verification. GeM
  automated retrieval still depends on approved access and permitted reuse.
- Competition eligibility for the Phase 10 work remains subject
  to the organizer's rules. Preserve the [original Phase 10 credit](bid-preparation.md)
  and record any organizer guidance alongside the submission. Repository
  visibility, licensing and publication remain owner decisions.
