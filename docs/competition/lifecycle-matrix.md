# Lifecycle trace

See [official scope](final-scorecard.md#judging-map). Human column describes requirements and operational boundaries supplied by the owner. Codex column combines this run and historically attributed implementation. Trade-offs are retrospective where no contemporary rationale exists.

|Stage|Problem and requirement|Human input|Codex contribution and decision|Limit → correction|Verification and artifact|
|---|---|---|---|---|---|
|Understand|Unclear notice freshness|Provided counts|Trace filters to dates|Missing publication date → count imports separately|[Public replay](freshness.md)|
|Scope|Demonstrate without credentials|No production writes|Keep samples local|No live AI authority → label simulation|[Walkthrough](demo/judge-walkthrough.md)|
|Design|Preserve bid history|Require reviewed rules|Version releases and assessments|Amendments invalidate prior proof → reevaluate|[Fingerprint contract](../architecture/eligibility-engine.md)|
|Implement|Answer from clauses|Require page evidence|Scope hybrid retrieval to documents|Unsupported answers → abstain|[Corpus](../architecture/phase-15-verification.md)|
|Verify|Distinguish synthetic and live|No paid calls|Run disposable evaluation|Small corpus → explicit ground truth workflow|[Report](evaluation/report.md)|
|Debug|Missed support|Require reliable citations|Investigate retrieval misses|Clause matching fixes → replay unchanged set|[Cases](debugging-case-studies.md)|
|Release|Reduce setup|No deployment authorization|Prepare local production build|Cloud config unverified → retain runbook|[Release](release-verification.md)|
|Automate|Repeat checks and imports|Source authorization required|Separate CI fixtures and bounded scheduler|Daily cadence → inspect history|[Automation](automation.md)|

## Capability fit

|Capability|Why it helped|Observable output and limit|
|---|---|---|
|Workspace and Git inspection|Reuse previous engineering|[Audit](final-review.md#baseline-audit), Git cannot identify model|
|Web and read-only HTTP|Check rubric and count semantics|[Judging](final-scorecard.md#judging-map), [filters](freshness.md), no access to cron logs|
|Scoped metadata query|Avoid exposing prompts|[Ledger](codex-sessions.md), current threads only|
|Parallel Codex tasks|Separate demo, account and evaluation ownership|[Task records](model-selection.md#task-records), shared-tree regression still needed|
|Docker and command execution|Rehearse migrations and measure actual queries|[Performance](performance.md), synthetic scale|
|Browser automation|Exercise the judge path|[Assets](demo/assets/), no evidence of human usability|

## Human decisions

The owner's brief sets the Indian first-bidder focus, rubric, existing brand, opt-in data access, no billable AI, repository boundary and advisory eligibility. The four dashboard observations came from the owner. The implementation choices in [ADR 006](../decisions/006-bidder-workflow.md) are a retrospective engineering interpretation. Owner decisions still required include source permissions, ground truth adjudication, publication, recording approval, workshop deadline and submission. No independent participant outcome has been supplied.
