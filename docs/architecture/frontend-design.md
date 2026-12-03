# TenderPilot frontend design

## Surfaces and typography

The public and prototype interfaces use the existing Next.js App Router.
The CSS theme owns the navy and blue palette, semantic status colors,
spacing at page boundaries, control and panel radii, glass opacities,
blur, shadows, and transition durations. Geist Sans is the body font.
Geist Mono is for tender references and compact identifiers. The vendored
Geist 1.4.2 font files include their SIL Open Font License.

| Surface | Usage |
| --- | --- |
| `surface` | Solid backgrounds for results, documents, forms, and structured information |
| `glass` | Standard translucent panels at key visual boundaries |
| `glass-elevated` | Mobile drawers, sticky navigation, and the deadline panel |
| `interactive` | Hover border and elevation on pointer devices |

Glass falls back to an opaque surface when backdrop filters are unavailable.
Mobile uses smaller blur values. Reduced-motion preferences remove transitions.
The theme selector offers Light, Dark, and System using the existing persisted
theme preference and pre-hydration script. New sessions default to Light.
Status labels accompany their icons and colors.

## Public catalog

The landing search, catalog, and details use the existing FastAPI contract.
The landing requests the three most recent notices server-side. Detail pages
link to the original tender, issuer, documents, and amendments. Unknown data
stays undisclosed. Public eligibility guidance links to the official material.
The AI summary panel reports when analysis is unavailable.

Explore offers a compact list and a card view. The browser URL preserves
search, filters, page, and card preference. The presentation-only `view`
parameter stays out of API requests. Form submissions start at page one.
Pagination and view toggles retain current filters. A single panel design
appears as a collapsible sidebar on desktop and a modal drawer on mobile.

## Prototype gallery

Set `ENABLE_UI_PREVIEWS=1` in the frontend process environment to open
`/preview` during local review or on a dedicated demo deployment. The flag
is evaluated on the server for each request. The routes return 404 by default
and carry a no-index directive when enabled. Keep the flag disabled on the
public service. The flag controls demo visibility and does not protect
private data.

The gallery includes the workspace overview, opportunities, saved tenders,
eligibility, bid workspace and audit, document vault, assistant, notifications,
business profile, settings, authentication forms, and onboarding. The gallery
displays a prototype banner. Its examples remain isolated from public data.
Checklist, document filtering, sidebar, and onboarding interactions stay in
local component state. Submission, account, file, and assistant actions are
disabled.

## Verification

Run `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test`,
and `npm run build` in `frontend/`. The documented webpack build option
works in environments that block the default build's subprocess networking.

For visual comparisons, exercise the public pages with the same isolated
catalog fixture before and after the changes. Set the preview flag separately
to exercise the example workspace. The [redesign evidence](../evidence/redesign/)
contains selected screenshots. The fixture and the previews contain no private
account information.
