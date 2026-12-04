# Deterministic eligibility and personalization

Eligibility depends on the public catalogue and an explicitly released
reviewed rule set. The authenticated API does not query or process private
tenders on behalf of users. A registered account never gets administrative
local-preview access. The existing GeM and AI preview keeps its own
configuration, Basic credential, loopback restriction and production
disablement.

The engine distinguishes satisfied, unmet, unknown, conditional, exempt,
not applicable, manual review, incomplete source and conflicting source.
An unmet mandatory requirement prevents a positive overall result.
Missing mandatory information requires further information. Ambiguous or
incomplete source coverage is flagged for manual review. Confirmed optional
requirements cannot disqualify an account. A potentially eligible result
is guidance based on the profile and reviewed source. The UI shows
requirement counts and next steps without a numerical eligibility score.

Each assessment stores the profile version, evidence release revision,
engine version and input fingerprint. The fingerprint also includes the
India calendar day and opportunity state. Evidence becomes stale when the
reviewed tender, associated document versions, analysis history, or
corrigenda change. Another explicit release is required before an
assessment can use newly reviewed evidence. Identical inputs reuse the
result. Histories and checklist notes are scoped to the owner's profile and
assessment. Checklist edits to a stale assessment are blocked.

The API exposes GET and POST `/api/v1/tenders/{id}/eligibility`,
GET `/history` below that path, and PATCH
`/eligibility/{assessment_id}/checklist/{item_id}`. The consolidated
response carries requirements, gaps, checklist progress and a roadmap.
Saved tenders use `/api/v1/saved-tenders`. Personal recommendations and
account dashboard use `/api/v1/recommendations` and
`/api/v1/account-dashboard`.

Recommendations examine at most 100 near-term public candidates and
return up to ten. The logic uses exact declared category and location
matches, closing dates, publicly disclosed estimated values and current
assessment summaries. Closed tenders and reverse auctions are excluded
from active recommendations. An honest empty state appears when no
matching public opportunities exist. No LLM or embedding is involved.
