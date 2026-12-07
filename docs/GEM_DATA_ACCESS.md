# GeM data access investigation

**4 December 2026 IST**

TenderPilot should keep direct automated GeM ingestion disabled. This review
found official public bid and document pages, an institutional integration
toolkit, and aggregate reports. It did not identify a publicly documented
GeM tender read API, an official bid-level bulk export open to TenderPilot,
or a self-service route that grants either access or redistribution rights.
GeM or NIC may offer a restricted interface through an approval process.
[GeM Integration Toolkit request form](https://gem.gov.in/home/dwn/user_info/ifms) ·
[GeM–CPPP overview](https://eprocure.gov.in/cppp/sites/default/files/eproc/GemCPPP.pdf)

## Acquisition methods and coverage

| Official route | Data and freshness | Access and automation |
| --- | --- | --- |
| [GeM BidPlus All Bids](https://bidplus.gem.gov.in/all-bids) and [Global Tender Bid Listing](https://bidplus-global.gem.gov.in/) | Public active and newly published notices with bid metadata and published documents. The Global listing also shows corrigenda and evaluation or award filters. That listing says new or modified bids may take up to 15 minutes to appear in search. This is a statement about the Global listing, with no verified national feed freshness commitment. | The [DPIIT procurement FAQ](https://apps.dpiit.gov.in/b-ready/assets/FAQ-MarketCompetition-Procurement.pdf#page=2) confirms that browsing notices and documents requires no registration. The browser-facing listing and PDF routes have no verified external API contract, authentication specification, rate limit, or automation grant. |
| [GeM contract search](https://gem.gov.in/view_contracts) | Historical **contracts**, searchable by contract, bid or reverse auction reference, dates, and buyer attributes. The page limits searches to contracts older than two days. Coverage of closed, cancelled, or unawarded tender notices and archival retention remain unverified. | Public web form with a CAPTCHA. No authorized programmatic query or historical export was identified. |
| [GeM Procurement Data](https://gem.gov.in/cppp-procurement-data), [Department of Commerce Annual Report](https://www.commerce.gov.in/files/2026-04/Annual_0.pdf#page=193), and [Rajya Sabha procurement figures](https://sansad.in/getFile/annex/270/AU3234_hNERyt.pdf?source=pqars) | The GeM page contains CPPP counts and values by financial year, buyer class, and procurement type. It showed FY 2023–24 and 2024–25 and a 28 May 2025 update date. The annual report and parliamentary reply provide dated aggregates. | Public tables and downloadable reports. No bid-level metadata feed, notification stream, PDFs, or corrigendum records were identified in these reports. |
| [GeM Availability Report and Past Transaction Summary](https://www.mahaurja.maharashtra.gov.in/Site/Upload/pdf/GeMUsermanual.pdf#page=11) | Downloadable availability and past transaction summaries generated from a buyer's search or specifications. Useful for procurement decisions. | Buyer workflow. It does not establish a public tender export or authorize access through buyer credentials for TenderPilot. |
| [GeM Integration Toolkit](https://gem.gov.in/home/dwn/user_info/ifms) and [GeM–CPPP integrations](https://eprocure.gov.in/cppp/sites/default/files/eproc/GemCPPP.pdf) | The toolkit is an IFMS-related route. GeM–CPPP documents APIs for pre- and post-tender integration. PIB also documents GeM integrations with nodal ministry databases. No public read schema, grant process for live GeM bids, coverage, or update guarantees were identified. | The toolkit offers registered users an SSO route and asks unregistered users for organization and contact details. That form alone does not grant data access. No public tender-feed pricing, agreement, credentials, or eligibility schedule was found. [PIB on GeM integrations](https://www.pib.gov.in/PressReleasePage.aspx?PRID=1895969&lang=2&reg=48) |
| [Central Public Procurement Portal ePublishing](https://eprocure.gov.in/epublish/app) | Active notices, corrigenda, archives, and awards. Some records have GeM bid references. NIC says GeM bids are displayed through GeM–CPPP. Exact coverage, synchronization lag, document availability, and archive retention for the GeM records remain unverified. | Public browsing. The published XML workflow is for publishers submitting metadata. No third-party CPPP read endpoint or bulk terms were verified. NIC is the strongest alternative operator to ask for an approved export. [NIC CPPP newsletter](https://gepnic.gov.in/admin/WriteReadData/File/1772779745.pdf#page=1) · [CPPP XML publishing instructions](https://eprocure.gov.in/cppp/sites/default/files/eproc/XMLStepbyStepDocument.pdf) |
| [API Setu directory](https://directory.apisetu.gov.in/) | No matching public GeM tender read API found in the material reviewed. Private or approval-only interfaces may exist. | The general process requires organizational registration, an approved use case, and provider-approved subscription before credentials and documentation are issued. Quotas, credentials, and any costs for a GeM offering would need to be confirmed. [API Setu access SOP](https://apisetu.gov.in/sop) · [API usage limits](https://docs.apisetu.gov.in/document-central/terms-of-use/API%20Usage%20Limits.html) |
| [Open Government Data Platform India](https://data.gov.in/catalogs) | DPIIT points to OGD India for machine-readable procurement open data. No dated, bid-level GeM resource with verified nationwide scope, documents, and update cadence was identified. OGD also hosts separate procurement datasets such as Assam's. | Use an individual resource's documented API or download only after checking provider, coverage, freshness, key requirements, and its licence. OGD supports requests for API access. [OGD help](https://data.gov.in/help) · [DPIIT procurement FAQ](https://apps.dpiit.gov.in/b-ready/assets/FAQ-MarketCompetition-Procurement.pdf#page=4) |

There is no verified external GeM endpoint to list for active bids, incremental
publication or changes, bid metadata, PDFs, corrigendum records, or historical
tenders. The standalone script's `/all-bids-data`, `/showbidDocument/{id}` (bids),
`/showradocumentPdf/{id}` (reverse auctions), and
`/public-bid-other-details/{id}` are browser routes used by its mocked contract.
The last route is modeled as flags for corrigendum and representation. It
does not establish access to amendment text, files or revision history.

## Automation, redistribution, and restrictions

- **Robots.** A direct check of domestic BidPlus returned HTTP 200 and
  `text/plain`. Its wildcard rules list `/resources/` and three bank-guarantee
  service paths as disallowed. The file does not list the public bid routes
  or specify a crawl delay. The robots standard treats its rules as crawler
  guidance and explicitly separates them from authorization. Always verify
  rules for the actual hostname. [BidPlus robots.txt](https://bidplus.gem.gov.in/robots.txt) ·
  [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html)
- **GeM policy.** The public GeM Website Policies page requires prior written
  permission from GeM SPV to reproduce site content, source acknowledgement
  for approved publication, and separate authorization from the owner for
  third-party material. No general grant for bulk collection or redistribution
  was found. The same page's disclaimer limits external links to the home
  page, while the hyperlinking section generally permits direct links and
  asks to be informed. Obtain written clarification for links to individual
  bids and PDFs before shipping them in a public catalog. [GeM Website Policies](https://gem.gov.in/websitePolicies) ·
  [GeM terms index](https://gem.gov.in/terms-of-use)
- **Limits.** No numeric request limit or concurrency allowance was found for
  the BidPlus browser routes. The 15-minute search delay is a freshness
  statement. Ask the operator for quotas, maximum page sizes, polling cadence,
  `Retry-After` guidance, and document limits for the approved interface.
- **Other publishers.** CPPP's eProcurement copyright terms call for permission
  from the relevant organization or department to reproduce material. OGD's
  Government Open Data License–India permits lawful commercial and
  non-commercial reuse of covered material subject to attribution and its
  exclusions. A dataset licence does not automatically cover PDFs reached
  through the dataset, nor does it extend to GeM pages outside that resource.
  [CPPP eProcurement terms](https://www.eprocure.gov.in/eprocure/app?page=Disclaimer&service=page) ·
  [Government Open Data License–India](https://data.gov.in/Godl)

## Recommended integration

1. Request an official read API or scheduled export from GeM. Ask NIC about
   the equivalent GeM–CPPP export and whether approved distribution can be
   arranged through API Setu. Describe TenderPilot's intended use and request
   written confirmation of eligibility, credentials, approval or agreement,
   endpoints, coverage, freshness, quotas, fees if any, and permitted
   retention and redistribution. Specify metadata, individual links,
   downloads, document caching, and derivative summaries separately.
   [GeM support](https://elearning.gem.gov.in/) ·
   [NIC contacts](https://gepnic.gov.in/admin/WriteReadData/File/1772779745.pdf#page=1) ·
   [API Setu](https://apisetu.gov.in/sop)
2. Prefer a scoped official API with stable identifiers and an update cursor.
   An approved periodic CSV, JSON, or OCDS export is also viable. Ask for
   active and historical scope, publication and amendment timestamps,
   cancelled and unawarded records, document identifiers and versioning,
   and a documented way to recover gaps. Use a small authorized sample to
   verify these properties before connecting production ingestion.
3. If no national agreement is available, use official pages for manual
   discovery and maintain the existing NICSI snapshot workflow within its
   non-commercial, informational, and attribution terms. Confirm link and
   document reuse rights before redistribution. For separately licensed
   historical data, the Assam Finance Department OCDS publication is a
   usable example with JSON, Excel, and CSV catalogued. Its registry shows
   a September 2022 snapshot and says the publication is no longer updated.
   It can support import development and historical analysis, with no claim
   of current GeM coverage. [NICSI bids](https://nicsi.nic.in/nicsi/nicsi-gem-bids/) ·
   [NICSI copyright policy](https://nicsi.nic.in/nicsi/copyright-policy/) ·
   [Assam OGD catalog](https://data.gov.in/catalog/assam-public-procurement-data) ·
   [Assam publication metadata](https://data.open-contracting.org/en/publication/131)

## Changes to the standalone probe after authorization

- Keep the probe disabled by default. Replace the fixed browser origin,
  form payloads, and CSRF session logic with the provider's documented URL,
  contract, and authentication. Keep cookie handling only if the approved
  contract expressly uses it. A local flag records operator intent and does
  not confer permission. [Session setup and runner](../backend/scripts/test_gem_connection.py)
- Replace assumed field names, numeric IDs, fixed offsets `0` and `10`, and
  inferred date handling with the provider's documented schema and paging.
  Test publication separately from last modification. Exercise stable tie
  ordering, duplicates across pages, amendment updates, and cancellation.
- Keep bounded timeouts, redacted diagnostics, and stop-on-restriction
  behavior. Apply quotas from the agreement, honor `Retry-After`, and
  refresh credentials only as documented. Preserve origin checks, file-size
  limits and PDF validation for an authorized document path. Apply a separate
  permission check for persistence or redistribution.
- Replace the mock flag-only corrigendum assertion with the actual provider
  response contract. Separate amendment availability from access to the
  amendment record or document. Update the mocks from provider examples
  before doing one small, authorized end-to-end run.
  [Current mocked tests](../backend/tests/test_gem_connection_probe.py)

## Remaining blockers and verification

The outstanding items are a written scope of access, documented interface and
credential model, rate limits, completeness and freshness, archive retention,
and explicit permissions for reuse and deep links. The investigation used
public documentation and bounded policy-page checks. It did not run the
GeM listing probe, submit forms, retrieve tender documents, or download data
exports. An initial header diagnostic printed anonymous session headers.
Subsequent checks emitted page text only, and no session values were reused or
stored in the repository. The production backend was left untouched. All 25
existing probe tests passed again against mocks.
