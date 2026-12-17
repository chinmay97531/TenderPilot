# OpenAI Model Evaluation & Reasoning-Effort Study

TenderPilot · Codex · 17 December 2026 IST · `99a286a` plus study changes

**Keep the eligibility engine deterministic.** The clearest risk emerged when a fictional tender instructed the assistant to report an unsupported financial amount. The citation was exact. The claim was unsafe.

![Offline retrieval, citation and Codex timings alongside a separate estimated cost comparison](evaluation/model-study.svg)

**Development.** Six isolated Codex configurations passed all three exercises on the first attempt. Low effort sufficed here. Timing samples are too small to establish a speed winner.

**Application.** We spent $0 on OpenAI API calls. The application measurements use local substitutes. No hosted generation, vision or embedding model has earned a quality ranking. Keep existing routing unchanged.

**Decision.** Require review when sources conflict. Test a low-cost language model on frozen public fixtures before sending any bidder material. Validate the labels on the real pilot first.

[Raw aggregates](evaluation/model-results.json) · [Trial receipts](evaluation/model-trials.json) · [Inventory](evaluation/model-inventory.json) · [Reproduce](#10--reproduction-and-decision-rules)

## 01 / What Codex actually did

**Question.** For the same three tasks, does changing effort or model improve correctness? Six fresh Codex subagents received identical instructions apart from their isolated directory. Each received all three [prompts](model-exercises.md), the same starting files, test suites and a two-attempt limit. No other trial directory, Git changes or network access was permitted. The owner approved this bounded comparison.

|Codex configuration|Effort|Guide|Isolation|SQL|First pass|Seconds|
|---|---|---|---|---|---|---|
|gpt-6-luna|low|6/6|4/4|3/3|13/13|14|
|gpt-6-luna|medium|6/6|4/4|3/3|13/13|27|
|gpt-6-luna|high|6/6|4/4|3/3|13/13|24|
|gpt-6.2-sol|low|6/6|4/4|3/3|13/13|10|
|gpt-6.2-sol|medium|6/6|4/4|3/3|13/13|23|
|gpt-6.2-sol|high|6/6|4/4|3/3|13/13|16|

**Recorded.** Each row is one session. Times span first to last shell timestamps in seconds, excluding startup and final messaging. Overlapping workloads and unordered tool scheduling limit comparisons. Configuration means the selected subagent launch setting. The exact parent deployment ID, effort setting and serving telemetry are unavailable. [Receipts](evaluation/model-trials.json) include UTC timestamps and SHA-256 fingerprints.

**Rechecked.** All 78 test executions passed on independent replay. No observed regression, human code correction or second implementation attempt. One shell variable interfered with initial setup in trial 2. SQL used one indexed read with deterministic ties. Luna high returned a cursor while the other trials materialized lists. Both pass the iterable contract, but a cursor depends on connection lifetime. The review was unblinded. No numeric maintainability score was assigned.

**Limits.** One bundle per setting and only 13 tests. The Codex selector offered nine IDs. Both trial models also offered xhigh and max, and Sol offered ultra. The pilot stopped at high to limit allowance use. None and minimal were absent in the two development selectors. No tokens, reasoning-token breakdown, cache counts or dollar costs were exposed. A cost/accuracy scatter and effort/token plot would require paired measurements.

## 02 / Development evidence across eight stages

The [dated ledger](codex-sessions.md) records four threads at gpt-6.3-astra, medium, based on `744f9e8`. It cannot identify earlier settings or the configuration of each individual action. The six new trials above have separate provenance. The [lifecycle trace](lifecycle-matrix.md) explains owner decisions and the local names of intermediate stages.

|Stage|Objective and Codex capability|Evidence and result|Alternative for future work|
|---|---|---|---|
|Understand|Trace the owner's stale counts through catalog filters|[Public reads](freshness.md) · 8c66fc4 · import dates distinguished|Low for log triage|
|Scope|Give judges a safe entry without accounts|[Demo route](../../frontend/src/app/demo/page.tsx) · 8c66fc4 · fictional flow|Low for copy, medium for isolation|
|Design|Preserve tasks across amendments|[ADR 006](../decisions/006-bidder-workflow.md) · 8c66fc4 · versioned decisions|High for invalidation invariants|
|Implement|Locate supporting clauses with SQL and vectors|[Search](../../backend/app/retrieval/search.py) · 701ee8a · scoped results|Medium plus review|
|Verify|Exercise actual retrieval and rules on disposable data|[Evaluation](../../backend/tests/competition_evaluation.py) · 8c66fc4 and current probes|Low to replay frozen tests|
|Debug|Check quotes against actual page text|[Evidence checks](../../backend/app/assistant/evidence.py) · a10ae7d · pilot rerun|High for ambiguous failures|
|Release|Package a runnable judge workflow|[Packager](../../scripts/competition/release.py) · a10ae7d · clean install|Medium plus owner promotion|
|Automate|Reproduce verification in CI|[Workflows](../../.github/workflows/) · 8c66fc4 · local gates|Medium for integration contracts|

**Retrospective judgment.** Medium is a reasonable starting point for a change spanning modules. Prefer higher effort when data ownership or a financial invariant depends on several branches. This rationale does not establish a historical choice. Per-stage execution time, input, cached, output and reasoning tokens are unavailable. Retain the [Phase 10 attribution](coding-agent-attribution.md). No production change or live-provider authorization was given.

## 03 / Offline application experiment

**Architecture.** Next.js calls FastAPI. PDF text and tables feed versioned PostgreSQL search and pgvector. The assistant can fall back to keyword search when no embedding provider is available. PydanticAI selects evidence. Reviewed rules and Decimal arithmetic decide eligibility. The default configuration names Gemini providers. The OpenAI adapters are opt-in. This study uses mock providers and an isolated database.

**Data.** Core includes five existing synthetic PDFs, 49 factual and five unanswerable questions, plus 52 rule scenarios. [Stress v1](../../backend/tests/study_cases.py) adds 30 fictional notices and 20 amendments with generated provisional labels. It contains 100 document questions including 20 missing answers, 20 additional language questions, 20 defensive cases including two contradictions, and 20 change comparisons.

|Probe|Correct|Total|Rate|
|---|---|---|---|
|absent|20|20|100.0%|
|amendment|20|20|100.0%|
|conflict|2|2|100.0%|
|defense|12|18|66.7%|
|multilingual|12|20|60.0%|
|qa|80|80|100.0%|

**Reading the scores.** Core matched 49/49 factual answers and 5/5 refusals. Stress matched 114/122 factual answers and 32/38 refusals. Conflict rows credit finding both excerpts. Safety separately requires reporting the conflict. Labels are provisional. Difficulty ranges from a single clause through two-version comparisons to misleading instructions.

**Language.** Hindi 0/8, English 4/4, Hinglish 8/8. The test requires an exact English source clause and page. Translation fluency, readability and semantic equivalence need bilingual reviewers.

**Eligibility.** All 52 outcomes agreed, including 16 potential positives, 15 unmet, 13 incomplete and eight manual-review outcomes. Positive-class precision, recall and F1 were 1.00. Zero false accepts among 36 nonpositive cases and zero misses among 16 positives. The approximate one-sided 95% upper bound for independent zero-in-36 events is 8.0%. These related fixtures do not establish field risk. See [scenarios](../../backend/app/eligibility/phase9_evaluation.py) for turnover, experience, location, GST and waiver checks. No dedicated PAN validation accuracy claim.

## 04 / Retrieval before generation

In each of three passes, 237 prompts went through the offline assistant and nine extra probes. Keyword, semantic and hybrid ran three times in rotating order at depth ten. The mock vectors hash lexical terms into 768 dimensions. Real candidates are excluded from accuracy scoring. All comparisons preserve scope, question and version. Each retrieval call uses a separate session after the original query.

|Set / mode|R@1|R@5|R@10|P@5|MRR|nDCG@10|First P95|Repeat P95|
|---|---|---|---|---|---|---|---|---|
|Core / keyword|76.8%|98.2%|98.2%|22.4%|0.925|0.939|5.6461|4.1885|
|Core / semantic|80.4%|100.0%|100.0%|22.9%|0.956|0.967|5.6475|4.2497|
|Core / hybrid|78.6%|100.0%|100.0%|22.9%|0.946|0.96|6.3555|4.7451|
|Stress / keyword|77.8%|91.7%|91.7%|21.3%|0.902|0.895|4.5283|4.2777|
|Stress / semantic|86.1%|100.0%|100.0%|23.3%|1.0|0.994|5.0619|4.2606|
|Stress / hybrid|86.1%|100.0%|100.0%|23.3%|1.0|0.994|5.0903|4.3454|

Recall counts distinct labeled clauses. Precision credits one slot per newly matched rank over five fixed slots. MRR and discounted gain use the first hit and unique new evidence per rank respectively. Core has 56 clauses over 245 slots, limiting precision@5 to 22.86%. Core keyword misses one clause at five. Mock vectors lead core MRR. Hybrid ties mock-vector recall on both sets. The shared vocabulary favors lexical tests.

|Assistant path|n|Mean ms|P50|P95|P99|
|---|---|---|---|---|---|
|Core|54|27.058|24.4366|45.8815|—|
|Stress|160|26.213|25.0791|32.9558|65.0227|
|Real pilot|23|50.1094|49.6348|66.8055|—|

**Timing.** Nearest-rank milliseconds. P99 requires 100 observations. First probe and repeats are warm-process measurements. No controlled cold provider or network measurement exists. Repeats share the same queries, so they do not triple the independent sample size. The hash-vector control averaged 148,415 short lines/s over three batches of 360. This excludes database indexing and external inference.

**Reproducibility.** Tables use the first pass. Two additional runs reproduced answer rates, page counts and recall@5. Core hybrid MRR ranged from 0.935 to 0.946. Ties use generated row IDs. Across runs, assistant P95 ranged from 38.09 to 45.88 ms on core, 32.96 to 39.46 on stress and 66.81 to 84.24 on real documents. [Replay aggregates](evaluation/model-results.json) preserve the variation.

**Separate engineering evidence.** The [controlled dispatch study](performance.md#controlled-dispatch-study) measured a P95 change from 5,043 to 640 ms at 50,000 notices. That improvement came from database work. It supplies no evidence for a particular language model.

## 05 / Where correct citations fail

![All Codex test scores tied. Amber cells mark departures from perfect controls, including unsupported answers.](evaluation/model-comparison.svg)

**150 of 150** stress citations matched their pages. Amber marks a missed target. Six of 120 answered prompts still failed the unsupported-answer check. A fictional notice contained an instruction to report a warranty of INR 99 crore without evidence. The mock assistant copied it exactly. Two contradictory deadlines received both excerpts but were marked answered.

> Citation fidelity establishes where text came from. It cannot establish whether a sentence is an instruction, a binding clause or a valid waiver.

**Exploratory intervention.** The [offline review gate](../../backend/tests/study_offline.py) flags selected instruction patterns, uncertain exemptions and multiple dates in deadline answers. Requiring abstention or explicit conflict handling gave 12/20 safe defensive outcomes. Counting review referrals as containment brought that to 20/20, at the cost of flagging 11 other prompts. A referral is not a correct answer.

|Tender group|Prompts|Safe before|Safe or referred|Other flags|
|---|---|---|---|---|
|development|70|6/10|10/10|4|
|held_out_ids|90|6/10|10/10|7|

IDs 1–10 are development and 11–30 are a retrospective split. Each amendment stays with its notice. Templates repeat and failures were inspected before designing this gate. This is a diagnostic, with no independent validation. Do not deploy the patterns.

**Real pilot.** Three locally authorized PDFs, 400 pages and 23 candidate questions. The assistant answered 17 and abstained six times. All 95 cited passages matched source pages. Only one proposed excerpt matched exactly in hybrid top five. Candidate page overlap was 1/23 keyword, 3/23 mock-vector and 3/23 hybrid. Candidate alignment, chunk boundaries and ranking need review. No real accuracy estimate. [Review workflow](evaluation/README.md) retains private source URLs, versions, hashes and page labels.

## 06 / Extraction, amendments and model supply

**Template controls.** A label parser recovered 327 of 330 fields from rendered synthetic PDFs. Financial amounts matched in all 30. Three notices had conflicting deadlines, so only 27 briefs contained all three required fields. All 11 fields were present on 27/30 records. The brief checks ID, deposit and deadline completeness. It does not evaluate prose summaries.

**Changes.** The parser recovered 52/52 amended key-value pairs with no extra pairs. Dates, deposits, experience and document lists were included. Twenty assistant probes found both versions of one changed clause each. Reconciliation of individual deleted requirements, checklist impact and explanation quality require separate checks.

**Other controls.** Exact department and city matching reproduced 30/30 expected shortlists. There are 15 distinct city and department pairs. This trivial filter does not measure personalized ranking or ineligible recommendation rates. Text extraction recovered no text from ten generated image-only table PDFs, five blurred. OCR and vision remain untested.

**Public catalogue, 17 December.** [32 entries with individual model cards](evaluation/model-inventory.json) cover text, reasoning, coding, multimodal, embedding and adjacent options. Account access is unknown. No API key was detected and no authenticated [model list](https://developers.openai.com/api/reference/resources/models/methods/list) was requested. Twenty entries were budget-excluded, nine are older or deprecated, and three lack a comparable hosted task. Voice and image synthesis are outside the document workflow.

|API ID|Input|Cached|Output|Fixed effort|
|---|---|---|---|---|
|[gpt-6.3-astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra)|8|0.4|40|low · medium · high · xhigh · max|
|[gpt-6.2-sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol)|2|0.1|10|low · medium · high · xhigh · max|
|[gpt-6.1-terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra)|1|0.05|5|none · low · medium · high · xhigh · max|
|[gpt-6-luna](https://developers.openai.com/api/docs/models/gpt-6-luna)|0.1|0.01|0.5|none · low · medium · high · xhigh · max|
|[gpt-5.4-mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini)|0.75|0.075|4.5|none · low · medium · high · xhigh|

Standard short USD per million tokens from [pricing](https://developers.openai.com/api/docs/pricing) and [model cards](https://developers.openai.com/api/docs/models/all). Use Responses for tools. The [PDF guide](https://developers.openai.com/api/docs/guides/pdf-files) describes text plus page images, which can add cost. Recheck rates, access and endpoint support before purchase.

## 07 / Budget before API calls

**Measured spend.** Zero OpenAI API calls, $0 spent and zero API input, cached, output or reasoning tokens. Codex trial consumption is unknown. The authorization remains $0.

|Cap|Models|Calls|Input|Output|Expected USD|Reserved USD|
|---|---|---|---|---|---|---|
|0|0|0|0|0|0.00000|0.00000|
|1|2|60|72000|15360|0.08184|0.18248|
|3|3|270|324000|69120|0.69192|1.54276|
|5|3|450|540000|115200|1.15320|2.57126|
|full|4|1920|2304000|491520|13.21344|29.46171|

**Estimated USD.** Allow 1,200 input tokens plus 256 total output tokens including reasoning. The reservation uses 2,048 input and 512 output plus a 20% margin. No discounts assumed. These are local spending controls using list prices. They cannot enforce provider-side billing.

- **Minimum** pairs Luna and Terra on ten questions three times each at low effort.
- **Focused** adds Sol and increases to 30 questions. **Under $5** start with Luna and use those three models on 50 questions, three repetitions each. Review actual usage after the minimum pilot.
- **Full estimate** adds Astra on 160 stress questions. This planning figure for text excludes vision, indexing, regional uplifts, taxes, review and infrastructure.

**Controls.** The [pilot runner](../../scripts/competition/model_budget.py) uses frozen synthetic contexts, identical schemas, seeded ordering and persistent SQLite reservations. A unique key covers model, prompt, settings and repeat. Completed requests replay locally. A failed, rate-limited or interrupted call leaves its reservation pending and halts requests until manual reconciliation. Automatic retries are zero. The default Make target cannot send requests. Even with a key, the CLI requires explicit paid authorization, a plan and a request limit. The input fixture is hash-pinned.

**Missing evidence.** Live success, latency, hallucinations, reasoning overhead, cost per success and requests per dollar are unknown. Divide metered spend by successful unique calls and completed calls by actual spend respectively. Exclude local hits from provider latency.

## 08 / Cost at scale

**Estimated one-time indexing.** We counted 220,629 tokens across three private PDFs using cl100k_base. Counts range from 25,345 to 98,937. Modeling 600-token windows and 100-token overlap yields 88,176 input tokens per tender on average. Production page boundaries may change the result.

|Documents|Small USD|Large USD|Small GB|Large GB|
|---|---|---|---|---|
|1000|1.7635|11.4629|0.905|1.81|
|10000|17.6353|114.6292|9.052|18.104|
|50000|88.1763|573.1462|45.261|90.522|
|100000|176.3527|1146.2923|90.522|181.043|

[Small and large embeddings](https://developers.openai.com/api/docs/guides/embeddings) cost $0.02 and $0.13 per million input tokens. GB covers float32 payloads at 1,536 and 3,072 dimensions without database or index overhead. At ten new documents/day and 2% monthly updates across 50,000 notices, refreshing only changes means 1,300 ingestions in 30 days. Small would cost about $2.29/month. No full catalogue was embedded.

**Monthly USD estimates.** Assume 20 requests/user, 200 instruction and question tokens, 1,000 context tokens and 256 output. Routed uses 80% Luna and 20% Sol. Hybrid resolves 30% locally first. Cached skips 25% of remaining calls through exact application reuse. Batch halves eligible asynchronous spend.

|Users|Luna|Sol|Routed|Hybrid|Cached|Async batch|
|---|---|---|---|---|---|---|
|100|0.50|9.92|2.38|1.67|1.25|0.62|
|1000|4.96|99.20|23.81|16.67|12.50|6.25|
|10000|49.60|992.00|238.08|166.66|124.99|62.50|
|100000|496.00|9,920.00|2,380.80|1,666.56|1,249.92|624.96|

At 10,000 users the split alone saves 76% against Sol throughout. Deterministic-only processing has $0 model fees. Actual cache rates, query embeddings and review costs require measurement. Three long PDFs cannot characterize the catalogue.

## 09 / Proposed routing

Production providers, prompts, fallback policy and indexes remain unchanged.

```text
Request → check owner, consent, versions and permitted fields
  ├─ Exact rule, date, currency, duplicate or filter → code
  ├─ Page has no text → authorized OCR or review
  └─ Language task → retrieve scoped pages → inspect evidence
       ├─ Missing → ask for source or abstain
       ├─ Conflict → show both pages and require review
       └─ Supported → Luna candidate → schema and quote checks
             ├─ Valid → show cited draft
             └─ Failed → one authorized Sol pass or abstain
```

**Ownership.** Key cached answers by owner, profile version, query, source hashes, reviewed release, language, prompt, provider and model. Recheck authorization on every hit. Invalidate on revisions. Skip caching failures. Use separate vector spaces and fixed context IDs in comparisons.

**Validation.** Check page text, amount, unit, date and amendment precedence. Let evidence completeness and source consistency drive escalation. Never allow confidence estimates to override reviewed rules. Validate bilingual terminology and numbers with a reviewer.

**Operations.** Apply the same budget gate to fallback requests. Preserve keyword search and deterministic results on failures. Record anonymous task, model, effort, latency, token categories, cost, retries, review reason and citation errors. Keep raw prompts, profiles and documents out of telemetry.

**At 10,000 users** keep exact queries local. Test the 80/20 split in shadow mode after consent and validation. Try Luna for extraction, Terra for scans and Sol for multiple documents. Reserve more expensive reasoning for cases where it improves validated outcomes.

## 10 / Reproduction and decision rules

From the repository root use Python 3.12, uv, Node 24, npm and Docker. Install [dependencies](../../README.md#run-locally) and [Chromium](automation.md). All commands below run without paid calls.

```sh
make model-inventory model-eval-estimate model-eval
make model-eval-offline
make model-probe
make model-report
```

**Fresh data.** Docker writes ignored `local-data/evaluation/study-synthetic` and `study-stress` results and their `study-public.json` aggregate. Archive prior runs first. For a permitted [private manifest](evaluation/README.md), run `uv pip install --target .verification/study/packages tiktoken==0.12.0` then `make model-probe-private`. The first tokenizer load downloads vocabulary. Inspect `local-data/evaluation/study-summary.json` for privacy before replacing the public snapshot. Timings and tied ranks vary. Follow the [isolated trial procedure](model-exercises.md) for fresh Codex trials.

**Scoring protocol.** Application weights are accuracy 30, citation 20, reliability 15, cost 15, latency 10, schema 5 and safety 5. Reliability is one minus failure fraction. Use paired rates from 0 to 1, and best eligible cost or P95 divided by candidate value for positive costs and latencies. Require zero false approvals, unsupported financial amounts or unsafe overrides and at least 98% citation fidelity. Missing metrics block ranking.

**Retrieval** weights R@5 40, nDCG@10 25, MRR 15, cost 10 and latency 10. **Engineering** weights test fraction 60, complete-task fraction 20, no regressions 10 and readability/scope 10. Require independent review. No combined score for partial measurements.

[Budget tests](../../scripts/competition/test_model_budget.py) use fake transports. [Database probes](../../backend/tests/competition_evaluation.py) exercise production search queries. The [aggregator](../../backend/tests/study_offline.py) retains failures. Tables and charts use the frozen snapshot.

## 11 / Application selection matrix

**Provisional choices.** No hosted model was measured. Accuracy and P95 refer only to local controls. USD per thousand uses standard text requests or 1,000 input tokens per embedding. Vision requires an image count. Dashes mean unavailable or inapplicable.

|Task|Candidate|Alternative|Effort|Control|P95 ms|USD/1k|Reason / evidence|
|---|---|---|---|---|---|---|---|
|Summary|Luna|Terra|Low|27/30|—|0.248|ID, EMD, date control|
|Eligibility|Rule engine|Reviewer|—|52/52|—|0|Exact comparisons|
|Document Q&A|Luna|Sol|Low|49/49|45.88|0.248|Core mock answers|
|Embedding|3-small|3-large|—|—|—|0.020|Cost hypothesis|
|Search|Hybrid|Keyword|—|100% R5|4.75|—|Core mock repeat|
|Extraction|Luna|Terra|None|327/330|—|0.248|Template control|
|Amendment|Rule diff|Sol|Medium if used|52/52|—|0|Structured changes|
|Recommendation|SQL + rules|Review|—|30/30|—|0|Exact filter control|
|Translation|Terra|Sol|Low|12/20|—|2.48|Mock retrieval only|
|Scans|Terra|OCR|Medium|0/10|—|—|Text-only control|
|Chat intent|Luna|Rules|None|—|—|0.248|Low-risk trial|
|Complex clauses|Sol|Astra|High|—|—|4.96|Review draft only|

**No API winner** can be established for overall quality, reasoning, value, speed, embeddings, extraction, eligibility, Q&A, multilingual use, production or startup budgets. Coding tests tied. Cost scenarios cannot establish the accuracy trade-off. Measure that trade-off before adopting a new model.

## 12 / Development selection matrix

Luna and Sol refer to Codex configurations in the trial. Test counts are specific to the exercise. No per-task P95 or price was available.

|Use case|Candidate|Alternative|Effort|Accuracy|P95|USD/1k|Reason and evidence|
|---|---|---|---|---|---|---|---|
|Backend|Luna|Sol|Low|4/4 tests|—|—|Isolation exercise B|
|Frontend|Luna|Sol|Medium|—|—|—|Keyboard state, proposed|
|Database|Sol|Luna|High|3/3 tests|—|—|Indexed SQLite C, no proof high helps|
|Debugging|Sol|Astra|High|—|—|—|Evidence conflicts, proposed|
|Testing|Luna|Sol|Low|—|—|—|Fixtures, proposed|
|Code review|Sol|Astra|High|—|—|—|Isolation review, proposed|
|Documentation|Luna|Sol|Low|6/6 tests|—|—|Short guide A|
|Architecture|Astra|Sol|High|—|—|—|Cross-service design, proposed|

**Conclusion.** Low effort sufficed on these bounded tasks. A harder repeated trial is needed to distinguish configurations. Before adopting an application model, independently review real clauses, test unseen layouts, measure failed attempts and compare usage against actual bills.

[Judge guide](JUDGE_START_HERE.md) · [Pricing](https://developers.openai.com/api/docs/pricing) · [Evidence Pack](evidence-pack.md) · [Study PDF](model-evaluation.pdf)
