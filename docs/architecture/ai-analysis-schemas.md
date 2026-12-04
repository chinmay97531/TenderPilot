# AI analysis schemas and presentation

The structured extraction schema has eight categories. One clause may be
classified in more than one category if it supports separate requirements.

| Category | Examples |
| --- | --- |
| Overview | Scope, goods and services, organization, type, quantity, duration, restrictions |
| Eligibility | Registration, experience, turnover, OEM authorization, certifications and declarations |
| Financial | EMD, security, guarantee, fees, bidder and OEM turnover, payment terms and penalties |
| Documents | Named required or conditional submissions and supporting documents |
| Technical | Item-specific quantities, standards, delivery, warranty, manpower and acceptance |
| Exemptions | EMD, turnover or experience concessions, startup conditions and purchase preferences |
| Dates | Submission, opening, delivery, validity and clarifications |
| Risks | Evidence of material obligations, constraints or missing information |

A finding can include value, condition, entity, unit, period, item and
supporting document. Those details must be extractable from the cited
clause. Requirements with alternatives or conditional language retain their
original wording. The comparison layer groups only compatible categories,
keys and scope. Conflicting values are preserved. Absence is displayed as
not found or incomplete source coverage and never as zero. Explicit
exemption states preserve their scope and a missing exemption remains unknown.

The summary displays a short supported objective or scope and the underlying
overview findings. Financial amounts are represented with decimal arithmetic.
The deterministic normalization recognizes Indian or Western grouping, rupee
amounts and lakh/crore qualifiers, and keeps percentages distinct. It does not
sum turnover, cash obligations or guarantees. A risk marked high is backed
by an explicit mandatory clause. Other risks are marked for review. These
heuristics are explanations for review, not legal opinions or calibrated
probabilities. The roadmap provides nine ordered preparation stages with
evidence and conditions where available. Other stages are labeled general
guidance. No business-level eligibility decision or submission action exists.
