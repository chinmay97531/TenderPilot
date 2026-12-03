# Glassmorphism redesign evidence

The public screenshots use fictional catalog records from the local HTTP
fixture in this directory. Prototype screens use their own illustrative
examples. The captured browser session contains no private account data.

| Scene | Desktop | Mobile |
| --- | --- | --- |
| Catalog before | [1440 × 900](before-catalog-1440x900.png) | [390 × 844](before-catalog-390x844.png) |
| Catalog after | [Light](after-catalog-light-1440x900.png) · [Dark](after-catalog-dark-1440x900.png) | [Light](after-catalog-light-390x844.png) · [Dark](after-catalog-dark-390x844.png) |
| Landing after | [Light](after-home-light-1440x900.png) · [Dark](after-home-dark-1440x900.png) | [Light](after-home-light-390x844.png) · [Dark](after-home-dark-390x844.png) |
| Tender details after | [Light](after-detail-light-1440x900.png) · [Dark](after-detail-dark-1440x900.png) | [Light](after-detail-light-390x844.png) · [Dark](after-detail-dark-390x844.png) |
| Workspace prototype | [Light](after-workspace-light-1440x900.png) · [Dark](after-workspace-dark-1440x900.png) | [Light](after-workspace-light-390x844.png) · [Dark](after-workspace-dark-390x844.png) |

The catalog set also contains the 1280 × 800 and 768 × 1024 captures.

The isolated catalog fixture listens on loopback port 18312. Its records
carry a QA reference and deliberately distant dates so they continue to render
as open during visual checks. To reproduce the environment, start the fixture
from the repository root, then start the frontend from `frontend/` in a
separate process.

```sh
node docs/evidence/redesign/catalog-fixture.mjs
```

```sh
API_INTERNAL_BASE_URL=http://127.0.0.1:18312/api/v1 \
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:18312/api/v1 \
ENABLE_UI_PREVIEWS=1 npm run dev -- --webpack --port 13311
```

## Verification results

- `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test`
  and `npm run build -- --webpack` passed. Vitest reported 21 passing tests.
- The production frontend served the landing, filtered catalog, empty results,
  tender detail, and all 15 prototype screens against the fixture. Invalid
  filters and an unavailable catalog rendered their error states. Disabled
  and unknown prototype routes returned HTTP 404.
- The browser verified that landing, catalog, detail, and overview pages fit
  all four requested viewports in both themes. At 360px, keyboard focus
  remained inside the open drawer, Escape returned focus to the trigger,
  applied filters preserved the card view, and the selected theme survived
  a reload. The command palette opened by keyboard and navigated to the
  example bid audit.
- Representative solid text and primary-button token pairs met a 4.5:1
  contrast threshold. Full accessibility conformance remains unverified.
