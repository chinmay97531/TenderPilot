# Tender source access and provenance

The key `(source_key, external_id)` identifies a tender independently of its
URL. A changed notice records a fingerprint revision. Published corrigenda
have their own records and links. A tender missing from a later snapshot stays
discoverable.

| Source | Verified public material | Phase 1 decision |
| --- | --- | --- |
| GeM | The official All Bids page is linked from the government's procurement FAQ. NICSI publishes its own GeM notices with dates, bid references, GeM links, and PDFs. | Import visible rows from saved NICSI pages. Direct GeM automation and national coverage remain pending. |
| CPPP | Public ePublishing lists active notices, deadlines, and corrigenda. The published bulk XML workflow uploads metadata to CPPP. | Confirm a permitted, stable export or documented read interface before enabling synchronization. |
| IREPS | The official portal offers Search E-Tenders and publishes some notices and updates. | Confirm a permitted automated retrieval method independently. |
| AAI | AAI publishes guidance for searching its notices. | Verify an automated method and distinguish AAI-issued records from their copies on central portals. |

Official references include the [DPIIT procurement FAQ](https://apps.dpiit.gov.in/b-ready/assets/FAQ-MarketCompetition-Procurement.pdf),
[NICSI GeM bids](https://nicsi.nic.in/nicsi/nicsi-gem-bids/),
[CPPP ePublishing](https://eprocure.gov.in/epublish/app),
[CPPP bulk XML instructions](https://eprocure.gov.in/cppp/sites/default/files/eproc/XMLStepbyStepDocument.pdf),
[IREPS](https://www.ireps.gov.in/), and [AAI's tender search FAQ](https://www.aai.aero/en/content/how-search-aai-tender-aai-website).

## NICSI import

NICSI permits non-commercial informational reuse with attribution, subject to
its policies. The public page returned a visible tender table. Its
`robots.txt` response was an HTML landing redirect, so the adapter accepts
operator-supplied captures. Each rendered page can be saved and imported
independently. Automated pagination and archive crawling remain pending.
[NICSI terms](https://nicsi.nic.in/nicsi/terms-and-conditions/)
[NICSI copyright policy](https://nicsi.nic.in/nicsi/copyright-policy/)

The adapter accepts bounded UTF-8 HTML. It checks the table layout, references,
dates, and link origins and reads visible cells without executing scripts or
fetching linked files. It uses the file modification time as the observation
time and records the import time separately. Preserve the modification time
when moving snapshots. Older captures cannot overwrite newer observations.

The published start date supplies the publication date. Closing timestamps
use Asia/Kolkata and are stored in UTC. The listing does not establish financial
amounts, locations, MSME exemptions, or formal corrigenda for the imported
records. Those fields stay unknown until sourced. Update the file atomically
before scheduled imports. Celery Beat schedules local imports.
