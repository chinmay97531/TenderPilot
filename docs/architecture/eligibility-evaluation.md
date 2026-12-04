# Eligibility evaluation

From `backend/`:

```sh
.venv/bin/python -m app.modules.evaluate_eligibility
```

Fifteen annotated synthetic declarations exercise individuals, sole
traders, DPIIT startups, MSMEs, established businesses, OEMs, resellers,
missing or insufficient finances and experience, expired certifications,
conflicting declarations, and conditional rules. Tender scenarios cover
goods, services, BOQ and custom bids, exemptions, conflicts and missing source
coverage. The evaluator compares every intended requirement and overall
outcome, tracks false positive/negative eligibility outcomes, and checks
that reviewed citations remain attached.

The run matched 20 of 20 requirement outcomes and 15 of 15 overall
outcomes, including three exemption cases and three missing-information
cases. It preserved all 20 annotated citations and yielded zero synthetic
false-positive or false-negative overall decisions. A local run took
approximately 1.2 milliseconds. These counts measure fixture correctness.
Real-tender accuracy and external model performance were not measured.
