# Evidence index

Maps Evidence Pack claims to repository or live records. Status values:

- **Production verified** — checked against live URLs on 8 Dec 2026 IST  
- **Locally verified** — tests / synthetic fixtures / disposable infra  
- **Implemented** — code + docs present; not every path re-run for this pack  
- **Operator snapshot** — measured on the project’s hosted DB/tools by the builder  
- **Pending** — needs owner or organizer action  

| # | Claim | Status | Primary evidence |
| ---: | --- | --- | --- |
| 1 | Live frontend serves TenderPilot | Production verified | https://tenderpilot-india.vercel.app/ → `/sign-in`; `/tenders` 200 |
| 2 | Live API healthy and ready | Production verified | https://tenderpilot-api-eight.vercel.app/api/v1/health · `/ready` |
| 3 | Public GeM catalog visible in production | Production verified | Explore UI + GeM refs; [screenshot](../screenshots/20-production-explore-tenders.png) |
| 4 | GitHub repository exists | Implemented | https://github.com/chinmay97531/TenderPilot — private on 8 December, [public on 15 December](../final-review.md#completion-audit) |
| 5 | AGENTS.md present | Implemented | [AGENTS.md](../../../AGENTS.md) |
| 6 | Neon + pgvector + Valkey + S3 configured | Operator / Phase 15 | [phase-15-verification.md](../../architecture/phase-15-verification.md) |
| 7 | Google OAuth supported | Implemented | [authentication.md](../../architecture/authentication.md); live button capture **pending** |
| 8 | Hybrid retrieval + citation validation | Locally verified | [evaluation.md](../evaluation.md), retrieval docs |
| 9 | Deterministic eligibility | Locally verified | Phase 9 report in [private-eligibility.md](../../architecture/private-eligibility.md) |
| 10 | Bid preparation + reconciliation | Locally verified | [bid-preparation.md](../../architecture/bid-preparation.md) |
| 11 | Recommendations / alerts | Locally verified | [recommendations-alerts.md](../../architecture/recommendations-alerts.md) |
| 12 | Serverless GeM ingestion path | Implemented | `5afdd37`, [production-deployment.md](../../architecture/production-deployment.md) |
| 13 | RA vs bid PDF URL fix | Implemented | `8856ed5` |
| 14 | Ingestion diagnostics / multi-run admin | Implemented | `a63f831`, [build-with-codex.md](../../evidence/build-with-codex.md) |
| 15 | Operator corpus ~1000+ stored GeM PDFs | Operator snapshot | Application DB counts 8 Dec 2026 |
| 16 | Embedding backlog under Gemini free-tier cap | Operator snapshot | Quota 429 RetryInfo; drain waiter |
| 17 | Codex sole agent for *new* work | Policy | [coding-agent-attribution.md](../coding-agent-attribution.md) |
| 18 | Phase 10 verification by a separate AI assistant | Disclosed | Same attribution doc — **organizer confirmation pending** |
| 19 | Synthetic UI screenshots | Local captures | [screenshots/README.md](../screenshots/README.md) |
| 20 | Judge nginx rehearsal | Locally verified | [release-verification.md](../release-verification.md) |
| 21 | Codex regression checks, 15 December 2026, base `a428277` | Locally verified | [Test and build results](../evidence-pack.md#12-testing-evaluation-and-benchmarks) |

## Contest submission checklist (official)

From [GfG access / challenge page](https://www.geeksforgeeks.org/build-with-codex-access-code):

1. Public GitHub repo with commit history and AGENTS.md  
2. Codex Evidence Pack of stages and models used  
3. Live URL or runnable release  

Judging: Lifecycle 30 · Capability 25 · Reasoning 20 · Craft 15 · Originality 10.
