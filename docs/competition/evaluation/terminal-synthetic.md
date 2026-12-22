# Synthetic evaluation · mock providers

Codex · 2026-12-22T10:22:04+00:00 · 9494fd0 working tree · disposable PostgreSQL

5 PDFs. 49 factual, 5 unanswerable, 63 citations, 52 eligibility, 15 incompatible, 0 candidates.

Answer correctness checks displayed findings against expected extracts and citation IDs. Citation correctness checks page fidelity. Neither measures live AI quality. Candidate labels are excluded from aggregates.

|Metric|Result|Target|Proportion|
|---|---:|---:|---|
|recall@5|100.00%|≥95%|`████████████████████`|
|precision@5|22.86%|—|`█████░░░░░░░░░░░░░░░`|
|mean reciprocal rank|93.54%|—|`███████████████████░`|
|citation correctness|100.00%|≥98%|`████████████████████`|
|citation coverage|100.00%|—|`████████████████████`|
|answer correctness|100.00%|≥90%|`████████████████████`|
|unsupported answer rate|0.00%|—|`░░░░░░░░░░░░░░░░░░░░`|
|abstention correctness|100.00%|≥95%|`████████████████████`|
|eligibility agreement|100.00%|≥95%|`████████████████████`|
|false positive rate|0.00%|—|`░░░░░░░░░░░░░░░░░░░░`|
|false negative rate|0.00%|—|`░░░░░░░░░░░░░░░░░░░░`|

|Latency (ms)|P50|P95|
|---|---:|---:|
|retrieval|3.723|7.039|
|assistant|24.034|36.045|
|eligibility|0.025|0.062|

## Diagnostics

No failures recorded.

Replay with `make evaluate`. Individual synthetic rows and source hashes are written to ignored `local-data/evaluation/synthetic/results.json` on each run. This is the first 22 December run on 9494fd0 plus edits.
