# TenderPilot full-stack user journey

Codex implementation and local verification, December 5, 2026. Worktree
based on `1fcd2c1`.

## Integration matrix

| Capability | Existing implementation | Integration in this change |
| --- | --- | --- |
| Email and password | Argon2id, Valkey rate limits, email tokens, rotating sessions, development outbox, Next.js account pages | Reuse the session and ownership rules. The deployment still requires a real delivery service before public password-based enrollment or recovery can open. |
| Google sign-in | No identity provider flow | Add server-side authorization code exchange with PKCE, nonce, expiring state, ID-token signature and claim validation. Use the existing session cookies and account model. |
| Onboarding and recommendations | Versioned profiles, deterministic matching and eligibility | Store optional phone, city, state and preferred tender value range. Reuse the recommendation engine and display its reasons independently of eligibility. |
| Catalog and dashboard | Public catalog API, saves, suggestions, deadlines, alerts and progress | Add Save and Ask AI actions on tender details. Persist recent views for signed-in accounts and display them on the dashboard. |
| Preparation | Account-owned deterministic assessments, reviewed rules, checklists, finance, deadlines, reports and reconciliation | Add a public-catalog entry point for signed-in users when the tender and all the evidence documents are explicitly published. Keep operator review and extraction endpoints in the development boundary. |
| Assistant | PydanticAI agent, per-tender conversation history, streaming events, Valkey budgets, PostgreSQL text search and pgvector | Reuse the same agent, tables and stream in an application-wide panel and a full-screen page. Query authorized current, selected or catalog-wide evidence. |
| Documents | Local document versions, extraction, embeddings and protected previews | Add explicit per-document publication, a paginated selector and signed-in page previews for published evidence. Existing storage stays private. |

## Google setup

1. Create a Web application OAuth client in Google Cloud Console. Configure
   the consent screen and test users as needed.
2. Register the exact redirect URI with the first configured `CORS_ORIGINS`
   origin and path `/api/workspace/auth/google/callback`. For default local
   development the full URI is
   `http://localhost:3000/api/workspace/auth/google/callback`.
3. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in the backend only.
   Use the same public HTTPS origin when configuring a hosted deployment.
4. Restart the backend. Sign-in and registration display the Google option
   when both credentials and a frontend origin are configured.

TenderPilot binds a one-time state to the browser with an HttpOnly SameSite
cookie and consumes its Valkey entry before exchange. Google-issued ID tokens
are verified against Google's RSA keys and expected issuer, audience, expiry
and nonce. New Google accounts require Google's verified-email claim.
Returning users are matched by Google's stable subject. An existing email
requires the user to sign in by password and explicitly link Google in
account settings. Linking rechecks the password, the current account and
session, Google's verified email, and subject uniqueness. Google profile
tokens stay on the server and are not stored.

[Google OpenID Connect documentation](https://developers.google.com/identity/openid-connect/openid-connect)

Configure hosted request logging to omit the query string on the OAuth
callback. Google returns the authorization code and state in that request.
Backend application logs record the route pattern.

## Publish evidence

Publish only documents whose release and processing rights are established.
A local rehearsal can use the existing `RAG_ENABLED=true`,
`ASSISTANT_ENABLED=true`, `RAG_PROVIDER=mock` and
`ASSISTANT_PROVIDER=mock` settings with synthetic fixtures. The normal
production assistant uses the existing Gemini configuration and requires its
provider and data-transmission opt-ins. Published documents must have been
indexed with that deployment's embedding profile. See the [Gemini setup](gemini.md).

A tender must already appear in the public catalog. After acquisition and
indexing, use the operator command for each approved document:

```sh
cd backend
uv run python -m app.modules.tender_documents assistant-access --document DOCUMENT_ID --mode publish
```

Use `--mode withdraw` to revoke access. The selector, current document
retrieval, saved citation history and authenticated preview enforce the
publication flag. Preparation additionally requires all evidence documents
for the tender to be published. Its creation remains contingent on a current
reviewed assessment. A newly added unpublished corrigendum can temporarily
withhold access until it is reviewed for publication.

## Changed API surfaces

- `/api/v1/auth/google/{status,start,callback,link}` for availability,
  browser navigation and explicit identity linking.
- `/api/v1/assistant/{status,sources,conversations}` for scope selection,
  source previews, account-owned history and streamed answers.
- `/api/v1/tenders/{tender_id}/preparation` and its eligibility, workspace,
  history and report routes reuse the existing preparation operations.
- `PUT /api/v1/viewed-tenders/{tender_id}` records a public tender view.
  `GET /api/v1/account-dashboard` returns the latest account-owned views.

The Next.js workspace bridge explicitly forwards the permitted methods and
fields, retains no-store on account responses and propagates request
cancellation to the SSE stream. The judge deployment uses its existing
separate route allowlist and credential-free mock providers.

## Retrieval and evidence

The caller chooses a current tender, up to five tenders, up to 20 documents,
or the authorized indexed catalog. SQL checks visibility and publication
before keyword ranking or distance calculation. It filters to current
document versions, compatible indexing profiles and embedding dimensions.
Explicit multi-tender selections retrieve bounded evidence for each tender
and interleave results before the assistant sees them. The existing
reciprocal-rank fusion and extractive validator preserve whole excerpts and
revalidate citations before persistence. Historical answer reads recheck
publication. Agent tools receive no account contact details for external
generation.

The current implementation uses exact vector distance with bounded
candidate results. Recognized product and deadline discovery questions use
bounded public catalog queries before any generation. The assistant can
abstain where indexed clauses do not establish the answer. SSE reports
progress and the validated answer. The assistant does not send unvalidated
token-by-token claims.

The local catalog benchmark used 20 synthetic tenders, 768-dimensional mock
vectors and ten requests per mode at concurrency one. At 1,000 chunks the
hybrid p50 and p95 were 26.10 ms and 38.73 ms. At 10,000 chunks they were
165.59 ms and 226.91 ms. The 10,000-chunk exact semantic p95 was 179.53 ms.
These measurements cover local retrieval, including database and mock
embedding overhead. Recheck with representative chunk distributions and
concurrent requests before considering an approximate index.

## Rehearsal and release boundaries

Migrations add a unique Google subject, document publication and nullable
conversation tender scope, and account-owned tender views. The Google and
catalog-conversation downgrades refuse to discard active identity and
conversation state. Recent browsing history is deleted when downgrading past
its feature table. PostgreSQL and Valkey checks use disposable services.

The official guide was used for the provider contract. The local Postman CLI
was signed out, so organization-side discovery and saved workspace runs were
unavailable. Provider exchange and claim validation are exercised through
local HTTPX transport fixtures and a signed synthetic token.

The final backend suite passed 175 tests with three opt-in skips. The
frontend suite passed 55 tests. Ruff, mypy, ESLint, TypeScript, and Prettier
passed. The disposable PostgreSQL rehearsal validated the single
`0017_recent_tender_views` head, fresh and populated upgrades, rollback
and re-upgrade, and model consistency. The nginx judge release built both
images and verified TLS, Basic Auth, two isolated bidder accounts, alerts,
and readiness. The local Docker daemon had exhausted its default network
pool. The reruns used explicit disposable subnets without changing the
repository Compose files.

The Chromium rehearsal exercised the normal catalog and account routes with
disposable PostgreSQL and Valkey. It verified email registration and sign-in,
profile-backed eligibility, saved tenders and recent views, checklist
updates, current-tender assistant citations, the authenticated JSON report,
the printable report, and corrigendum reconciliation that preserved the
owner's note. The preparation page fit 390 px and 1440 px viewports without
horizontal overflow. A second browser account received 404 for the owner's
report. The four search modes and the signed Google exchange were verified
in the backend suite.

The checked-in suites can be rerun with:

```sh
sh scripts/test-integration.sh
sh scripts/test-integration.sh --migrations
cd frontend
npm run lint
npm run typecheck
npm test -- --maxWorkers=2
npm run format:check
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1 npm run build -- --webpack
```

The three skipped cases require a separately seeded judge API or explicitly
approved live AI evaluation. The judge smoke run exercised the separate nginx
stack. The local Gemini transport still emits its pre-existing PydanticAI
deprecation warning.

## Remaining integration work

- Production email enrollment and recovery stay restricted pending a real
  delivery service. Google sign-in needs the deployment's OAuth client
  credentials and callback registration for live verification.
- The global assistant renders structured findings, comparison rows, safe
  links and plain-text excerpts. General Markdown rendering and
  catalog-wide tools for private eligibility or preparation explanations
  remain separate work. The existing tender-scoped tools retain those
  account-owned explanations.
- The dashboard has recent views, recommendations, saved tenders, deadlines,
  assessments, preparation and alerts. It has no dedicated recently
  published or corrigenda-only feed.
- Catalog evidence returns only approved and indexed material. An operator
  must publish lawful sources before the feature can answer from real
  tenders. The synthetic benchmark measures latency and does not establish
  hosted capacity or relevance on real notices.
