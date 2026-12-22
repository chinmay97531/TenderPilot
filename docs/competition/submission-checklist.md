# Submission checklist · Codex · 16 December 2026 · 8c66fc4 + working tree

**Owner review pending.** [Public GitHub](https://github.com/chinmay97531/TenderPilot) includes the prior audit and the [hosted demo](https://tenderpilot-india.vercel.app/demo) is reachable. Publish the new evidence at the intended revision before submitting it. Verify any data freshness claims against operator records.

## Owner gates

- [ ] Confirm workshop date, one-month window, eligibility, exact stage names, form requirements and permitted historical tool use against the invitation and [public brief](https://www.geeksforgeeks.org/build-with-codex-access-code). Preserve the [Phase 10 disclosure](coding-agent-attribution.md).
- [ ] Review the entire publication set, history, licenses and media for permission, secrets and personal data. Include new files, root AGENTS.md and lockfiles. Exclude ignored private data and local verification logs.
- [ ] Rerun [verification](automation.md), publish the reviewed revision yourself and verify both Actions jobs for that SHA. Check public access in a signed-out browser.
- [ ] Link the current [Evidence Pack](evidence-pack.md) at the published SHA. Verify [eight stages](lifecycle-matrix.md), [recorded configurations](codex-sessions.md), benchmarks, limitations, screenshots and [three-minute video](demo/assets/tour.mp4). Older PDF and HTML snapshots omit this candidate.
- [ ] Supply a working live product or runnable release. Follow the [release procedure](#release-procedure). Confirm a judge can reach the intended version and complete the [tour](demo/judge-walkthrough.md) anonymously. Keep the simulation disclosure visible.
- [ ] Paste repository, pack and product or release URLs in the official form. Check them from a clean browser, submit personally and retain the receipt.

Independent review of the field sample, narrated editing and consented research would strengthen the evidence. The public brief does not establish these as mandatory submission fields.

## Publication review

Keep private evaluation inputs, review CSVs, provider credentials, transcripts, local logs, model trials, caches and raw exports out of Git. Review rights to distribute the footage and screenshots. Publish only the approved source, aggregate metrics and presentation assets. Treat the generated ZIP as a separate release attachment.

### Local candidate verification

Codex · 22 December 2026 IST · `8107186` plus working changes. The [packager](../../scripts/competition/release.py) generated 181 distinct entries, SHA-256 `3d0bd99bb0d1b6be466f36b5708e80595ca068795755d04d1f1ed033870b2ac9`. Every entry except the generated guide matched its frontend file. A fresh extraction passed `npm ci --offline --no-audit` with a populated cache, `npm run typecheck`, `npm run build` and `npm run test:e2e` with local Chromium installed. This included the dashboard, archived tender, PDF export, four eligibility states, expiry and 12 viewport and theme combinations. The repository build also passed `make test-browsers`. Repeat after any changes.

### Historical kit verification

Codex · 16 December 2026 · `8c66fc4` with working changes. The following digest and file counts apply only to that build. Rebuild with `make judge-kit` and verify the new archive before publication.

The judge packager restricts inputs to frontend configuration, versioned source and the explicitly reviewed browser helper. Two builds produced SHA-256 `97502e3708ec85989479db07d6702eaba2c264a5917a12da3abecb046d560b0a`. All 176 entries passed ZIP integrity checks. Every non-guide entry matched the public input file. The generated guide contains only setup and scenario instructions. A fresh ignored extraction passed npm ci, production compilation, the eligibility fixture and 12 Chromium walkthroughs. Installation needs registry access. Only the sample route runs without application services.

Final scan counted 35 modified and 16 new files, including the supplemental synthetic results and report under evaluation/optimized. No temporary or private files were found in the Git change list. Changed-text pattern checks and Git whitespace checks passed. Inspect the exact release set again before publication. Automated checks cannot establish all redistribution rights.

## Release procedure

Codex · 15 December 2026 IST · `744f9e8` with working changes. On 16 December, both CI workflows had succeeded on `8c66fc4`. Inspect the failed GeM job using authorized private logs before making any freshness claim. The owner controls Git, hosting and submission.

### Runnable alternative

After reviewing the candidate, publish the full source revision with the [README](../../README.md) and repeatable instructions. Run `make judge-kit` and attach the reviewed `local-data/competition/tenderpilot-judge.zip` as an optional companion. It contains frontend source, tests, assets and a lockfile. Extract it into an empty folder. With Node 24, run `npm ci`, then `npm run dev -- --hostname 127.0.0.1` and open [the judge dashboard](http://127.0.0.1:3000/judges). Verify the [archive](http://127.0.0.1:3000/real), PDF download and [simulation](http://127.0.0.1:3000/demo). The 22 December candidate supports all three without the API. It requires registry access for installation. The full application needs the backend and services.

### Existing Vercel production projects

1. Run `make verify` on the intended revision. Confirm the release SHA, record both known-good deployment IDs, check automatic production promotion settings **before pushing**, and arrange a maintenance and rollback window. Test previews against isolated infrastructure. Never attach production credentials to an untrusted preview.
2. Follow the [production variable inventory](../architecture/production-deployment.md) and [backend template](../../backend/production.env.example). In the backend project select root `backend`, Python 3.12, FastAPI entry `app/main.py`. Verify production app mode, pooled PostgreSQL with pgvector, verified TLS, Valkey, auth signing, private S3 permissions and configured provider budgets. Set `CORS_ORIGINS=["https://tenderpilot-india.vercel.app"]` for the single web origin. Use `DATABASE_POOL_MODE=null`, `INGESTION_EXECUTION_MODE=serverless`, protected `CRON_SECRET`, 240 seconds and eight documents within the 300-second function limit. Keep `FETCH_DATA=false` and `GEM_LIVE_AUTHORIZED=false` without permission. Review queued extraction and embedding costs before activating cron. Do not start duplicate Beat schedules.
3. Confirm a restorable database backup. From the approved migration environment with a direct migration role and verified target, run `cd backend`, `uv sync --locked`, `uv run --locked alembic heads`, then `uv run --locked alembic current`. Expect `0020_gem_coordination`. Only if behind on the same approved lineage, run `uv run --locked alembic upgrade head` and repeat current. Stop on unexpected drift or divergent heads. No new schema or environment keys in this candidate.
4. In backend Deployments, stage a production build from the reviewed SHA with production settings, verify it and promote it first. Check HTTP 200 on [readiness](https://tenderpilot-api-eight.vercel.app/api/v1/ready) and [overview](https://tenderpilot-api-eight.vercel.app/api/v1/tenders/overview). Require the freshness array and validate a dated `/api/v1/tenders?sort=imported&page_size=1` request. Check anonymous admin denial.
5. In the frontend project select root `frontend`, Next.js, Node 24, `npm ci`, `npm run build`. Set `NEXT_PUBLIC_API_BASE_URL=https://tenderpilot-api-eight.vercel.app/api/v1` at build time. Verify server-only API overrides and callback URLs. Stage and promote the same SHA. Check [home](https://tenderpilot-india.vercel.app/), import and deadline filters, [demo](https://tenderpilot-india.vercel.app/demo), keyboard navigation, reset and mobile layout. Check browser requests for unintended writes.
6. Verify [cron registration](../../backend/vercel.json) for 02:00 UTC (07:30 IST nominal), then inspect scheduled invocation logs and authenticated `GET /api/v1/admin/ingestion/status` after the daily window. Never probe the mutating cron route as a health check. Compare leases, budgets, listing failures, queues, alert dispatch and public observation times. Serverless cycles can dispatch alerts with remaining time. Confirm separate approved publication of private imports. See [diagnostics](freshness.md).
7. On regression restore the prior frontend deployment, then the API if necessary. Check readiness and routes again. Pause failing automation through the operator controls. Rolling back code does not restore data. Use the approved recovery plan for any database incident.

[Vercel promotion procedure](https://vercel.com/docs/deployments/promoting-a-deployment) · [Cron management](https://vercel.com/docs/schedules/cron-jobs/manage-cron-jobs)

### Further evidence

Independently review the 203 draft questions in the [real evaluation](evaluation/README.md), obtain reviewed profiles and source-check scans before including them in accuracy measurements. Authorize any paid provider experiment separately. Record genuine model and effort choices during future work. Run the [consented study](user-research/research-plan.md) and recheck usability findings. No participants were contacted.

## Terminal release · 22 December 2026

Codex · `9494fd0` plus local edits. The candidate ZIP has 206 entries, SHA-256 `0b7de39c16ff7cffbbd649b8c392bb68635733a0042ca7396ff5e9cb062c3e08`. Every file except its generated README matched the corresponding frontend input byte for byte. The initial extraction sat below another npm lockfile and Next inferred a parent workspace. Repeated in an isolated directory. The clean kit passed npm ci, type checking, 122 tests, production build and 132 automated accessibility scans in Chromium, Firefox and WebKit. No backend credentials were available to the tours.

- [ ] Confirm the workshop date, edit eligibility, evidence requirements and history disclosures. The [brief](https://www.geeksforgeeks.org/build-with-codex-access-code) specifies a month from the workshop. It gives the first and last lifecycle labels. Check the six middle labels against the invitation.
- [ ] Review the tracked diff and all new files including the [asset licenses](screenshots/README.md#local-terminal). Keep local-data, verification logs, raw sessions, OCR drafts, user information, review rows and service settings private. Distribute only the reviewed judge ZIP separately if desired.
- [ ] Review the [unpatched Pillow ImageMath advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). `cd backend && uv audit --locked --no-dev` reported one finding in 84 packages. No direct ImageMath use appeared in project code. No safe release was listed. Recheck before launch and update the lockfile when a fix is available. npm audit returned no advisories. Manual screen-reader and hosted account testing remain.
- [ ] Run `make verify`, `make test-browsers`, `make source-check`, then `make benchmark` independently. Run `make judge-kit`, test a fresh extraction and check its digest. Only the owner publishes the reviewed revision. Wait for backend and frontend Actions on that SHA.
- [ ] For Vercel, follow the [production runbook](../architecture/production-deployment.md#vercel-serverless-api-hobby). Confirm the backend project root is `backend`, the frontend root is `frontend` and both reference the reviewed revision. Preserve existing authorized secrets, serverless pool and budget controls. Verify Alembic head `0020_gem_coordination` before serving requests. No new migration, secret or cron change is required for this upgrade.
- [ ] Release the backend first. Confirm health and ready return 200 and review the public overview and source dates. Release the frontend with Node 24, npm ci and npm run build. Verify signed-out /, /judge, /engineering, /judges, /real, /demo and /tenders. Inspect the next permitted run for actual clean rows, completed documents and provider quotas. A frontend release cannot establish GeM connectivity. Revert to the prior deployment if regression checks fail.
- [ ] Verify the public repository with AGENTS.md and history, [Evidence Pack](evidence-pack.md) and hosted or runnable release from a signed-out session. Open the submission form from the official brief, provide the three URLs and required owner details, then save a receipt.
