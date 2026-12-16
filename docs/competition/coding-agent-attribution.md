# Coding-agent attribution

Codex is the sole AI coding agent for current and future TenderPilot development.
This policy governs new work. The existing repository history and published
verification records retain their original attribution.

## Phase 10 attribution

The [Phase 10 engineering report](../architecture/bid-preparation.md) records
that Codex implemented the bid preparation workspace and a separate AI assistant
verified it and fixed an accessible-name defect in a citation link. That assistant
also ran the Phase 10 regression checks and the two-account Chromium
walkthrough using synthetic data. The Phase 10 change set is recorded in
`2381804`. Git alone does not identify which agent produced an individual
edit. [Verification record](../architecture/bid-preparation.md#verification)
· [Browser result](../architecture/bid-preparation.md#browser-result)

The [original record at 1d57119](https://github.com/chinmay97531/TenderPilot/blob/1d5711972ff956d0fb62d2b6ea2fc86fc7b363dd/docs/competition/coding-agent-attribution.md) identifies the assistant. The [evaluation summary](evaluation.md) and [evidence pack](evidence-pack.md) separate these contributions. Tool provenance for earlier work without a
supporting record remains unconfirmed.

## Independent Codex verification

On December 5, 2026, Codex reviewed the existing citation markup and ran
`sh scripts/test-integration.sh` and `npm test -- --maxWorkers=2` on the
worktree based on `1fcd2c1`. The preparation tests passed, including the
assertion that the citation link's accessible name contains the document
title and page. Codex also checked the accessible name in Chromium's
accessibility tree and followed the link to page 1 of the synthetic notice.
The two-account browser rehearsal verified report export, corrigendum
reconciliation and rejection of cross-account report access.
The original credit above applies to the fix.
[Audit results](../architecture/final-repository-audit.md)

## Competition remediation plan

1. Confirm with the organizer whether historical assisted edits and
   verification are allowed, and whether disclosure affects eligibility.
   Record the answer with the official contest brief. The current policy
   for new development does not establish eligibility for past work.
2. Disclose the Phase 10 verification and citation-link fix separately from
   the Codex implementation. Keep the historical report and Git history
   intact. Include only genuinely attributable Codex sessions and artifacts
   in any Codex-only section of the submission.
3. If fresh Codex-run evidence is required, rerun the Phase 10 preparation
   tests and two-account workflow on disposable local infrastructure with
   the offline provider. Record the date, Git revision, commands, outcomes,
   and redacted artifacts as a new verification entry. Keep credit for the
   earlier fix and verification.
4. If the contest excludes previously assisted edits, request the
   organizer’s accepted scope or remediation path before submitting.
   A new verification run alone does not change the origin of an edit.
