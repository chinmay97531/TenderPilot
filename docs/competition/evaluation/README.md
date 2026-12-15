# Evaluation lab

[Snapshot and charts](report.md) · [Every row](results.json) · [Previous runs](../evaluation.md)

Codex, 15 December 2026, 744f9e8 plus working changes. The repository contains synthetic procurement PDFs generated from [these clauses](../../../backend/tests/phase15_corpus.py). The tracked evidence PDF is a project report. No approved real tender corpus or independently reviewed real labels were supplied. Live-provider evaluation remains unexecuted. Both commands below run with mock embeddings and the offline PydanticAI model. No GeM requests, account data or external generation are involved.

## Reproduce locally

From the repository root with Docker, Python 3.12, uv and Make installed, run these after project setup.

```sh
make evaluate
sh scripts/test-integration.sh -q tests/competition_evaluation.py::test_manifest_import
cd backend && uv run --locked pytest -q tests/test_evaluation_metrics.py
```

The first command imports five generated PDFs into a fresh PostgreSQL/pgvector instance, runs the actual extraction and indexing workers, checks the catalog assistant and evaluates the [52 Phase 9 cases](../../../backend/app/eligibility/phase9_evaluation.py) through the production matcher. It writes fresh reports under ignored `local-data/evaluation/synthetic/` before asserting thresholds. The second command exercises the private importer using a generated PDF and a candidate label. The last command checks digest validation, scoring, false decisions and the published snapshot. It recomputes the score fields and Markdown from saved rows. Local timings and ordering of tied distances can vary. Preserve the checked-in run when repeating these commands.

## Add an authorized private corpus

Obtain permission for local processing first. Keep the PDFs, manifest, excerpts, review records and output in ignored `local-data/evaluation/`. Exclude personal information, credentials, tracking parameters and private bidder profiles. Use independently authored fictional business profiles. The [example manifest](manifest.example.json) is a template with a placeholder digest, unsigned example URL and candidate label. Replace every field. Each source has a unique slug, and the corresponding file must be named `<document>.pdf` in that directory. Compute SHA-256 locally, for example with `shasum -a 256 local-data/evaluation/bid01.pdf`. Set the actual source version even if it is greater than one. Each immutable source snapshot gets its own document slug and is the first local version of that slug in the disposable database. Give an amendment its own slug and the original tender identifier. No URL is fetched.

A reviewer should read the current document and amendments before retrieval. Record the question, permitted document slugs and every required exact clause, including the page counted from 1. The expected answer is the set of these extracts. Use an empty array for a truly unanswerable question. Only change `candidate` to `human_reviewed` after independently confirming the scope, answer and page with a second reader. Candidates stay in the raw results and outside scored denominators. The software cannot authenticate a reviewer's attestation.

Optional eligibility rows take `name`, `on` (ISO date), `profile` ([ProfileData](../../../backend/app/accounts/profile.py)), `requirements` ([RuleSet](../../../backend/app/eligibility/rules.py)), `expected` (Overall) and `review`. Use only reviewed rules for assessed cases. Every rule and exemption citation must match the page text and source URL in the manifest. Use distinct, stable source URLs for eligibility snapshots. Synthetic legacy eligibility cases use their original fictional citation URLs and have no corresponding physical PDF hash. No hashes were invented.

Save the completed file as `local-data/evaluation/manifest.json` and run

```sh
sh scripts/test-integration.sh -q tests/competition_evaluation.py::test_real
```

Reports stay under `local-data/evaluation/real/`. Passing this import means the run finished. Check the actual rates, counts, missing metrics and every failure before drawing conclusions. A hash mismatch or invalid rule citation aborts the run. Never publish the private reports. Real targets remain 50 PDFs, 200 questions, 100 eligibility scenarios, 200 citation checks, 30 no-answer questions, 10 amendment scenarios and 25 incompatible profiles. Track those strata separately even when they overlap.

## How to read the results

- Hybrid Recall@5 counts expected document, page and excerpt triples covered by the first five passages. Precision@5 credits only the first matching passage per label and divides distinct credited ranks by five slots per factual question. This gives 56/245 in this run. Most questions need one clause, so high recall can coexist with low fixed-slot precision. MRR averages reciprocal first-hit rank across factual questions with zero for misses.
- Citation correctness is exact text on a cited extracted page, with the in-scope document, tender, immutable version and page-link checks. Coverage is the fraction of factual questions with at least one verified citation. The [initial run](initial/report.md) used citation text as a proxy. The audited scorer checks the displayed structured findings, including requirements, deadlines and financial terms. Each finding must exactly match a verified citation by ID and text, and the findings together must cover every expected clause. The separate status introduction carries no clause credit. The importer checks gold quotes against extracted pages before scoring. Conflict warnings may carry the expected extracts. Unsupported answers count returned answers lacking verified support or answering a no-answer case. A failed extraction never counts as correct abstention.
- Of 63 verified citations, 56 matched required labels. Seven extra citations supplied EMD amounts, exemption conditions or an amendment. Their page fidelity was checked. Human relevance review remains necessary. A 100% fidelity result cannot establish semantic precision or real-world answer quality. The 49 factual cases reuse language from a small set of clauses, and include comparisons. The five abstentions include an injection attempt.
- Eligibility agreement compares the full overall state. Only `potentially_eligible` is positive. False-positive and false-negative rates use 36 nonpositive and 16 positive expected cases respectively. Missing denominators yield N/A. The local latency rows are median and nearest-rank P95 elapsed milliseconds including retrieval calls in assistant time. They exclude import, browser, remote inference and deployment cold starts.
- [Scoring and chart generation](../../../backend/tests/evaluation_metrics.py) apply the stated targets without dropping misses. The [runner](../../../backend/tests/competition_evaluation.py) verifies tender/document boundaries. The original [Phase 15 integration test](../../../backend/tests/test_phase15_document_evaluation.py) still checks keyword and vector modes, private data exclusion and injection handling. These results did not establish a retrieval defect warranting a change to production ranking.
