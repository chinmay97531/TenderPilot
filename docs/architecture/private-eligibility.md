# Reviewed private tender eligibility

Phase 9 extends the existing account-owned business profile and deterministic
eligibility engine. It connects the protected Phase 7 document index and Phase
8 assistant with an operator review step. The previous public-release path is
independent. A local review never grants access through the public catalogue.

## Local setup and workflow

1. Apply migration `0011_private_eligibility` in an isolated local PostgreSQL
   database. Keep the existing preview token, account signing key and exact
   frontend origin configured.
2. Extract and index a synthetic or otherwise permitted PDF with the existing
   document worker and `RAG_ENABLED=true`. The offline mock provider works
   without credentials. For the explanation flow, also enable
   `ASSISTANT_ENABLED=true` with `ASSISTANT_PROVIDER=mock`.
3. Use an authorized existing administrator account and the protected API to
   extract candidate clauses, inspect their source pages, and save a reviewed
   revision. Account registration assigns the ordinary user role. A deployment
   operator must assign an administrator through their established procedure.
4. Sign in as a bidder, edit the business profile, and open **Personal
   eligibility** in the private tender preview. Run the assessment and inspect
   the cited comparisons, exemptions and recommended actions.

The saved profile is the existing account-owned versioned JSONB document. It
covers legal structure, registration and proof availability, annual turnover in
INR, working capital, net worth, experience, exact completed-project scope,
capabilities, certifications and licenses. The new optional registration stage
distinguishes planning, unregistered, registered and unknown. The existing
onboarding supports resuming, editing and partially declared profiles. This
phase preserves one profile per account. It collects no identity numbers or
certificate uploads.

## Requirement and assessment lifecycle

Offline PydanticAI extraction selects exact indexed clauses. [Gemini extraction](gemini.md) can also propose typed conditions and periods from explicitly authorized clauses. Candidates
store stable IDs, evidence references, a proposed category and a restricted
expression. Unsupported clauses retain a manual expression. The indexed
source is checked again before a candidate revision is written. Each source
includes the tender-bound document and version, chunk ID, page range and
protected page URL.

Candidate evidence validation establishes provenance. An administrator
independently checks the meaning, threshold, time period, AND/OR conditions,
optional terms, and exemption proof. They may correct the rule or record
verified, needs-review, conflicting, or rejected outcomes. A reviewer can
also start directly with a manually verified rule and indexed evidence.
Exemptions require separate cited evidence and a typed applicability
expression. Rejected and unverified rows never drive a positive or negative
comparison. Unresolved entries keep coverage incomplete.

Reviews are saved as immutable revisions with the reviewer, source fingerprint
and time. Revisions based on older sources remain in the operator history.
A complete review requires an operator attestation, resolution of the
applicable candidates, and complete current indexed documents, including
listed corrigenda. An unindexed corrigendum prevents a positive assessment.
The rule engine never assumes that the latest amendment replaces every
earlier obligation.

The existing pure rule engine now supports inclusive ranges, money in INR,
lakh and crore using Decimal, each-year turnover minimums, explicit
establishment-date comparisons, and completed projects scoped by exact
declared work and an explicit period. An uncertain similarity or incomplete
project history is reviewed manually. Missing monetary values are unknown.
A verified mandatory EMD rule is included in the private readiness outcome.
The declared budget is preparation evidence and does not establish that a
deposit was paid. The action plan labels mandatory requirements, missing
profile information, verification required, and optional preparation. The
application does not score the chance of winning or guarantee acceptance.

Migration `0011_private_eligibility` adds `local_requirement_revisions` and
`local_eligibility_assessments`. The assessment persists the exact evaluated
results, profile version, reviewed revision, engine version and timestamp.
The immutable result lets users inspect previous calculations. Historical
profile form values outside those results are not retained separately. A
changed profile, review, tender, document or corrigendum marks the result stale.
The profile FK cascades on profile deletion.

## Protected API

All paths below are under `/api/v1/development/tenders/{tender_id}/eligibility`,
and use the existing preview gate, account session and origin check.

| Method and suffix | Purpose |
| --- | --- |
| `GET /` | Chosen profile, latest review, readiness and owned assessment |
| `POST /` | Run or reproduce the current assessment |
| `GET /history` | Bounded owned history. Optionally select an assessment ID. |
| `GET /requirements` | Latest private source and verification states |
| `POST /requirements/extract` | Administrator-only offline candidate extraction |
| `POST /requirements/review` | Administrator-only revision with verified or unresolved entries |
| `GET /requirements/history` | Paginated administrator-only review history |

The existing `GET`, `PUT`, and `DELETE /api/v1/business-profile` manage the
single profile and return its completeness. A review POST uses the latest
`based_on` revision ID, or null for an initial review. The following abbreviated
shape illustrates the explicit review contract. Obtain the chunk ID and exact
passage from protected extraction or retrieval.

```json
{
  "based_on": null,
  "complete": false,
  "items": [
    {
      "id": "turnover",
      "title": "Minimum annual turnover",
      "state": "verified",
      "sources": [{"chunk_id": "00000000-0000-4000-8000-000000000001", "passage": "Minimum turnover is INR 55 lakh in the stated financial year."}],
      "rule": {
        "title": "Minimum annual turnover",
        "category": "financial",
        "classification": "mandatory",
        "expression": {"op": "gte", "field": "turnover_minimum", "value": "55", "unit": "lakh", "years": [2024]}
      }
    }
  ]
}
```

The private assistant can read an owned profile outline, list verified
requirements, and read or evaluate a bounded assessment preview with
offline tools. The explicit **Explain my eligibility assessment** path
renders the current deterministic result server-side. It never sends profile
values to a model, and no model can mutate a review or override a result.
A saved assessment's term-level declarations remain available to its owner.

## Verification and limitations

The original Phase 8 report recorded 30 of 34 factual supported answers.
A Phase 9 reproduction found five misses instead of four because UUID
tie-breaking varied between synthetic fixtures. The additional trace isolated
two failure classes. A disqualification paraphrase failed to retrieve the
rejection clause in the top eight, and two packaging and two inspection
paraphrases retrieved the correct passage but lost it at the relevance filter.
The changes added scoped synonyms and topics, and use chunk order before
UUID when retrieval scores tie. The same unmodified fixtures passed 34 of 34
factual supporting-clause checks and four of four no-answer checks in the
recorded run. The assistant factual cases had a median latency of 29.87 ms
with mock providers.

Run the annotated deterministic evaluation from `backend/`:

```sh
.venv/bin/python -m app.modules.evaluate_phase9
```

The recorded run matched 52 of 52 synthetic overall outcomes and 61 of 61
rule outcomes, preserving all 67 requirement and exemption citations. It matched all 21
expected abstentions and had zero false-positive eligibility outcomes.
The in-process evaluation took about 2 ms. On the isolated local API,
the observed assessment requests took roughly 13–23 ms. These results
apply to the tested fixtures.

The isolated PostgreSQL/pgvector and Valkey suite passed 130 backend tests
and skipped the opt-in real-provider evaluation. Alembic found no schema
drift and passed upgrade, downgrade to `0010_tender_assistant`, and re-upgrade.
Ruff lint and format checks and mypy passed. The frontend suite passed 45
tests, and ESLint, TypeScript, Prettier, and the production webpack build passed.
An earlier frontend run alongside browser compilation timed out in the
existing analysis-panel test. The full suite passed with two Vitest workers.
The first browser run exposed the distinct field names used for reviewed
sources and assessed citations. The dashboard now maps reviewed sources to
its shared citation shape, with a frontend regression test.

A loopback Chromium run with isolated PostgreSQL and Valkey verified tender
selection, sign-in, profile creation, the unmet turnover comparison, a cited
Udyam-backed EMD exemption, and navigation to the cited second page. Updating
the profile made the old assessment stale. Recalculation changed the outcome,
and the assistant explained the new deterministic result. A separately signed
in bidder could see the reviewed tender requirements while the first bidder's
profile and assessment stayed private.

Use the [Phase 8 provider evaluation guide](tender-assistant.md#evaluation-and-benchmark)
for the guarded real-provider command after explicit approval. The [Gemini report](gemini.md) tracks the separate synthetic provider checks. Evaluation against real tenders remains pending. The extraction stage is conservative and
cannot substitute for an operator checking tender coverage and meaning.
Phase 10 should build bid preparation and document readiness on the stable
reviewed requirement IDs and extend the evaluation with approved real cases.

## Change inventory

| Area | New files | Updated files |
| --- | --- | --- |
| Database | `backend/alembic/versions/0011_private_eligibility.py`, `backend/app/db/models/requirements.py` | `backend/alembic/env.py` |
| Profile and rules | `backend/app/eligibility/private_review.py`, `backend/app/eligibility/local_assessment.py` | `backend/app/accounts/profile.py`, `backend/app/eligibility/rules.py`, `backend/app/eligibility/engine.py` |
| API, assistant and retrieval | `backend/app/api/v1/endpoints/local_eligibility.py` | `backend/app/api/v1/endpoints/development.py`, `backend/app/api/v1/endpoints/assistant.py`, `backend/app/assistant/agent.py`, `backend/app/assistant/evidence.py`, `backend/app/assistant/schemas.py`, `backend/app/retrieval/search.py` |
| Frontend | `frontend/src/app/(public)/development/tenders/[id]/eligibility/page.tsx`, `frontend/src/features/tenders/local-eligibility.tsx` | `frontend/src/app/(public)/development/tenders/[id]/assistant/page.tsx`, `frontend/src/app/(public)/development/tenders/[id]/assistant/data/[[...segments]]/route.ts`, `frontend/src/features/account/{client.ts,onboarding.tsx,types.ts}`, `frontend/src/features/assistant/{chat.tsx,client.ts}`, `frontend/src/features/tenders/tender-details.tsx` |
| Tests and evaluation | `backend/app/eligibility/phase9_evaluation.py`, `backend/app/modules/evaluate_phase9.py`, `backend/tests/test_private_eligibility.py`, `frontend/src/features/tenders/local-eligibility.test.tsx` | `backend/tests/test_tender_assistant.py` |
| Documentation | This architecture record | `README.md` |
