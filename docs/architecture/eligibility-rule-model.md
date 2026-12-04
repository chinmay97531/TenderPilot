# Reviewed eligibility rules

A released rule set is recorded against a public tender and source
fingerprint. The operating workflow is a human-reviewed mapping from
validated Phase 7 clauses to declarative predicates. Phase 7 local analyses
remain private. A reviewer must independently authorize publication of
each chosen excerpt. The release command accepts only citations matching
a completed, current analysis of the same tender and a linked public
source document.

| Operator | Meaning |
| --- | --- |
| equals, not_equals, in | Explicit declaration or membership comparison |
| gt, gte, lt, lte | Decimal threshold comparison |
| contains | Exact declared product/service entry; ambiguous equivalence is reviewed manually |
| exists | Declaration or proof is available and not expired |
| valid_on_date | Scoped certificate with issuer and known dates is valid on required date |
| all_of, any_of | Typed conjunction and alternative branches |
| conditional | If first predicate applies, evaluate the second; otherwise mark not applicable |
| manual | Evidence cannot be represented by a safe deterministic comparison |

Each requirement contains category, applicability, evidence and any
explicit documents. Exemptions require their own cited predicate and label.
A reviewer should specify all conditions, scope, proof and exclusions.
Unknown proof never grants an exemption. A preparation-only EMD budget
finding is recorded separately from formal eligibility gates. Exact source
clauses and source page numbers are preserved. Unsupported similarity,
complex experience scopes and ambiguous legal criteria remain manual review.
