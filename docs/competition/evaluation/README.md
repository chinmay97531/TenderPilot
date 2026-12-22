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

## Private pilot and retrieval replay · Codex · 16 December 2026 · 8c66fc4 + working tree

The opening inventory above predates the pilot. Eleven PDFs in local test directories were fixtures. No approved GeM corpus was found in project files. GeM fetching stayed disabled. Public PDFs from [IIT Kanpur Civil 17](https://iitk.ac.in/iwd/file/2024/17-Civil-D3-2024-25/Tenderdocument.pdf), [IIT Bombay VMCC](https://www.iitb.ac.in/deanpl/tenders/VMCCEST/nitvmcc.pdf) and [IIT Bombay ACAD](https://www.iitb.ac.in/deanpl/tenders/EOACAD/ACAD.pdf) were acquired on 15 December for private processing. These are 68, 167 and 165 pages respectively. Native text was extracted on all 400 pages. Local version 1 means first captured snapshot, with no assertion about the current issuer version. The 150-page application default rejected both longer PDFs on initial inspection. Only isolated real evaluation and review use a 200-page bound. Two additional IIT Bombay files required OCR or exceeded even that bound (443 pages). Preserve those exclusions. No approved paired amendment was established.

The private inventory contains source URLs, local identifiers, acquisition dates, versions, page counts, extraction status and hashes. No PDFs, quotes or raw reports are distributed. Retrieval used mock embeddings and the offline assistant. Across 23 machine-generated first-match questions, 17 returned an answer and six returned insufficient evidence in both runs. Only one exact draft label matched the top five. A first occurrence can be an index heading or a partial clause. This is a diagnostic failure requiring label review and retrieval triage. It is insufficient to distinguish poor labels from genuine ranking misses. No human labels, real eligibility judgments or live-model results were counted.

The initial private run had 91 literal matches across 97 returned citations. Table separators and normalized passages can differ from the page text. [Evidence selection](../../../backend/app/assistant/evidence.py) now checks the corresponding extracted pages in one batched read per nonempty retrieval and excludes text that cannot be quoted verbatim from a page in that version. A replay on 16 December returned 95 literal matches across 95 citations. This stricter filter may omit useful table-only information. These counts concern page fidelity alone. Both raw runs remain private and all candidate metrics in scored tables remain N/A.

### Private review procedure

Keep everything beneath ignored `local-data/evaluation/`. To begin a fresh review, archive any earlier inventory, CSV and manifest inside that private directory. Place permitted PDFs named by slug beside `sources.json`, a JSON array of source entries with document, tender, source_url, version and kind as in the example manifest, plus acquired as YYYY-MM-DD. The tool computes the digest locally. No URL is fetched.

1. Run `make review-corpus` for a new batch. Inspect inventory.json for incomplete extraction. This pilot already has a populated review.csv. Open it as text with formulas disabled.
2. Read each PDF independently. Correct the question, exact excerpt and one-based page. For genuine missing information clear both page and excerpt. Keep candidate until second-reader approval, then enter human_reviewed. Use exclude for rejected labels and keep a record of reasons. Add separate reviewed questions for omitted topics. Use the full manifest format for multi-clause comparisons and eligibility cases.
3. Archive the earlier manifest.json before `make compile-corpus`. The compiler rejects overwrites and changed PDFs. Run `make evaluate-real` to reimport and evaluate on disposable services. Archive prior real reports first. Review all failures before publishing any approved aggregate.

### Frozen synthetic retrieval analysis

Run `python3 scripts/competition/retrieval.py`. [Code](../../../scripts/competition/retrieval.py) replays the initial and audited snapshots without reranking or changing denominators. The 49 factual questions contain 56 known clauses over 245 positions. The maximum credited slots under the original first-hit-per-label rule are the sum of min(5, labels per question), here 56. Observed Precision@5 reaches that 22.86% ceiling. There were zero duplicate document/page-span/text tuples per query. This does not exclude overlapping or semantically redundant passages.

|Metric|Initial|Audited snapshot|
|---|---:|---:|
|Precision@1|89.80%|89.80%|
|Clause recall@1|78.57%|78.57%|
|Clause recall@3|96.43%|96.43%|
|Clause recall@5|100%|100%|
|Precision@5 and credited context share|22.86%|22.86%|
|nDCG@5|0.9590|0.9577|
|MRR|0.9456|0.9456|
|Exact duplicate rate|0%|0%|
|Citation coverage|100%|100%|

Binary nDCG gives one gain per rank covering a previously unseen clause, normalized to one distinct passage per label up to five. The 189 uncredited slots have no independent relevance judgments. Seven extra verified citations show why uncredited context cannot automatically be called irrelevant. Three results would miss two annotated clauses. No retrieval-depth or scoring change was tuned on these cases. Obtain held-out relevance judgments before changing ranking.

The [16 December regression](optimized/report.md) preserves [all synthetic rows](optimized/results.json) after the new page guard. Recall@3 was 55/56 (98.21%), nDCG@5 was 0.9597 and the other table metrics were unchanged. Generated identifiers and rank ties can change intermediate ranks. No ranking improvement is inferred.

## Expanded field sample · 22 December 2026 · Codex · 8107186 plus changes

[Source and split manifest](field-sources.json) · [Measured results](field-study.json) · [Synthetic follow-up](replay.json)

The 50 distinct PDFs include the three pilot files, IIT Kanpur civil, electrical and other notices from its [public archive](https://iitk.ac.in/iwd/tenderhall.htm), and the 2023 repair notice with its [deadline extension](https://iitk.ac.in/iwd/file/2023/2023_IITK_759606_1/Bid-Auto-extension-corrigendum_AMC56.pdf). Counts refer to files, including short notices and companion documents. The group names describe URL families. Version 1 means first capture. This convenience sample is dominated by two institutions.

Of 1,038 pages, 1,013 yielded text. Extraction completed on 25 PDFs, partially succeeded on one and flagged 24 scans for OCR. The offline assistant ran 203 machine-drafted questions against 26 text-bearing files. It answered 93 and abstained on 110. All 448 citations matched their source pages. Only 59/203 draft excerpts matched the top five. An index entry or incomplete line can be a poor reference. Median assistant time was 57.08 ms and P95 was 80.65 ms, excluding ingestion. No live model ran.

The development split contains the prior pilot and earlier captures. The 2026 URL group was reserved as a holdout before extraction. Companion files stay together. There were 115 development and 88 holdout prompts. Repeated templates limit independence. The extractor drafts questions across 16 topics using the first matching line. Coverage varies by file. No independent labels exist, so precision, recall, F1, eligibility, amendment correctness, unsupported-answer and abstention accuracy remain unscored.

### Reproduce the field sample

From a clean checkout with the backend installed and Docker available, run `make field-fetch` only where local processing of these public files is permitted. This explicit command retrieves the pinned public sources, refuses changed hashes and never follows redirects. No other field command fetches documents. Run `make field-prepare`, inspect the ignored `local-data/evaluation/dec22/review.csv` with formulas disabled, then run `make field-evaluate`. Leave all rows as candidates to replay the diagnostic. Follow the independent review procedure above before marking any row human reviewed. Preserve the existing manifest, inventory, private results and reviewer edits before a new run. For an existing compiled manifest run `sh scripts/test-integration.sh -q tests/competition_evaluation.py::test_field_sample` then `python3 scripts/competition/field.py summarize`. Keep PDFs, excerpts, review files and individual answers private.

### Assistant safety replay

The original 17 December report remains frozen. Replaying the same synthetic notices after filtering suspicious financial instructions, declining personal waiver assurances and marking conflicting submission dates reduced unsupported answers from 6/120 to 0/114. All 20 defensive cases were contained without using the earlier experimental referral heuristic. Next, six Hindi procurement aliases raised exact source matching on eight repeated Hindi questions from 0/8 to 8/8. The final run found 122/122 expected factual extracts and handled 38/38 missing answers, with 150/150 page matches. Run `make model-probe` to check these regressions. These are known templates used during development. The alias expansion retrieves English evidence and provides no measure of translation fluency. Date comparisons cover specified day-month-year closing phrases, without deciding legal precedence.

## Scan review

22 December 2026 · Codex · local edits on `9494fd0`. In the normal worker, sparse text over a large raster now retains the native text with a possible-scan warning. A page with little or no text and images still needs OCR. The [opt-in reviewer](../../../scripts/competition/scan.py) accepts only a local PDF matching the published field-study digest. For an authorized private copy run:

```sh
make review-scan DOCUMENT=notice-14d1c2399361 PAGE=1
```

The Docker build needs network access to install open-source Tesseract. Inference uses a separate read-only, network-disabled image with a single CPU, 768 MiB and bounded page and time limits. The default service image contains no Tesseract. Files over 20 MiB, unrecognized versions, active content, out-of-range pages and native-only pages are rejected. Inspect the candidate in ignored `local-data/evaluation/dec22/` against the original. The command refuses to replace an existing draft. English OCR can corrupt currency, table structure, scripts and identifiers. No automatic import, eligibility change or index write occurs.

[Synthetic replay](terminal-synthetic.md) is independent of the field sample. Its 56 annotated references occupy at most 56 of 245 top-five slots under the existing clause metric. The frozen optimized run had no exact duplicates. Without independent real-document labels the low draft match rate does not justify changing ranking thresholds.

The single-page pilot above produced 1,190 candidate characters on 22 December. No reviewer has validated the transcription. The original 24 scan classifications and the historical study denominators remain unchanged.
