# Evaluation and verification

Use this summary with the original reports. Measurements are from the
synthetic fixtures and environments named below.

| Area | Recorded result | Scope |
| --- | --- | --- |
| Backend offline regression | 136 passed | Phase 12, offline subset of the backend suite |
| Backend integration regression | 172 passed, 3 skipped | Phase 12, disposable PostgreSQL and Valkey. This overlaps the offline suite. |
| Frontend regression | 53 passed | Phase 12, local frontend tests |
| Tooling and migration | Ruff, mypy, ESLint, Prettier, production frontend build; empty and populated rehearsal through `0014_alert_scan_progress` | Phase 12 local checks |
| Lexical, semantic and hybrid retrieval | Phase 8 Recall@5 of 0.961, 0.980 and 0.961 respectively | 51 labeled synthetic factual questions, mock vectors. Original run before Phase 9 retrieval fixes. |
| Assistant factual support | 34/34 after the Phase 9 fixes, up from 30/34 as recorded in Phase 8 | Original synthetic question set. Exact supporting clause check, not a general accuracy measure. |
| Assistant abstention | 4/4 | Synthetic no-answer questions, offline assistant |
| Private eligibility | 52/52 overall, 61/61 rule outcomes, 67/67 expected citations, 21/21 abstentions, zero false-positive eligibility outcomes | Phase 9 synthetic cases |
| Preparation readiness | 45/45, zero false-positive `checklist_completed` | [Phase 10 synthetic checks](../architecture/bid-preparation.md#verification) |
| Recommendations and alerts | Browser showed relevant reason codes, a saved-search match, deadline and corrigendum notices, and an empty second account. Phase 12 verified Beat dispatch over a real local broker. | Synthetic accounts, disposable PostgreSQL and Valkey |
| Gemini connectivity and structured output | 18 requests, 17 HTTP 200 responses, 6,475 reported generation input tokens and 303 output tokens. The extraction rerun passed after the schema change. | Prior bounded synthetic live test on a no-billing project confirmed by the operator. Embedding token totals were unavailable. |
| Two-account isolation | Protected saves, searches, notifications, reports and conversations were exercised across the documented test and browser runs. | Synthetic users, local validation |

[Phase 12 regression record](../architecture/production-readiness.md#21-point-handoff)
· [Phase 8 metrics](../architecture/tender-assistant.md#evaluation-and-benchmark)
· [Phase 9 evidence](../architecture/private-eligibility.md#verification-and-limitations)
· [Phase 10 verification](../architecture/bid-preparation.md#verification)
· [Alert verification](../architecture/recommendations-alerts.md#verification)
· [Gemini smoke](../architecture/gemini.md#phase-95-smoke-results)

## Catalog benchmark excerpts

Phase 12 used synthetic catalogs of 1,000 and 10,000 tenders in a disposable
Docker stack on macOS arm64 with PostgreSQL 17.12 and Valkey 8.1.12.
Most request workloads had 30 samples. The host load differed between runs.

| Workload | 1k p50 / p95 ms | 10k p50 / p95 ms |
| --- | ---: | ---: |
| Catalog listing | 16.30 / 34.33 | 23.40 / 45.23 |
| Catalog filters | 21.51 / 78.57 | 36.72 / 310.43 |
| Catalog full-text | 26.47 / 78.22 | 30.03 / 46.55 |
| Recommendations, cache miss | 165.08 / 339.78 | 102.71 / 260.27 |
| Recommendations, cache hit | 31.60 / 840.43 | 18.75 / 53.18 |
| Preview hybrid search | 34.79 / 214.62 | 11.98 / 27.57 |
| Subsequent alert dispatch | 4,141.63 / 9,639.44 | 1,012.37 / 2,328.75 |

A separate query-only retrieval run on Docker Linux arm64 reported hybrid
p50/p95 of **23.83/47.53 ms** with 1,000 corpus chunks and **24.13/59.89 ms**
with 10,000 corpus chunks. Each row used 30 sequential requests after one
warmup. The catalog and retrieval samples answer different questions.
Neither establishes production latency, national catalog coverage or cloud
throughput. [Benchmark design, query plans and complete numbers](../architecture/production-performance.md)

## Phase 13 rehearsal

The [release record](release-verification.md) logs the fresh official nginx
Compose rehearsal. A fresh `pytest -m 'not integration'` run passed 136
tests, with 39 deselected. `npm test -- --maxWorkers=2` passed 53 frontend
tests. The large benchmarks, full integration suite and external providers
were not rerun.
