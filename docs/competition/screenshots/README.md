# Competition screenshots

## Production captures (live Vercel)

| File | Subject | Capture date | Notes |
| --- | --- | --- | --- |
| [20-production-explore-tenders.png](20-production-explore-tenders.png) | Live Explore tenders | 8 Dec 2026 | Public catalog on https://tenderpilot-india.vercel.app/tenders showing GeM notices |

## Local / synthetic workspace captures

These were captured against local production builds with **synthetic** account, tender, and assistant fixtures unless noted. Do not treat them as live production accuracy metrics.

| File | Subject | Source |
| --- | --- | --- |
| 01–03 | Sign-in desktop/mobile | workspace-redesign / brand-avatar |
| 04–06 | Dashboard light/dark/mobile | workspace-redesign |
| 07–08 | Explore tenders | workspace-redesign |
| 09–10 | Tender detail | workspace-redesign |
| 11–15 | Assistant, citations, multi-document | workspace-redesign / phase15 |
| 16–17 | Profile avatar editor | brand-avatar |
| 18 | Assistant evidence panel | auth-assistant |

## Still needed from owner

- Live Google OAuth button and consent screen (requires configured client and interactive login).
- Authenticated dashboard, eligibility, bid preparation, notifications, and admin ingestion on production.
- Mobile capture of the live Explore page.

## Local terminal

22 December 2026 · Codex · `9494fd0` before and clean judge archive after. Chromium, dark theme, local production builds, backend intentionally offline. Dashes show unavailable source statistics. The two new routes had no baseline.

|Width|Before|After|Judge|Engineering|
|---|---|---|---|---|
|1440|[Home](terminal/before-home-1440.png)|[Home](terminal/after-home-1440.png)|[Tour](terminal/after-judge-1440.png)|[Ledger](terminal/after-engineering-1440.png)|
|768|[Home](terminal/before-home-768.png)|[Home](terminal/after-home-768.png)|[Tour](terminal/after-judge-768.png)|[Ledger](terminal/after-engineering-768.png)|
|390|[Home](terminal/before-home-390.png)|[Home](terminal/after-home-390.png)|[Tour](terminal/after-judge-390.png)|[Ledger](terminal/after-engineering-390.png)|

The landing illustration is schematic. Its dots have no statistical meaning. Sector photographs are stored as local WebP assets under the [Unsplash license](https://unsplash.com/license). Original IDs are the filenames in [sectors](../../../frontend/public/sectors/). Their source URL is `https://images.unsplash.com/photo-` followed by the ID without its extension. Imagery illustrates categories and does not depict the linked contracts.
