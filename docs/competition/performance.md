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
