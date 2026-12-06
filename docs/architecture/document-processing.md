# Tender document processing

`TenderDocument` identifies the logical attachment. `DocumentVersion` holds
the acquisition metadata and persistent processing state. `DocumentPage`
stores page number, original and normalized text, extraction method, warnings
and table rows. A checked-in fixture generator makes safe test PDFs with text,
Unicode glyph mappings, ruled tables, blank pages and scan-like images.

The document worker claims pending versions in PostgreSQL with
`FOR UPDATE SKIP LOCKED`. A claim token and finite lease prevent stale
workers from overwriting current results. Expired claims can be recovered up
to the attempt limit. Transient failures use exponential backoff. One
transaction writes extracted pages and finalizes a version. Retry and
explicit reprocessing operate on the version without modifying its source
file. The existing Celery application exposes an optional Valkey-backed
`tenderpilot.process_document` task. The standalone worker polls the same
durable queue and can continue when Valkey is unavailable.

Extraction uses MIT-licensed pdfplumber and its PDFMiner backend. PyMuPDF’s
AGPL or commercial terms would add a licensing decision for deployment.
The subprocess has a wall clock deadline, CPU and output limits, and a Linux
address-space limit. The host worker also checks observed peak memory. It
runs outside API requests without inheriting database credentials. PDFs with
detected active content, corrupt structures or passwords are rejected.
Original and normalized Unicode text are retained by page. Ruled-table
extraction preserves row and cell positions and flags results for verification.
Complex layouts can require manual reading. Images with insufficient native
text flag a page for OCR. The worker does not run an OCR engine.
[PyMuPDF licensing](https://pymupdf.io/licensing), [pdfplumber project](https://github.com/jsvine/pdfplumber/blob/stable/README.md)

| State | Meaning |
| --- | --- |
| Discovered / verified reference | Source reference exists. No locally acquired file. |
| Queued | Validated bytes are stored and work is due or scheduled for retry. |
| Processing | A live worker holds a finite lease. |
| Completed / partial | Extraction results committed. Partial has page or table warnings or gaps. |
| OCR required | Native text was insufficient and pages contain images. |
| Failed | Permanent rejection or retry limit reached. |

Under `/api/v1/development`, GET `/tenders/{tender_id}/documents` lists
references, `/tenders/{tender_id}/documents/{document_id}/versions` lists
versions, and the version’s `/pages` and `/content` endpoints provide
paginated searchable extraction and authorized PDF delivery. The download
uses HTTP Range and private no-store headers. Next.js streams the protected
content and the local browser’s native viewer handles PDF navigation.
The authorized ingestion page reads `/document-metrics`. There are no public
document job controls or endpoints for stored private documents. Existing
public issuer links retain their prior behavior.

```sh
cd backend
.venv/bin/python -m app.modules.tender_documents import \
  --tender TENDER_UUID --path ../local-data/input.pdf --kind bid
.venv/bin/python -m app.modules.tender_documents worker
# For a bounded run:
.venv/bin/python -m app.modules.tender_documents process --limit 5
.venv/bin/python -m app.modules.tender_documents stats
.venv/bin/python -m app.modules.tender_documents show --version VERSION_UUID
.venv/bin/python -m app.modules.tender_documents retry --version VERSION_UUID
.venv/bin/python -m app.modules.tender_documents reprocess --version VERSION_UUID
# Only for an existing verified GeM reference and after authorization:
FETCH_DATA=true .venv/bin/python -m app.modules.tender_documents acquire \
  --tender TENDER_UUID --document DOCUMENT_UUID --live-approved
```

For a Celery acquisition, also set `GEM_LIVE_AUTHORIZED=true` in the CLI and
worker environments and append `--queue`. Existing stored documents can be
processed with `FETCH_DATA=false`. [Production scheduling](production-deployment.md)
