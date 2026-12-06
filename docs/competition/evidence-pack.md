# TenderPilot Codex Evidence Pack

**Provisional month-long contest pack · December 5, 2026 · source baseline `ebf314c`**

TenderPilot helps Indian small businesses and first-time government bidders
move from a notice to a preparation plan. Tender information can be spread
across the catalog entry, a bid document and later corrigenda. TenderPilot
connects relevant discovery results to exact citations, reviewed requirements,
a personal eligibility assessment and a checklist that can be reconciled when
the tender changes. The release demonstration uses a fictional pump-kit tender.

## Competition sources and scope

GeeksforGeeks confirms the month-long contest and distinguishes it from the
live workshop. The supplied presentation, *Day One on a Legacy Codebase*,
describes the workshop exercise and its five checkpoints
**Explain**, **Diagram**, **Test**, **Fix**, and **Pull request**. Its
submission slide tells workshop participants to provide a screenshot of the
read-only explanation, the open diagram and a public fork URL. Those are
verified workshop instructions. The deck does not establish the month-long
challenge's exact eight stage names, full rubric, entry deadline or policy on
other coding tools. [Organizer page](https://www.geeksforgeeks.org/build-with-codex)
· [Workshop slides](https://docs.google.com/presentation/d/1BnpXe7uQOPPOkP3xVwL1UPnocgLws-jEWFukKTNDk6E/edit?slide=id.p11#slide=id.p11)

The user-provided contest brief lists a public GitHub repository, meaningful
history, AGENTS.md, a Codex Evidence Pack and either a live URL or a runnable
release. Its provisional scoring is Lifecycle 30, Capability 25, Reasoning
20, Craft 15, and Problem and Originality 10. Confirm that brief against the
month-long contest form before publication. [Submission checklist](submission-checklist.md)

## Product and alternatives

Issuer portals provide original notices and document links. TenderTiger
advertises tenders, alerts and prequalification information where available.
TenderPilot's proposed distinction is the integrated workflow from a cited
clause through a reviewed personal assessment, document preparation and
corrigendum reconciliation. This is project positioning. The cited material
does not establish market adoption or competitor feature parity. [Source access study](../GEM_DATA_ACCESS.md)
· [TenderTiger services](https://static.tendertiger.com/Services.aspx?id=2)

## Development journey and attribution

Codex is the sole AI coding agent for current TenderPilot development.
The historical record and plan for collecting new, independently attributed
evidence are maintained in [Coding-agent attribution](coding-agent-attribution.md).

The rows below organize existing evidence for later mapping to the contest's
official stages. They are descriptive work areas. The five workshop
checkpoints provide a separate reference: the audit supports **Explain**,
the diagrams support **Diagram**, the verification reports support **Test**,
and the case studies support **Fix**. Git history supports review of change
sets. A competition pull request or screenshot of one is still missing.

| Work area | Genuine evidence | Attribution |
| --- | --- | --- |
| Problem and alternatives | [Phase 1 evidence](../evidence/build-with-codex.md), [source authorization investigation](../GEM_DATA_ACCESS.md) | Repository record. Retain workshop/session proof separately. |
| Scope and planning | [Implementation plan](../IMPLEMENTATION_PLAN.md), [AGENTS.md](../../AGENTS.md), [architecture decisions](../decisions) | User defined phase constraints and operational boundaries. |
| Initial implementation and interface | `8ba937a` core platform, `a73a380` redesign, [fixture screenshots](../evidence/redesign/README.md) | Git establishes the changes. The specific tool is unconfirmed for individual early commits. |
| Document indexing and assistant | `701ee8a` protected hybrid retrieval, `57765e3` evidence assistant, [Phase 8 verification](../architecture/phase-8-verification.md) | Repository evidence. The Phase 9 Codex session records retrieval debugging and regression changes. |
| Reviewed advice and preparation | `f8172d6` eligibility, `8b4ee16` Gemini, `2381804` preparation | Codex implemented the core Phase 9, Gemini and Phase 10 workspace flows. Cursor verified Phase 10 and fixed the citation link's accessible name. [Cursor verification record](../architecture/bid-preparation.md#verification) |
| Regression and debugging | [Case studies](#engineering-case-studies), [evaluation summary](evaluation.md) | Historical Phase 10 browser and regression work remains credited in the [attribution record](coding-agent-attribution.md#historical-cursor-work). New verification is recorded independently. |
| Automation, security and performance | `6ae2c74` recommendations and alerts, `ebf314c` alert progress and judge packaging, [Phase 12 performance](../architecture/production-performance.md) | Git and reports establish implementation and measured results. Tool authorship of these changes is unconfirmed in the evidence used here. |
| Release and communication | [Judge runbook](../judge-demo.md), [release checklist](submission-checklist.md), [Phase 13 audit](publication-audit.md) | Phase 13 Codex session reorganized the documentation, reviewed publication risks and rehearsed the official release. User owns publishing and submission. |

Representative prompts from the available Codex conversation, paraphrased for
sharing, asked to validate the GeM form/CSRF contract without bypassing access
controls, measure Neon and Valkey latency before changing readiness budgets,
keep candidate extraction separate from approved eligibility rules, run the
Gemini smoke test on synthetic data with a ₹0 cap, and build an offline
preparation workspace that survives corrigenda. Add redacted excerpts or
organizer-accepted session identifiers where the contest form requires them.
Git commit authorship alone cannot attribute work to a coding tool.

## Engineering case studies

### A. Readiness over a cloud connection

The user reported a successful Neon `SELECT 1` in **6.35 s**, a successful
Valkey PING in **0.47 s**, and a readiness 503 around **5.014 s** after a VPN
mitigated an earlier DNS failure. The fixed readiness deadline expired before
the cold PostgreSQL check completed. TenderPilot now uses concurrent checks,
separate connection, query and readiness budgets, sanitized diagnostics, and
persistent-process pool reuse. The deployment guide records the measured
cold-start basis for the suggested budgets. Phase 13 did not recheck Neon.
[Deployment diagnosis](../architecture/deployment.md)

### B. Retrieval and citation reliability

Keyword and semantic rankings are fused with Reciprocal Rank Fusion.
Retrieval filters to compatible document versions and embedding profiles.
The answer path validates exact passages and page citations and can abstain.
Phase 9 identified a missing disqualification synonym and an evidence filter
that discarded valid packaging and inspection clauses. Stable tie-breaking
and scoped matching fixed the synthetic regressions. The original fixture
then passed 34 factual support checks and four abstention checks.
[Retrieval architecture](../architecture/document-retrieval.md)
· [Diagnosis and rerun](../architecture/private-eligibility.md#verification-and-limitations)

### C. Gemini's structured-output rejection

The bounded live synthetic run hit HTTP 400 when Gemini rejected the nested
extraction schema. A smaller provider response envelope and full backend
validation fixed the failure. The verified workflow retained exact quote
and document-version checks and required a human to approve requirements.
The earlier run made 18 calls on a user-confirmed no-billing project. Phase 13
made no calls to Gemini. [Gemini smoke record](../architecture/gemini.md#phase-95-smoke-results)

### D. Reproducible eligibility and preparation

PydanticAI can identify candidate clauses. The approved revision drives
typed deterministic calculations, including Decimal financial comparisons,
conditional exemptions and readiness blockers. An assessment can become
stale when a profile, source or deadline changes. Reconciliation keeps
prior progress in history and reopens changed tasks for review.
[Private eligibility](../architecture/private-eligibility.md)
· [Preparation](../architecture/bid-preparation.md)

### E. Alert concurrency and fairness

The dispatcher takes a PostgreSQL transaction advisory lock and deduplicates
notifications by account and event key. Phase 12 added durable, rotating scan
progress so a busy first page does not cause later watches or searches to be
skipped repeatedly. Benchmarks still identify dispatch as a cost center.
[Dispatch behavior](../architecture/recommendations-alerts.md)
· [Performance measurements](../architecture/production-performance.md)

## Boundaries and next work

- The local demo uses deterministic mock providers. Reuse indexed chunks,
  authorized embeddings and bounded evaluations for any later hosted work.
- TenderPilot has no confirmed production deployment, live GeM ingestion
  permission, or measured real-tender eligibility accuracy. Full live
  Gemini and live summarization evaluations remain pending.
- Neon migrations, email enrollment and recovery delivery, and an
  always-on zero-cost hosted topology remain outstanding. Eligibility and
  preparation remain guidance for a bidder's review.
- Prioritize data-access agreements, real-tender validation, secure email
  delivery and measured operations before a commercial release.

[Architecture diagrams](architecture.md) · [Evaluation evidence](evaluation.md)
· [Demo recording plan](demo-script.md) · [Publication audit](publication-audit.md)

## Phase 15 verification addendum

**December 6, 2026 IST · Codex · source baseline `23cc8c7` plus Phase 15 changes**

A new 54-question annotation set was exercised against five synthetic PDFs
through real local PDF extraction and PostgreSQL/pgvector. Deterministic test
embeddings achieved hybrid Recall@5 of 56/56 expected references. The offline
assistant matched 63/63 quoted excerpts to their source pages and abstained on
all five designed negatives. Hosted checks were read-only. The live GeM and
Gemini trials still require explicit approval and verified access conditions.
[Phase 15 verification](../architecture/phase-15-verification.md)
