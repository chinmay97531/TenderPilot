# Debugging cases

|Step|Dashboard (this run)|Assistant (historical)|
|---|---|---|
|Symptom|Zero new notices|30 of 34 factual supports|
|Reproduction|Replay IST range|Use original synthetic factual set|
|Investigation|Trace pulse and SQL projection|Inspect missed supporting passages|
|Cause|GeM start day intentionally excluded from publication|Retrieval and evidence selection misses documented in Phase 9|
|Alternative considered retrospectively|Rename start day as publication, misleading|Relax support scoring, loses comparability|
|Correction|Separate first import and publication|Phase 9 retrieval corrections|
|Regression|Date ranges and catalog response tests|Same support questions|
|Result|[Four baseline counts](freshness.md), no new hosted run|34 of 34, limited to this set|
|Evidence|[Repository query](../../backend/app/repositories/tenders.py)|[Assistant evaluation](../architecture/tender-assistant.md) and [summary](evaluation.md)|

See also [original debugging notes](evidence-pack.md) for readiness, reverse-auction PDFs and schema handling.
