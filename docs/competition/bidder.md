# Can I bid? · Codex · 15 December 2026 IST · 744f9e8 + working tree

## Walkthrough

1. In account onboarding, expand **New to bidding?** and choose any of eight situations. Jump to the relevant profile step. Advice disappears on unmount. Only explicit profile edits are saved. Open **Tender terms explained** on a notice to check abbreviations.
2. On the dashboard, filter the displayed recommendations. A current, published rule can supply an exemption label. Open the assessment for actual applicability and the issuer’s clause. Review unknowns before treating any match as promising.
3. On a notice, select **Check personal eligibility**. The reviewed release, profile version, comparison, supporting clause and action explain the guidance. Use Gaps to update the profile. Only reviewed rules can drive an assessment. The issuer has final authority.
4. Open **Bid preparation** for a published preparation review. After an amendment, run the current reviewed assessment, reconcile, then open **What changed?** and select a saved workspace version. Compare both source pages, revised checklist obligations and the eligibility outcomes. Check the official notice before removing a task.

## Decision boundaries

- [One engine](../../backend/app/eligibility/engine.py) evaluates both workflows. The public assessment treats a budget-only EMD rule as preparation guidance. The preparation assessment also checks readiness. An otherwise positive result remains conditional on verification. A stale or incomplete review cannot establish readiness.
- A [public release](../../backend/app/eligibility/repository.py) binds quotes to linked evidence. The separate [preparation review](../../backend/app/eligibility/private_review.py) requires explicitly verified requirements and page references. A published catalog entry alone cannot enable these workflows. Access still requires owner authentication and publication checks.
- [Recommendations](../../backend/app/eligibility/recommendations.py) add optional review revision, signals and up to eight document names. Exemption filters require a confirmed, directly mapped rule with separate evidence. A zero-year label requires an explicit zero floor and complete review. No inference from omitted clauses or composite rules. Dashboard filtering applies to the displayed shortlist only. Current assessment reasons list at most three examples per status. Pages with reviewed signals recheck source fingerprints in a batch before reuse. Newly available labels can wait for cache expiry on a previously unreviewed page.
- [Revision comparison](../../frontend/src/features/preparation/revision-comparison.tsx) uses stable task IDs and the existing material digest. It covers revised amounts, thresholds, certificates, eligibility terms, documents, quantities and specifications **when represented in reviewed rules, task terms or cited evidence**. It cannot infer semantic changes in unreviewed files. Changed profile outcomes and deadlines can also trigger rechecks. Submission time comes from notice metadata and may have no page reference. Historical snapshots retain notes. Use the [alert scanner](../../backend/app/alerts/service.py) for deduplicated in-app change alerts. Scheduling this scanner remains a deployment responsibility.

## Verification

- The targeted local run passed 12 tests across four frontend suites. Run from frontend with `npm test -- src/features/account/bidder-guide.test.tsx src/features/account/workspace-home.test.tsx src/features/preparation/workspace.test.tsx src/features/tenders/local-eligibility.test.tsx`.
- From the repository root run `sh scripts/test-integration.sh -q tests/test_phase8_accounts.py tests/test_private_eligibility.py tests/test_preparation.py tests/test_phase11_alerts.py` for disposable owner, evidence, eligibility, reconciliation and notification checks.
- [Browser contract](../../frontend/scripts/bidder.mjs) uses mocked synthetic responses for four assessment outcomes at 360px. Run `npm run build` then `npm run test:e2e` from frontend with the matching Playwright Chromium installed. See the final verification record for the latest executed checks.
