# Frontend and backend integration

This document records the initial public integration. See the
[full audit](full-integration-audit.md) for the current API and local preview.

## API inventory and route mapping

The contract comes from FastAPI's generated OpenAPI schema. The default
prefix is `/api/v1`. The router defines four GET operations and no
authenticated endpoints.

| Frontend surface | Operation | Contract and visibility |
| --- | --- | --- |
| Landing and recently published notices | `GET /api/v1/tenders?sort=recent&page_size=3` | Public rows with publication dates where available. |
| Catalog list and cards | `GET /api/v1/tenders` | `TenderPage` returns the result page and exact filtered total. Keyword, reference, department, category, source, location, status, amount, MSME and date filters are available. Sorting and pagination are server-side. |
| Tender detail | `GET /api/v1/tenders/{tender_id}` | The path parameter is the internal UUID. Details include the published description, source links, linked documents and corrigenda. Private or missing UUIDs return 404. |
| Landing connectivity indicator | `GET /api/v1/ready` | Reports PostgreSQL and Valkey connectivity. HTTP 503 indicates degraded readiness. |
| Process monitoring | `GET /api/v1/health` | Liveness, separate from readiness. |
| Opt-in prototype overview and explore | `GET /api/v1/tenders?sort=recent&page_size=3` | The unfiltered `total` is the full public catalog count. The returned items can be used for recently published notices. |
| Account and other prototype screens | None | Login, registration, onboarding, profile, settings, recommendations, saved tenders, bid workspace, vault, eligibility, risk audit, assistant, and notifications lack supported product endpoints. |

The catalog query requires `catalog_visible`. Document detail includes
only links already marked `linked`. The public response omits private
GeM metadata, internal ingestion records, ministry, quantity, start time,
and parent bid relationships. The existing display contract offers a
published date and a closing timestamp. Ministry and tender type are
unavailable as server-side filters. A GeM reference can identify a bid
or reverse auction using the same reference convention as the backend
normalizer.

The reviewed collection has no aggregate endpoint for distribution,
account metrics, or upcoming-deadline analytics. It also has no
authorized route to browse the 100 private GeM records. Those records
cannot be used for a public frontend demonstration. Synthetic public
and private fixtures in a separate PostgreSQL database are appropriate
for integration checks.


## Request flow and states

Next.js server components read the public catalog through the centralized
client and validate responses against the TypeScript schemas. It deduplicates
identical reads in the same render and uses uncached HTTP responses. The
landing preview and latest notices share the same request. The browser
readiness indicator uses the existing React Query provider and passes its
abort signal to the API client. Browser credentials are omitted for these
anonymous reads.

Keyword search submits through the URL after a short debounce. Successive
edits replace the queued search. Changing the filters or layout unmounts the
old search scope and clears its queued work. Search and filter submissions
clear the page number. The browser uses the current App Router navigation
result. API requests have a five-second timeout. Detail lookup resolves
before its content is streamed so a missing or private tender returns a real
404. A pending link indicator covers detail navigation.

The overview uses the unfiltered server total and labels unavailable
breakdowns explicitly. The remaining prototype routes stay opt-in and
illustrative. No backend routes, publication flags, or database models
changed.

## Local verification

A read-only query confirmed 100 existing GeM tenders and zero published GeM
tenders. The integration run used a separate PostgreSQL database containing
25 publicly visible synthetic notices and one private synthetic notice. The
fixtures included linked and unverified document links. No existing records
or Docker volumes were deleted.

The browser run exercised the production frontend against FastAPI with real
PostgreSQL queries. It verified readiness, counts, keyword and reference
search, page transitions, the card view, linked documents, and the live
overview count. The private fixture returned HTTP 404 through FastAPI and
Next.js. A linked document was visible and its unverified counterpart was
absent. Invalid ranges, an empty search, an unavailable backend, and the
disabled preview were checked over HTTP. A delayed local API response
confirmed streamed catalog and dashboard loading states.

Ruff, backend mypy, all 82 backend tests, frontend ESLint and Prettier,
TypeScript, and all 26 frontend tests passed. Production builds passed
using Webpack on the host and default Turbopack in Docker. The host
Turbopack process could not bind a temporary compiler port. The browser
run used the host production build. No page errors or console errors
were observed during the verified interaction sequence.

Screenshots use synthetic data.

- [Desktop catalog](../evidence/frontend-integration/catalog-desktop.png)
- [Mobile tender detail](../evidence/frontend-integration/tender-mobile.png)
- [Tablet overview](../evidence/frontend-integration/overview-tablet.png)
