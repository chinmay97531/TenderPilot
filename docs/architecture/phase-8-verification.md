# Phase 8 verification

## Changes and evidence

The [account design](authentication.md) covers registration, Argon2id,
short-lived JWTs, refresh rotation, reuse detection, session revocation,
CSRF protection, and recovery tokens. The [profile design](business-profiles.md)
covers resume and edit behavior, registration availability, decimal finances,
experience, capabilities, and certification claims. The
[eligibility design](eligibility-engine.md) and [reviewed rule format](eligibility-rule-model.md)
cover public evidence release, deterministic matching, exemptions, composite
rules, assessment reuse and invalidation, recommendations, and tracking.

The migration `0008_accounts_eligibility` adds
`users`, `user_sessions`, `used_refresh_tokens`, `account_tokens`,
`business_profiles`, `saved_tenders`, `eligibility_releases`,
`eligibility_assessments`, and `checklist_progress`.
Profile sections and assessment outputs use validated JSONB. The migration
adds foreign keys, uniqueness constraints and lookup indexes for the new
tables. Existing tender data and publication flags were preserved.

## Automated validation

| Check | Result |
| --- | --- |
| Python 3.12 backend suite with disposable PostgreSQL and Valkey | 112 passed, including account session, recovery, profile, ownership, checklist, staleness, and private visibility tests |
| Ruff and mypy | Lint and formatting checks passed. mypy reported zero issues across 78 source files. |
| Frontend tooling | ESLint, TypeScript and Prettier checks passed. |
| Frontend tests | 37 passed, including account client and same-origin bridge regressions. |
| Alembic on disposable PostgreSQL | Upgrade, rollback to `0007_ai_intelligence`, re-upgrade and both drift checks passed. |
| Existing development PostgreSQL | Additive upgrade and schema consistency check passed. |
| Production Docker images | Backend built from the locked uv environment. Frontend built with npm ci and an explicit public API base URL. |
| Synthetic eligibility evaluation | 15 profiles, 20 of 20 rule outcomes, 15 of 15 overall outcomes, 20 of 20 citations, three exemptions and three unknown-data cases. Zero false-positive or false-negative overall outcomes. The local evaluation took approximately 1.2 ms. |
| Real GeM privacy | 100 existing records remained private and zero were public. A separate authorized loopback preview reached private document and analysis routes. Public lookup of an existing private tender returned 404. |

The backend integration fixtures cover independent users, bypass attempts
against the preview boundary, reused refresh tokens, expired recovery codes,
owner-scoped assessment and checklist operations, and repeated and stale
assessments. Existing document-processing and AI unit and integration
tests ran in the same suite. The [evaluation report](eligibility-evaluation.md)
describes the synthetic cases and their limits.

## Browser workflow

Chromium used an isolated PostgreSQL and Valkey pair and a synthetic public
water-pump tender with reviewed requirements. The browser registered an
account, signed in, returned to the intended tender, and saved all nine
onboarding steps. An initial assessment displayed an experience blocker
and an Udyam-backed EMD exemption. The run opened the gaps, saved the tender,
updated checklist progress, and edited the relevant experience declaration.
The original assessment became stale. Recalculation showed
`potentially_eligible`, and the dashboard listed the synthetic opportunity.

The workflow ran at 1440 × 900, 768 × 1024 and 390 × 844. The tablet
and mobile checks asserted that the page fit the viewport horizontally.
Sanitized screenshots of the gaps, roadmap and checklist are in
`local-data/phase8-verification/screenshots/`. They contain synthetic data
and are excluded from Git. The completed run reported no uncaught browser
or hydration errors.

## Reproduce the checks

Use the [README](../development.md#accounts-and-eligibility) to configure
local authentication, run the services, create a synthetic account, and
migrate. Run the disposable integration checks and the frontend checks
from the repository root:

```sh
make test-integration
cd backend
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy app
.venv/bin/python -m app.modules.evaluate_eligibility
cd ../frontend
npm run lint
npm run typecheck
npm test
npm run format:check
cd ..
docker build -t tenderpilot-phase8-backend:verification backend
docker build --build-arg NEXT_PUBLIC_API_BASE_URL=https://api.example.test/api/v1 -t tenderpilot-phase8-frontend:verification frontend
```

## Limits

- Email verification and password reset were exercised through the
  development outbox. The production email delivery adapter is pending.
- Account eligibility requires an explicit operator release with linked,
  verified public evidence. The existing GeM rows are private and provide
  no account-facing eligibility evidence.
- No authorized representative real tender PDF was available for a
  real-model evaluation. No live GeM requests or external model calls were
  made. Real-world extraction accuracy, matching quality, latency and cost
  remain unmeasured.
- The assessment supports preparation and uses self-declared profile data.
  The tender's issuing authority determines eligibility.
