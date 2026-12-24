<p align="center">
  <img src="frontend/public/brand/tenderpilot-india.png" alt="TenderPilot India" width="250" />
</p>

<h1 align="center">TenderPilot</h1>

<p align="center"><strong>Find tenders. Check eligibility. Prepare your bid.</strong></p>

TenderPilot helps Indian suppliers search public tenders, check requirements against their business profile and see what an amendment changes in their bid checklist.

[Live application](https://tenderpilot-india.vercel.app/) · [Try Live Demo](https://tenderpilot-india.vercel.app/demo) · [Judge guide](docs/competition/JUDGE_START_HERE.md) · [Competition Evidence Pack](docs/competition/evidence-pack.md) · [Captioned walkthrough](docs/competition/demo/assets/tour.mp4)

[OpenAI Model Evaluation & Reasoning-Effort Study](docs/competition/model-evaluation.md) · [PDF](docs/competition/model-evaluation.pdf)

[90-second local judge tour](http://127.0.0.1:3000/judge) · [Engineering explorer](http://127.0.0.1:3000/engineering) · [Local judge dashboard](http://127.0.0.1:3000/judges) · [Real tender review](http://127.0.0.1:3000/real) · [Execution ledger](docs/competition/execution.md) · [50-PDF evaluation](docs/competition/evaluation/README.md#expanded-field-sample--22-december-2026--codex--8107186-plus-changes)

## For competition judges

1. Install Node.js 24, then run `cd frontend && npm ci` from this checkout.
2. Start the frontend with `npm run dev -- --hostname 127.0.0.1`.
3. Open [the guided tour](http://127.0.0.1:3000/judge). Compare the first-time bidder with an MSME, trace the July deadline extension and download a PDF. These local routes need no backend, login or API key.

The two archived IIT Kanpur tenders use selected conditions and illustrative profiles. The separate [sample demo](http://127.0.0.1:3000/demo) uses fictional data, scripted questions and [precomputed assessments](backend/scripts/export_demo.py). Hosted and local versions may differ.

In the sample demo, choose **First-time bidder**, open **Water pump kits**, ask about the deposit and open page 2. Select **Can I bid?**, check the GST task and simulate a corrigendum. Compare the revised checklist with the result for an established MSME.

## Features

- Search GeM notices by reference, keyword, deadline or import date. Check source observations before relying on freshness.
- Ask questions across documents and inspect the cited page. First-time bidders can open explanations of procurement terms.
- Compare reviewed eligibility requirements with account-owned facts and identify missing proof.
- Track saved searches, alerts and preparation tasks. Review changes after an amendment while keeping completed work.

## Product screenshots

[New terminal and walkthrough](docs/competition/screenshots/README.md#local-terminal) · [Local release checks](docs/competition/implementation-progress.md#terminal-upgrade)

![Local home with the backend intentionally disconnected](docs/competition/screenshots/terminal/after-home-1440.png)

Fictional bidder walkthrough

|Source page|Revised checklist|
|---|---|
|![Open the cited EMD clause](docs/competition/demo/assets/citation-1440.png)|![Review the new declaration](docs/competition/demo/assets/impact-1440.png)|

[Mobile assessment](docs/competition/demo/assets/assessment-390.png) · [Mobile amendment](docs/competition/demo/assets/impact-390.png)

[Full gallery and capture dates](docs/competition/screenshots/README.md) · [Narration](docs/competition/demo/narration.md)

## Architecture

The Next.js and TypeScript frontend calls a FastAPI modular monolith. PostgreSQL with pgvector stores notices and document evidence. Valkey supports caching and Celery jobs. Persistent deployments can run a separate worker and Beat scheduler. The hosted serverless path uses bounded scheduled runs.

[Architecture diagrams](docs/competition/architecture.md) · [Design decisions](docs/decisions/) · [Deployment](docs/architecture/production-deployment.md)

## Engineering results

**22 December 2026 · Codex · local candidate based on 9494fd0.** The new `/judge` and `/engineering` pages run without an account or API. The catalog requires a backend. The [source check](docs/competition/automation.md#terminal-workflows) exercises delayed and failed imports. A working tour does not establish live GeM freshness. [Model experiments](docs/competition/model-selection.md#terminal-transfer-study) · [Performance](docs/competition/performance.md#terminal-measurements) · [Optional local OCR](docs/competition/evaluation/README.md#scan-review)

**22 December 2026 · Codex · 8107186 plus local changes.** [Field study](docs/competition/evaluation/field-study.json) inspected 50 PDFs. The offline assistant ran 203 provisional questions on 26 text-bearing files. It reproduced 448 cited passages, but only 59 draft excerpts appeared in the top five. All answers still need independent review. Twenty-four files need OCR. The [catalog benchmark](docs/competition/performance.md#catalog-and-cache-follow-up) found 42.9% fewer SQL calls per overview and mixed P95 latency.

Codex recorded these **local** results on 16 December 2026 using `8c66fc4` with working changes.

- [Controlled benchmark](docs/competition/performance.md#controlled-dispatch-study) at 50,000 synthetic notices reduced dispatch P95 from 5,043 to 640 ms and SQL calls from 375–403 to 46–47.
- [Five synthetic PDFs](docs/competition/evaluation/optimized/report.md) yielded 100% recall@5 and 22.86% precision@5. All 52 eligibility cases matched. The [three-document pilot](docs/competition/evaluation/README.md) still needs independent labels.
- [Verification log](docs/competition/implementation-progress.md#optimization-handoff) records 243 backend and 92 frontend tests passed, plus Chromium, Firefox and WebKit walkthroughs.

[Lifecycle](docs/competition/lifecycle-matrix.md) · [Model evidence](docs/competition/model-selection.md) · [Engineering cases](docs/competition/debugging-case-studies.md) · [Release checklist](docs/competition/submission-checklist.md)

## Run locally

For the full application, install Docker Compose, Python 3.12, uv, Node.js 24, npm, Make and OpenSSL.

```sh
make setup
make infra-up
make migrate
```

Run `make backend` and `make frontend` in separate terminals. Start `make worker` for background jobs and `make scheduler` for Beat schedules. Open the [web app](http://localhost:3000) or [API docs](http://localhost:8000/docs).

[Development and troubleshooting](docs/development.md) · [Configuration](docs/configuration.md) · [Local catalog import](docs/development.md#populate-the-public-catalog) · [Service-backed judge demo](docs/judge-demo.md)

## Testing

Run `make lint typecheck test` for local checks. Run `make test-integration` against disposable Docker services. For full verification, install [Playwright browsers](docs/competition/automation.md#additional-local-verification--16-december-2026), then run `make verify` and `make test-browsers`. Use `make competition-check` for evidence and `make judge-kit` for the standalone demo source.

## Security and limits

Eligibility is advisory. Verify each requirement against the issuing authority’s documents. AI suggestions require review. Synthetic evaluations do not establish real-tender accuracy or live provider performance.

GeM connections default to 15 seconds (`GEM_CONNECT_TIMEOUT_SECONDS`, range 1–30). Administrators can use **Fetch GeM documents only** for a bounded listing and PDF run. Inspect [stage results and bounded document recovery](docs/architecture/gem-document-pipeline.md#serverless-recovery) at `/admin/ingestion`. A synchronized listing may have no verified PDF link. See [regional checks and retry handling](docs/architecture/production-deployment.md#diagnosing-gem-connectivity).

Keep `FETCH_DATA` and `GEM_LIVE_AUTHORIZED` disabled without permission. For approved reverse auctions, the opt-in [PDF cover check](docs/architecture/gem-document-pipeline.md#automatic-reverse-auction-verification) (`GEM_VERIFY_AUCTION_PDFS=true`) verifies the auction number before storage and extraction. Check [ingestion status](docs/competition/freshness.md) before claiming daily coverage. Live GeM access, production email and commercial rights require owner review. No repository-wide license has been established.

## Author

[Chinmay Mittal](https://www.chinmaymittal.dev/) · [GitHub](https://github.com/chinmay97531)

Codex is the sole AI coding agent for current work. See the [Phase 10 attribution](docs/competition/coding-agent-attribution.md).
