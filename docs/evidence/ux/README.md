# Public site and workspace

Codex audit · 14 December 2026 · base revision `4645ecf`

| Route | Existing behavior and boundaries |
| --- | --- |
| / | Redirects guests to sign-in, cookie holders to session continuation and demo visitors to the development catalog. |
| /about, /preview | Product guide and separate design preview. Preview content is isolated from the live catalog. |
| /tenders | Server-rendered search, list/cards, URL filters, sorting, pagination and account save actions. |
| /tenders/[id] | Public notice, source, documents, related bids, eligibility and analysis entry points. |
| /tenders/[id]/documents/[document]/[version], /eligibility and /preparation under a tender | Protected evidence, assessments and bid checklists. |
| /assistant | Signed-in conversation history, scope selection, Markdown answers, citations and retries. A floating assistant is also available. |
| /account and /account/dashboard | Profile, recommendations, saved and viewed notices, deadlines, assessments, preparation and alerts. |
| /account/{settings,onboarding,notifications,searches} | Account, avatar, business profile, alert management and saved searches. |
| /sign-in, /sign-up, /forgot-password, /reset-password, /verify-email | Email flows with conditional Google sign-in, legacy account redirects and /account/continue. |
| /admin/ingestion, /development and descendants | Operator controls and isolated local or demo workflows, including document analysis and retrieval. |

The App Router proxy checks protected destinations. The workspace gateway handles session cookies. The server catalog client validates public responses with Zod and keeps development credentials separate. Dashboard data comes from the authenticated workspace endpoint. The catalog overview counts all future deadlines, so a seven-day count requires the public list filters.

## Before and after

The baseline used Next.js development mode, which can show the development indicator. Updated captures use the local production build. The public home previously redirected to sign-in. Screens show a local verification account and public catalog responses. Availability and deadlines reflect the connected API at capture time.

| Screen | Before desktop | After desktop | Before mobile | After mobile |
| --- | --- | --- | --- | --- |
| Home | [1440px](before-home-1440.png) | [1440px](after-home-1440.png) | [390px](before-home-390.png) | [390px](after-home-390.png) |
| Dashboard | [1440px](before-dashboard-1440.png) | [1440px](after-dashboard-1440.png) | [390px](before-dashboard-390.png) | [390px](after-dashboard-390.png) |
| Discovery | [1440px](before-catalog-1440.png) | [1440px](after-catalog-1440.png) | [390px](before-catalog-390.png) | [390px](after-catalog-390.png) |
| Tender details | [1440px](before-detail-1440.png) | [1440px](after-detail-1440.png) | [390px](before-detail-390.png) | [390px](after-detail-390.png) |
| Assistant | [1440px](before-assistant-1440.png) | [1440px](after-assistant-1440.png) | [390px](before-assistant-390.png) | [390px](after-assistant-390.png) |
| Sign-in | [1440px](before-login-1440.png) | [1440px](after-login-1440.png) | [390px](before-login-390.png) | [390px](after-login-390.png) |
| Registration | [1440px](before-register-1440.png) | [1440px](after-register-1440.png) | [390px](before-register-390.png) | [390px](after-register-390.png) |

Light mode captures cover [home](after-light-home-1440.png), [cards](after-light-1440.png), [mobile home](after-light-home-390.png) and [mobile cards](after-light-390.png).

## Implementation

- The public preview and authenticated workspace share `MarketPanel` and linked `StatCard` components. Category bars show counts relative to the largest category and fall back to departments if categories are absent.
- The overview uses the existing public overview and four filtered list reads in parallel. Individual failures leave unavailable values. The dashboard streams these reads independently of private account data. Public catalog requests allow 15 seconds after local reads exceeded five seconds. No cache or session policies changed.
- New notices use publication dates. Closing soon uses active deadlines. Both windows include today in India. Recent results use the catalog’s publication sort. The workspace returns at most 20 saved tenders, so a full page displays a lower bound.
- Expand a reference for additional notice fields and actions. The detail page separates the timeline from full requirements. AI findings expand separately from citations, missing evidence and conflicts. Submission stays on the official portal.

## Changed files

- `README.md`
- `docs/evidence/build-with-codex.md`
- `frontend/src/app/(public)/account/[[...screen]]/page.tsx`
- `frontend/src/app/(public)/page.tsx`
- `frontend/src/app/globals.css`
- `frontend/src/components/layout/site-header.tsx`
- `frontend/src/components/layout/theme-toggle.tsx`
- `frontend/src/components/layout/workspace-chrome.tsx`
- `frontend/src/components/ui/button.tsx`
- `frontend/src/features/account/account-pages.tsx`
- `frontend/src/features/account/auth-shell.tsx`
- `frontend/src/features/account/workspace-home.tsx`
- `frontend/src/features/assistant/chat.tsx`
- `frontend/src/features/assistant/floating.tsx`
- `frontend/src/features/tenders/catalog-api.ts`
- `frontend/src/features/tenders/catalog-search.tsx`
- `frontend/src/features/tenders/market-panel.tsx`
- `frontend/src/features/tenders/pulse.test.ts`
- `frontend/src/features/tenders/pulse.ts`
- `frontend/src/features/tenders/tender-catalog.tsx`
- `frontend/src/features/tenders/tender-details.tsx`
- `frontend/src/features/tenders/tender-entry.tsx`
- `frontend/src/providers/app-providers.tsx`
- `docs/evidence/ux/` contains this report and the 32 PNG captures linked above.

## Verification

Codex · 14 December 2026 · working tree based on `4645ecf`

- Started existing dependencies with `make infra-up`, ran `make migrate`, then used `make backend` and `make frontend`. Used the existing project installations. Verification-only Playwright, axe and Lighthouse dependencies stayed in the ignored verification folder.
- Frontend `npm run lint`, `npm run typecheck`, `npm run build`, changed-file Prettier and `git diff --check` passed. `npm test -- --maxWorkers=2` passed all 85 tests in 27 files. The first parallel run had timing failures and caught the search button label, which was corrected.
- Full `npm run format:check` reported six unchanged files under ingestion and catalog pagination. No unrelated formatting was applied.
- `make test-integration` could not allocate a Docker network. Repeated the repository script with a temporary Compose subnet override. Disposable services were removed by the script. Backend results were 230 passed, 3 skipped, 3 failed and 1 setup error. The failures involve a missing GeM document lock attribute, Gemini rate-limit retry behavior and quota headers. The serverless lease test lacks the isolated_settings fixture. Backend files were unchanged.
- Checked Chrome at 360, 390, 768, 1024, 1440 and 1920 pixels. No page-level horizontal overflow was detected in the captured routes. Checked the search shortcut, navigation drawer, desktop collapse, mobile filters, notice disclosures, and assistant suggestion selection. Registration and sign-in used the local workspace gateway. External Google sign-in and a live generated AI answer were outside these browser checks.

- Desktop axe checks used WCAG A/AA tags on the captured states. The detail scan found invalid description-list nesting. Separate lists for dates and financial values fixed both reported rules. The repeat scan found no violations. Automated scans do not establish full WCAG conformance.
- A save attempt on the alternate production preview port did not complete. On the configured local origin, save and remove both returned HTTP 200. Empty results, settings, and the signed-out dashboard redirect to sign-in also passed. Keep write origins restricted to approved frontend hosts.

### Local performance

Lighthouse 13.8.0 ran on the signed-out home page against a local Next.js production build in headless Chrome using its default mobile profile. Next.js warned that the standalone output should use the standalone server for deployment. This was a local preview using `npm run start`.

| Run | Performance | Accessibility | Best practices | SEO | LCP | CLS | Total blocking time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Before deferring chat | 83 | 100 | 96 | 100 | 0.8 s | 0 | 650 ms |
| After deferring chat | 93 | 100 | 96 | 100 | 0.8 s | 0 | 260 ms |

Each row is a single lab run. Device load and server timing can affect the scores. The floating panel now loads the chat module on first open. Chrome verified that it loaded and Escape returned focus to the launcher. The dedicated assistant route still renders the full workspace directly.
