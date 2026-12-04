# Business profiles

An authenticated account can start as an individual, business owner,
or business representative. The database enforces one active profile
per user. Profile data is a versioned PostgreSQL JSONB record validated
through nested Pydantic models. Status and capability declarations are
self-reported. A profile can later become a registered business without
creating a different account.

The nine onboarding steps cover account type, business details,
registrations, products and services, financial data, experience and
projects, certifications, tender preferences and review. Optional steps
can be skipped, saved and resumed. A registered business requires a name
at completion. Users can browse tenders while onboarding is incomplete.
The dashboard reports how many sections contain declarations. This is
profile completeness and has no relationship to eligibility scoring.

Registration and certificate entries contain applicability, availability,
scope, supporting-proof status and relevant dates. The product gathers
status declarations without identity document numbers, certificate files,
GST IDs or Aadhaar data. Certificate expiry and issuing dates are checked.
Financial records preserve decimals and one declared turnover per completed
April–March financial year. The display average uses saved records.
Tender turnover rules evaluate the exact years stated in the reviewed
rule. General averages cannot substitute for missing specific years.

The private API exposes GET, PUT and DELETE `/api/v1/business-profile`.
PUT accepts the current version and returns 409 for a concurrent change.
The account is taken from the session. Users cannot supply an owner ID.
An identical write preserves the version. New declarations change the
version and invalidate earlier eligibility assessments. Deleting the
profile removes its assessments and checklist progress. All declaration
data stays in PostgreSQL. There is no external AI dependency or call.
