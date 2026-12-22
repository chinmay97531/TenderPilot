# Local performance · Codex · 15 December 2026 · 744f9e8 plus working changes

[Initial results](benchmarks/initial.json) · [Final results](benchmarks/results.json) · [Guarded runner](../../backend/app/modules/benchmark_production.py) · [Extraction](../../scripts/competition/performance.py)

## P50 / P95 milliseconds

|Workload|1,000|10,000|50,000|SQL calls at 50k|
|---|---:|---:|---:|---:|
|catalog_listing|9.54 / 19.07|11.61 / 14.64|24.95 / 26.80|2–2|
|catalog_search|10.51 / 14.30|20.61 / 27.44|108.42 / 215.80|2–2|
|catalog_detail|8.69 / 17.42|12.26 / 38.38|8.88 / 12.16|3–3|
|catalog_overview|23.14 / 33.50|97.93 / 129.57|180.62 / 339.80|7–7|
|catalog_imported|12.02 / 17.32|45.53 / 92.60|78.60 / 93.03|2–2|
|eligibility_public|9.90 / 15.12|13.56 / 25.92|7.30 / 10.73|9–9|
|hybrid_preview|9.69 / 13.68|11.42 / 17.35|5.41 / 6.80|2–2|
|recommendations_cold|57.07 / 161.89|86.63 / 651.97|146.40 / 239.60|12–12|
|recommendations_warm|14.06 / 17.21|14.58 / 27.45|8.01 / 15.70|5–5|
|alerts_next_dispatches|887.07 / 1306.06|1639.38 / 3347.59|4944.21 / 5799.27|381–394|

Each scale completed 511 timed operations, 30 per repeated workload plus one first dispatch. All 1,533 final operations returned expected shapes or met the harness checks, zero measured errors. The first dispatch took 969.54, 1,028.24 and 4,891.53 ms respectively. A prior incomplete attempt aborted after the cache assertion when reviewed pages bypassed Valkey. The fix rechecks reviewed releases as a batch. The final harness validated cache misses and hits. The failed attempt is excluded from the completed run denominator.

## Initial → final P95 in milliseconds

|Workload|1,000|10,000|50,000|
|---|---:|---:|---:|
|catalog_listing|11.99 → 19.07|11.47 → 14.64|43.14 → 26.8|
|catalog_search|9.46 → 14.3|18.77 → 27.44|390.57 → 215.8|
|recommendations_cold|37.45 → 161.89|46.55 → 651.97|170.76 → 239.6|
|recommendations_warm|10.37 → 17.21|7.16 → 27.45|23.27 → 15.7|
|eligibility_public|10.22 → 15.12|8.43 → 25.92|32.97 → 10.73|
|hybrid_preview|9.8 → 13.68|7.04 → 17.35|11.78 → 6.8|
|alerts_next_dispatches|818.79 → 1306.06|889.3 → 3347.59|11134.46 → 5799.27|

The initial run preceded the catalog and recommendation changes. The scales, serial sampling and service images match. The final suite adds detail, overview and import reads, which also warm the database. Concurrent test and build activity varied, fixtures have generated IDs and deadlines, and Docker was restarted between sets. Treat changes as descriptive, without inferring speedups. Cold recommendations at 10k deserve a quiet-host rerun. At 50k the alert dispatcher makes hundreds of statements. Keep dispatch off interactive paths and profile batched watch processing before increasing throughput.

## Reproduce

From the repository root with Docker Desktop or Engine and Compose, Python 3.12 and locally available project images, run

```sh
docker build -t tenderpilot-backend:latest backend
docker pull pgvector/pgvector:0.8.7-pg17-bookworm
docker pull valkey/valkey:8.1.12
make benchmark
```

The [Compose fixture](../../backend/benchmarks/compose.yml) uses Linux aarch64 for the recorded run, Python 3.12.16, PostgreSQL 17.12, pgvector 0.8.7, Valkey 8.1.12, a 768 MiB database tmpfs and 32 MiB cache tmpfs. The runner reached about 150 MiB peak RSS. Each scale uses a new disposable project with no external network. Outputs stay under .verification/performance. Plans and SQL counts are available locally. The published extracts omit query plans.

ASGI calls are in-process, concurrency one, with one untimed warm-up except dispatch. Cold and warm describe recommendation cache state. They exclude serverless startup, WAN and hosted costs. Catalog size includes hidden rows. Eligibility measures reading an existing reviewed assessment. The evaluation report separately times rule execution. Hybrid retrieval uses mock embeddings and 100 chunks in the selected tender at each scale.

## Frontend navigation

[Chromium navigation samples](benchmarks/navigation.json) · local production build, 1440×900, warm server, no network throttling. Use `npm run test:e2e -- --measure` in frontend after the [production build](demo/recording-guide.md). The script asserts a successful response and waits for the heading and hydrated theme control. It reports browser loadEventEnd from navigation start, excluding time to complete the tour. This is a separate run from the API benchmark.

|Context|Successful navigations|Median ms|Nearest-rank P95 ms|
|---|---:|---:|---:|
|fresh|20|80.55|132.20|
|reload|20|34.65|40.20|

## Completion audit repeat · 15 December · 744f9e8 + public sync changes

[Repeat measurements](benchmarks/audit.json) include the new public row sync and overdue job projection. Same isolated runner and 1,533 operations. Concurrent local builds and test suites competed for machine resources during parts of this run. This is a stress observation with uncontrolled host load. It cannot isolate the effect of the query change. The earlier final table above remains the comparison used by the original report. The repeat shows why a fixed performance claim would be misleading. Profile alert dispatch in particular before scaling.

|Workload|1,000|10,000|50,000|SQL calls at 50k|
|---|---:|---:|---:|---:|
|catalog_listing|6.82 / 7.90|15.16 / 25.60|24.50 / 31.43|2–2|
|catalog_search|12.34 / 16.08|36.66 / 51.31|102.75 / 128.61|2–2|
|catalog_detail|13.93 / 74.28|11.77 / 16.05|3.81 / 4.41|3–3|
|catalog_overview|35.13 / 76.20|123.94 / 184.30|146.46 / 194.19|7–7|
|catalog_imported|15.76 / 29.38|54.14 / 78.22|56.33 / 760.92|2–2|
|eligibility_public|8.80 / 10.57|17.70 / 27.54|15.58 / 21.37|9–9|
|hybrid_preview|8.03 / 11.03|7.80 / 10.04|6.85 / 30.06|2–2|
|recommendations_cold|64.33 / 91.12|124.15 / 386.43|136.83 / 754.09|12–12|
|recommendations_warm|9.27 / 11.48|16.31 / 21.05|12.70 / 41.37|5–5|
|alerts_next_dispatches|745.97 / 2127.38|1105.00 / 5329.52|4841.85 / 12010.74|380–395|

## Controlled dispatch study

Codex · 15 December 2026 measurements · baseline 8c66fc4 versus local changes. [Before](benchmarks/controlled-before.json) and [after](benchmarks/controlled-after.json) retain latency, SQL ranges, notification ranges, sampled plans and process memory. The earlier audit's 12,011 ms P95 under competing load is excluded from the improvement calculation.

Run `make benchmark` once per revision with the prerequisites above. Retain each .verification/performance folder before the next invocation. Same harness, service images, sample sizes and serial work. No concurrent builds or unrelated tests. Docker Desktop was initially stopped. The first command failed before measurement, then succeeded after startup. A browser download finished early in the second run. Fixtures regenerate IDs and dates. The samples are equivalent workloads, not paired identical rows.

|Notices|Repeated dispatch P95 ms|SQL per dispatch|Cold recommendations P95 ms|Warm recommendations P95 ms|
|---:|---:|---:|---:|---:|
|1,000|945.97 → 312.39|391–408 → 50–51|86.58 → 40.69|13.19 → 12.16|
|10,000|1,228.70 → 565.50|389–411 → 46–47|163.33 → 114.66|6.98 → 10.41|
|50,000|5,043.15 → 640.10|375–403 → 46–47|207.62 → 100.53|7.39 → 6.99|

At 50k, median dispatch fell from 4,847.23 to 573.46 ms. P95 fell 87.3%. Even comparing the lowest old count with the highest new count gives 87.5% fewer statements. Cold requests used nine statements instead of twelve and P95 fell 51.6%. Warm requests retained five statements. Warm P95 regressed at 10k. Each run completed 1,533 timed calls without harness failures. Peak runner RSS at 50k rose from 150.5 to 160.1 MiB.

### Investigation and decision

[Alert dispatcher](../../backend/app/alerts/service.py) originally read the latest corrigendum once per watch, called preference checks and inserted notifications individually. Each profile repeated eligibility history, candidate and release queries. The seed cycles 12 profiles over three categories. Each saved search also performed an exact count. At 50k, an example original search plan visited 14,894 heap rows using the search-vector and reference indexes. The optimized sample still costs 38.49 ms for one such search. Repeating indexed work dominated the opportunity for savings. No additional index was justified by these plans. EXPLAIN sampled expensive reads, not every write or the entire transaction.

- [Search windows](../../backend/app/repositories/tenders.py) read one extra result to decide whether to advance. Exact counts remain on the public endpoint. Identical serialized public filters share one window within a scan. Cursor updates retain the existing per-search locks and timestamps.
- [Ranking](../../backend/app/eligibility/recommendations.py) reuses public candidates for matching tokens, day floor, contract ceiling and ordered search filters within one invocation. The first 200 distinct candidates still win. A full prefix cannot be displaced by appended matches. All saved filters still participate in scoring. The selected rows already contain summaries. Requerying all summaries was redundant. User-specific scores, assessment pairs, fingerprints and cache validity remain separate. The cold sample used ix_tenders_closing_id. No shared persistent bidder cache was added.
- Fetch latest corrigenda together, check recipient preferences in bulk and insert up to 500 notifications per statement. Existing unique owner/key conflicts suppress retries. RETURNING counts only newly inserted rows. The advisory transaction lock still covers scans, cursor changes and delivery. Rollback preserves retryability. Parallel writes and cross-dispatch caching would complicate these guarantees.
- [Regression](../../backend/tests/test_phase12_worker_data.py) compares windows with public pages, joint and separate ranking, assessment isolation, opt-outs, redaction and duplicates across a 500-row boundary. [Concurrent replay](../../backend/tests/test_phase11_alerts.py) covers ownership and repeated dispatch. At 50k the observed repeated notification ranges were 240–262 and 240–263. Randomized scan order affects reminders. These ranges cannot prove individual identity equivalence.

The optimization trades memory for fewer round trips. More diverse filters reduce reuse. Dispatch still processes saved searches sequentially, and profile-specific scoring remains CPU work. The [previous unsuccessful broad cache bypass](final-review.md) explains why freshness checks remain. No production capacity or model-speed claim follows from these tests.

## Catalog and cache follow-up

22 December 2026 IST · Codex · [Three complete runs](benchmarks/catalog-study.json) · base `8107186` with timing instrumentation, then grouped facets, then the final candidate including the first-review cache fix. Run `make benchmark` separately for each version. The baseline uses the original application queries with the same instrumented harness. Save each .verification/performance output before repeating. An interrupted run is excluded.

The [catalog query](../../backend/app/repositories/tenders.py) batches source, department and category counts and keeps sorting and top-ten limits in PostgreSQL. Overview SQL calls fell from seven to four per request (42.9% fewer) at every scale. The [cache check](../../backend/app/eligibility/recommendations.py) also detects a first review published for a previously unreviewed listing. It does not discover new candidates outside the cached page until expiry.

Overview P50/P95/P99 in milliseconds, 30 requests per cell. P99 is the sample maximum.

|Tenders|Baseline|Grouped facets|Final candidate|
|---:|---:|---:|---:|
|1,000|16.58/21.64/23.30|14.20/18.69/20.56|13.87/18.15/18.60|
|10,000|51.28/56.28/59.15|42.16/50.68/53.47|51.05/99.36/109.48|
|50,000|141.76/222.90/244.81|109.68/266.91/284.03|110.48/127.28/133.68|

At 50k the final overview median fell 22.1%. Serial throughput rose from 6.43 to 8.89 requests/s. Runner CPU for the 30 requests fell from 512 to 414 ms. Peak runner RSS for the full 50k workload was about 159 MiB in both runs. Each complete run passed all 1,533 timed validations across three disposable databases. This measures one local client, excluding network, database CPU and production concurrency. Fixtures regenerate IDs, and host load varied. No builds ran during the timed samples.

Tail latency varied in both directions. The first grouped run had a worse 50k P95, and the final 10k P95 also rose. At 50k, cold recommendation P95 rose from 129.14 to 235.43 ms, warm fell from 21.67 to 16.97 ms, and subsequent dispatch rose from 664.72 to 740.29 ms. SQL ranges stayed at nine, five and 46–47 respectively. No general tail improvement is established. The [budget check](../../scripts/competition/performance.py) enforces query ceilings and sample counts on the fixture. Additional cache validation can cost more for pages with published reviews.

## Terminal measurements

22 December 2026 · Codex · `9494fd0` plus changes. [Raw local measurements](benchmarks/terminal.json). The homepage now requests one overview instead of the previous overview plus four independent listing reads. Active totals are suppressed on incomplete coverage. The full account dashboard retains the detailed market view.

|P95 in milliseconds|1,000|10,000|50,000|50k SQL|
|---|---:|---:|---:|---:|
|Overview|17.05|68.99|144.33|4|
|Cold recommendations|42.25|103.80|179.17|9|
|Warm recommendations|10.44|9.78|17.28|5|
|Alert dispatch|323.58|356.28|1867.98|46–47|

`make benchmark` used separate ephemeral stacks, 511 samples per scale including 30 per reported workload. The first launch found Docker stopped. After restart the budget gates passed. No builds ran alongside the measurements. A focused scan test ran near the end of the final scale. The 50k dispatch tail is substantially slower than the earlier controlled 640.10 ms. SQL volume remains in range. These runs do not isolate the reason for the difference.

[Mobile Lighthouse 13.9.1](benchmarks/terminal-mobile.json) used the extracted production build, Chromium 160 and simulated throttling, one navigation per route. The API was disconnected. Run mobile Lighthouse with performance and accessibility categories on the production build served over loopback to repeat. No field INP was captured.

|Route|Performance|Accessibility|LCP ms|CLS|Total blocking ms|
|---|---:|---:|---:|---:|---:|
|/|99|100|1369|0|66.5|
|/judge|100|100|1221|0.00038|47.5|
|/engineering|100|100|1209|0|12.5|

Unthrottled Chromium screenshot observations of the offline homepage at 1440, 768 and 390 px gave LCP of 304/80/56 ms before and 324/120/104 ms after. Only the first 650 ms after load was observed, one sample per width. This small comparison shows slower samples, with no inference about live traffic.

A separate Chromium check used light mode and reduced motion. Across six scripted judge stage actions, the maximum observed Event Timing durations at 360, 768, 1024, 1280 and 1440 px were 96, 120, 136, 144 and 176 ms. The observer collected nonzero interaction IDs above its 16 ms reporting threshold during a local run. These are lab samples and do not measure field INP.
