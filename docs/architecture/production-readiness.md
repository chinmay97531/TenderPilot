# Phase 12 production readiness

Phase 12 started at Phase 11 commit `6ae2c74`. The release target is the
public catalog and account workspace plus a separate synthetic judge stack.
The existing private development catalog remains loopback-only. A working
local release does not establish that the normal app is ready for public
traffic or that the judge stack has been deployed.

## Audit and disposition

- **High — isolated data:** A warm recommendation page could retain a
  withdrawn tender, and profile recreation could reuse a page from its old
  profile. Correct the cache lifecycle and recheck catalog visibility. Do not
  expose private preparation metadata or withdrawn notice copy on ordinary
  account routes. Retain ownership checks on reports, assessments, histories
  and notifications. A judge gateway credential alone is not bidder identity.
- **High — startup safety:** Previously an API could appear ready without a
  usable signing key or HTTPS origin. Fail fast with process-specific
  configuration, sanitized errors and verified TLS for hosted dependencies.
  Keep the private preview disabled; prohibit mock or private document
  exposure through the standard public route. Keep service secrets out of
  the frontend runtime, build context and request logs.
- **High — incomplete account lifecycle:** No production verification or
  reset delivery exists. Production signup is closed and unsupported reset
  requests do not acknowledge delivery. Existing or operator-provisioned
  accounts can sign in. Public self-enrollment remains a deployment blocker.
- **High — background delivery:** Bounded scans could repeatedly visit the
  same batch; pre-Phase-11 saves did not get watches. Add bounded progress and
  baseline legacy saves in `0014_alert_scan_progress`. Celery Beat must be
  launched separately. Check scheduled work and broker health independently
  of HTTP readiness.
- **High — external data and model authorization:** No approved live GeM
  source or rights to redistribute its documents have been established. Keep
  live ingestion off. Do not enable external AI transmission or paid fallbacks.
  Free quotas and rate limits do not prove billing is off. Judge mode has
  no provider credentials and uses the labeled offline assistant with only
  synthetic evidence.
- **Medium — hosted dependencies:** Rendering, API, worker/Beat, document
  bytes, and PostgreSQL have distinct runtime requirements. The existing
  document adapter is local; `STORAGE_BACKEND=s3` is not a shipped adapter.
  Worker and API need access to the same private durable filesystem when
  that workflow is deployed. Keep hosted startup and migrations unverified
  until run against an approved target.
- **Medium — aggregate abuse controls and edge policy:** Never trust a browser
  `X-Forwarded-For`. Behind the workspace bridge, a peer bucket may be shared
  across real people. Retain subject-based limits and fail closed for account
  rate-limit store failures. Choose and test the required edge limits and
  trusted proxy policy on the actual topology before open enrollment.
- **Low — version references:** Historical verification remains in its
  original guides. Use the new benchmark for catalog workloads; the Phase 11
  one-tender measurement is not a scale baseline.

## Feature boundaries

Published metadata is not a license to redistribute linked documents.
Authorized real documents and operator-only requirement review remain in
the local private preview. Production account routes serve only the account's
business declarations and saved state. Generic public scoring never grants
eligibility. Only reviewed requirements can drive deterministic assessments,
and only the preparation checklist/readiness engine determines completion.
The assistant can explain those results; it cannot decide them. It must
abstain when evidence is missing and verify quotes against the current,
tender-scoped evidence. No profile declarations or financial records may be
sent to a provider merely to answer a tender question.

The judge stack is separate: synthetic notices, PDFs, citations, fixtures and
account data only; no operator imports/review mutations, no production or
development credentials, and no outbound model traffic. The gateway is the
only published service. The backend accepts only its allowlisted routes
through a server-side credential in demo mode. Saved searches and alerts
keep their existing account ownership.

## GeM activation checklist

1. Establish written permission, accepted terms, responsible contact, exact
   scope, allowed listing pagination, quotas, timing, authentication and
   retained fields. Confirm metadata, deep links, documents, staging,
   redistribution and AI transmission separately.
2. Obtain an authorized feed or export; validate normalization, stable IDs,
   timestamps, pagination boundaries, duplicate/corrigendum handling,
   resumption, freshness, retry delays, failure alerts and expiry using
   sanitized local fixtures first. Monitor gaps instead of promoting a
   partial source as complete. Never bypass source controls.
3. Use documented [local import and snapshot paths](../development.md#populate-the-public-catalog)
   or the synthetic judge fixture for a demonstration. The GeM connector's
   dry-run still contacts the source: it is not an offline test.
4. After authorization and a reviewed operational change, test the approved
   connector with staging credentials and a session-affine database connection
   for its advisory lock. Configure the allowed scheduler, attribution and
   withdrawal policy before activating. None of those live steps are part of
   this release.

See the [Neon runbook](neon-release.md), [deployment guide](deployment.md),
and [synthetic benchmark](production-performance.md) for reproduction.

## Local verification completed in Phase 12

Observed on the Phase 11 baseline `6ae2c74` plus Phase 12 worktree changes:

- Process-specific production validation, closed public signup, and
  unavailable recovery/verification delivery without acknowledging send.
- Alert scan progress migration `0014_alert_scan_progress`, fair parent and
  saved-search paging, legacy watch baseline, withdrawn/private cache and
  projection handling.
- Disposable migration rehearsal (empty and populated) through head, including
  Phase 10→11→12 upgrade/rollback checks via
  `./scripts/test-integration.sh --migrations`.
- Real-broker Celery probe and Beat-published `dispatch_alerts` after worker
  restart, with PostgreSQL recovery retries.
- Synthetic judge demo packaging (`docker-compose.demo.yml`, seed/advance,
  gateway Basic Auth). Owner workflow and two-account isolation verified by
  ASGI integration tests; browser walkthrough covered catalog, evidence search
  UI, owner dashboard/notifications/searches, stale preparation with
  corrigendum, eligibility including the reusable-packaging manual review, and
  a second bidder with empty searches/notifications. Official `nginx:1.28.3-alpine`
  could not be pulled in this environment; the verified loopback HTTPS path
  used a disposable Python gateway stand-in in `.verification/` that injects
  the same host/proto/gateway headers. Rebuild with the Compose nginx service
  once the image is available.
- Synthetic benchmarks at 1,000 and 10,000 tenders recorded in
  [production-performance.md](production-performance.md). No measured index
  change was applied beyond the already-shipped alert progress work.

## 21-point handoff

Local readiness means the checks below were exercised on disposable local
resources. Public deployment readiness requires separate approvals, secrets,
hosting, and live-source authorization that were intentionally not performed.

1. Public app, private development preview, and judge demo remain separate.
2. Production API rejects unsafe signing keys, non-HTTPS origins, weak TLS, and
   development-only switches.
3. Production self-enrollment is closed; forgot/resend do not claim delivery.
4. Operator provisioning can create a verified bidder without overwriting.
5. Ownership and authorization cover profiles, conversations, assessments,
   preparation/reports, saves, searches, alerts, and documents.
6. Gemini/live connectors stay off for verification; demo uses labeled mock
   providers only.
7. Alert dispatch progresses beyond a single batch and preserves dedup/locks.
8. Recommendation cache invalidates on withdrawal/privacy and profile recycle.
9. Worker and singleton Beat start paths are documented and locally verified.
10. Migration rehearsal passed empty-to-head and populated Phase 10→11→head.
11. Neon runbook exists; Neon itself was not connected or migrated.
12. Judge demo Compose isolates PostgreSQL, Valkey, and document storage.
13. Gateway authentication gates the demo; upstreams stay off the public net
    in the intended Compose topology.
14. Seed/advance are repeatable for the fictional tender and corrigendum.
15. Two-account isolation holds for saves, notifications, and report links.
16. Browser walkthrough confirmed glass UI navigation, evidence search, owner
    workspace, stale preparation, and second-account emptiness.
17. Synthetic 1k and 10k workloads were measured; dispatch remains the main
    cost center.
18. Offline backend 136 passed; integration 172 passed / 3 skipped; frontend
    53 passed; eligibility/preparation/phase9 evaluations matched all cases;
    Ruff, mypy, ESLint, Prettier, and the frontend production build passed.
19. Free-tier hosting candidates were compared honestly; none provide a verified
    always-on ₹0 full stack. Compose on an existing machine is the demo path.
20. No external deployment, billing signup, live GeM/Gemini traffic, staging,
    commit, or push was performed.
21. Remaining blockers for public launch: email delivery for enrollment/recovery,
    approved GeM rights and feed, hosted durable storage/worker topology, and
    explicit deployment approval.
