# Coding-agent attribution

Codex is the sole AI coding agent for current and future TenderPilot development.
This policy governs new work. The existing repository history and published
verification records retain their original attribution.

## Phase 10 attribution

The [original report at 2381804](https://github.com/chinmay97531/TenderPilot/blob/2381804e9f8f6d29619d5a07e89aaa11aeb26c09/docs/architecture/bid-preparation.md)
credits Codex with implementing the bid preparation workspace. It attributes
the initial regression checks, two-account Chromium walkthrough and citation
link’s accessible-name fix separately. The Codex evidence covers implementation
and the later verification. The [verification results](../architecture/bid-preparation.md#verification)
and [browser results](../architecture/bid-preparation.md#browser-result)
describe the synthetic fixtures.

## Independent Codex verification

On December 5, 2026, Codex reviewed the existing citation markup and ran
`sh scripts/test-integration.sh` and `npm test -- --maxWorkers=2` on the
worktree based on `1fcd2c1`. The preparation tests passed, including the
assertion that the citation link's accessible name contains the document
title and page. Codex also checked the accessible name in Chromium's
accessibility tree and followed the link to page 1 of the synthetic notice.
The two-account browser rehearsal verified report export, corrigendum
reconciliation and rejection of cross-account report access.
[Audit results](../architecture/final-repository-audit.md)

## Competition remediation plan

1. Confirm Phase 10 disclosure and eligibility requirements with the organizer.
   Record the answer alongside the contest brief.
2. Keep the original verification and citation-link fix separate from the
   documented Codex implementation and subsequent checks.
3. If the organizer requests a fresh run, repeat the preparation tests and
   two-account workflow on disposable infrastructure with the offline provider.
   Record the date, revision, commands, outcomes and redacted artifacts.
   A new run establishes verification on that revision only.
