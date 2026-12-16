# Bid preparation workspace

Phase 10 adds an account-owned preparation workspace on top of the reviewed
requirements and deterministic eligibility assessment from
[private eligibility](private-eligibility.md). Codex implemented the workspace,
checklist, finances, readiness rules, reconciliation, assistant explanations,
report export, and preparation screens. A separate AI coding assistant verified the implementation,
fixed one accessible-name defect in the citation link, and recorded the checks
below. The screens do not submit a bid to a government portal.

## Local setup

Apply migration `0012_bid_preparation` to an isolated local PostgreSQL database.
Do not apply it to Neon unless that deployment is explicitly approved. The
existing preview token, account signing key, and frontend origin stay as they
are. No new environment variable is required.

Use the offline providers for automated checks and local demonstrations:

- `RAG_PROVIDER=mock` with `RAG_ENABLED=true` when indexing a synthetic notice.
- `ASSISTANT_PROVIDER=mock` with `ASSISTANT_ENABLED=true`.

Preparation explanations do not call Gemini. Questions that match the
preparation phrases below are answered from the saved workspace. The
PydanticAI `bid_preparation` tool returns no data when the live provider is
enabled, so a model call cannot spend the API budget on this workflow.

An administrator reviews requirements first. A bidder then signs in, keeps one
business profile, runs the eligibility assessment, and opens **Bid preparation**
on the private tender page.

## Data model

Migration `0012_bid_preparation` adds two tables.

`preparation_workspaces` stores one JSON plan for a profile, tender, assessment,
and requirement revision. `version` increments on each change. `archived_at`
hides a workspace from the active slot. A partial unique index allows only one
non-archived workspace for each profile and tender. Profile, tender, assessment,
and revision foreign keys cascade on delete.

`preparation_history` stores the plan from before a reconciliation, keyed by
workspace and version. Deleting the workspace removes that history.

The plan keeps tasks, the document register, financial obligations, milestones,
source version IDs, and an optional working-capital estimate. Bidder notes and
self-checked availability stay in that plan. They are not treated as verified
tender evidence, and the workspace does not store identity documents, PAN,
bank statements, or other uploads.

## Checklist generation

Only requirements in the `verified` state become tasks. Each task ID is
`rule-` plus the stable requirement ID. The task keeps the requirement
revision, classification, eligibility status, citations, and a digest of the
reviewed rule, preparation facts, finding, and deadline. Unverified extraction
candidates are not turned into mandatory tasks.

Reviewed preparation facts may name a category, required documents, task
dependencies, financial terms, and official milestones. When the category is
omitted, the requirement category and selected fields supply one. Supported
categories include business registration, tax registration, financial records,
experience, technical compliance, certifications, OEM authorization, EMD,
performance security, declarations, and submission.

Document rows reuse declared profile proof for Udyam, DPIIT, audited
statements, and turnover certificates. The bidder can later record
availability, preparation status, expiry, a note, and a self-check. A
self-check is accepted only when the document is marked available and prepared.

Custom tasks are optional, limited to 30, and cannot replace a reviewed task.
Reviewed task dependencies cannot be edited by the bidder. Custom dependencies
must refer to current tasks and cannot form a cycle. The same cycle check runs
when an administrator saves a review.

## Finances, dates, and readiness

Amounts use `Decimal`. Obligations keep their stage and treatment: expense,
refundable deposit, security, or unknown; before submission, after award,
conditional, or unknown. Known upfront expenses and known upfront refundable
deposits are totaled separately. Post-award, conditional, unknown, and
conflicting amounts are counted and are not folded into those totals. A waived
obligation is excluded. A missing EMD amount is not invented; an EMD rule with
an exact reviewed value can supply an amount while its stage and treatment stay
unknown until the review states them. The working-capital figure starts from
the profile and can be replaced by the bidder. It is not added to the tender
obligations.

The submission deadline comes from the tender record. Other official dates come
only from reviewed milestones. Personal reminders are labeled separately and do
not become official deadlines. Dates are stored with a time zone and shown in
Asia/Kolkata.

Readiness is deterministic. `checklist_completed` means every applicable
mandatory task is prepared and no blocker remains. It does not mean the bidder
is eligible or that the bid can be submitted. Progress counts are task counts.
The status stays short of completion when evidence is missing or unchecked,
money terms are unknown, a prerequisite is unfinished, an exemption is
unresolved, coverage is incomplete, requirements conflict, the deadline is
missing, or the assessment is not potentially eligible. A passed deadline is
reported before a stale assessment. A stale assessment must be recalculated
and the workspace reconciled. An archived workspace is never ready.

## Reconciliation

A corrigendum, document change, or profile change makes the current assessment
stale. Reconciliation is refused until a new assessment matches the current
review. The previous plan is copied into `preparation_history`. Matching tasks
keep their notes. Unchanged tasks keep their status. A changed digest moves the
task to `needs_verification`. Removed reviewed tasks stay visible as
superseded. New reviewed tasks start unstarted. Custom tasks and personal
reminders are kept. A self-check is cleared when the document specification or
a related task changed.

## Assistant and report

The assistant answers these phrases from the current workspace, without a model
request: preparation workspace or readiness; outstanding mandatory tasks;
missing documents; financial obligations; upcoming deadlines; and changed
requirements. A suspicious prompt does not take this path. The explanation
states the deterministic readiness status and cites tender passages. Bidder
notes are not included. If the workspace is missing or stale, the answer says
so and does not invent a result.

`GET .../preparation/{workspace_id}/report` returns a JSON download. The page
`/development/tenders/{id}/preparation?report={workspace_id}` renders the same
workspace for printing. Both say the report is a personal preparation record,
not an official bid document. The print view includes the tender title and
reference, deadline, assessment, checklist, documents, finances, blockers,
citations, source versions, and the generation time.

## Protected API

All tender paths are under `/api/v1/development/tenders/{tender_id}/preparation`.
They use the existing preview gate, account session, origin check, and rate
limits. Another account receives 404 for a workspace, report, update, or
history record.

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/development/preparation` | Owned workspaces, newest first |
| `GET /` | Active workspace, archived list, profile, and deadline state |
| `POST /` | Create the active workspace, or return it when one already exists |
| `GET /{workspace_id}` | Current readiness, tasks, finances, and plan |
| `PATCH /{workspace_id}` | Task, document, reminder, estimate, reconcile, or archive |
| `GET /{workspace_id}/history` | Reconciliation snapshots |
| `GET /{workspace_id}/report` | JSON preparation report |
| `DELETE /{workspace_id}` | Delete an archived workspace at the expected version |

A bidder cannot set a reviewed task to exempt or not applicable. Those states
come from the eligibility assessment. Mandatory reviewed tasks cannot be
deleted. Creating a workspace after the official deadline is refused. An
archived workspace must be refreshed before it can change, and it must be
archived before it can be deleted.

## Verification

The separate assistant ran these checks against the Codex implementation. The readiness cases
are synthetic. They are not a measurement of real procurement accuracy.

| Check | Result |
| --- | --- |
| Preparation unit tests | 3 passed: 45 of 45 readiness scenarios, separate finance stages, and reconciliation |
| False-positive `checklist_completed` results | 0 |
| Disposable PostgreSQL and Valkey backend suite | 140 passed, 2 skipped. The skips are the existing opt-in external-provider tests. No Gemini calls were made. |
| Alembic on that disposable database | Upgrade through `0012_bid_preparation`, schema check with no drift, downgrade to `0011_private_eligibility`, and re-upgrade |
| Ruff lint and format | Passed |
| Mypy | Passed, 112 source files |
| Frontend tests | 48 passed, including workspace start, reconciliation, and the read-only report |
| ESLint, TypeScript, and Prettier | Passed |
| Production frontend build | Passed |

The integration test creates two synthetic accounts. The second account cannot
read, update, or export the first account's workspace. It also covers duplicate
creation, a rejected attempt to hide a mandatory task, document self-check,
financial totals, a personal reminder, the offline assistant explanation, a
corrigendum that preserves the earlier note, reconciliation history, and
deletion only after archive.

## Browser result

The Chromium walkthrough covered two synthetic accounts in the local preview.
The API listened on `127.0.0.1:8010` and the frontend on `127.0.0.1:3010`,
both pointed at a disposable PostgreSQL and Valkey pair.
`ASSISTANT_PROVIDER=mock`. The tender was the synthetic water-pump notice.
An earlier attempt stopped when the disk filled and Docker exited. After
space was recovered, the same isolated database was reused and the walk
below completed. These observations are from that synthetic fixture, not
from a live GeM tender.

The owner signed in, finished business onboarding with financial year 2024,
turnover, and an EMD budget, and ran the assessment. The eligibility page
showed “Verified requirements satisfied, subject to verification”. Creating
the workspace showed “Mandatory items incomplete” while the audited-statement
document was still unconfirmed, with a refundable deposit of INR 84500 and
the official bid deadline.

Saving the annual-turnover task as prepared, with the note “Saved owner
note”, moved readiness to “Verification required” and showed the unconfirmed
document blocker. Marking that document available, prepared, and self-checked,
then preparing the earnest-money task, showed “Preparation checklist
completed”. A citation opened the synthetic notice on page 1. The preparation
assistant answered that the applicable mandatory tasks are prepared and
reported checklist completed. The answer did not include the saved note.
The printable page showed “Personal preparation report”, the tender title,
and the saved note. The JSON report link pointed at that workspace.

A synthetic corrigendum changed the deposit to INR 85000 and dropped the
clarification date. Recalculation stayed potentially eligible. The workspace
showed “This workspace is stale”. Reconciliation showed “Checklist
reconciled.”, kept “Saved owner note”, showed INR 85000, marked the changed
turnover task “needs verification”, retained the superseded clarification
task, and moved the official deadline to 22 Jan 2027, 12:09 pm IST.

The second account registered, signed in, and saw “Set up your business
profile” with none of the owner’s note. Opening the owner’s report URL
returned HTTP 404, and the page showed “could not be loaded” without the
note or the INR 85000 total.

## Known limitations

Preparation does not upload or verify bidder documents. Self-checked
availability is the bidder's declaration. Readiness does not guarantee
eligibility or acceptance of a bid. External alerts are deferred to Phase 11.
Live GeM ingestion and real-tender accuracy checks remain out of scope. The
45 scenarios and the integration fixture are synthetic.
