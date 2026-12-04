# GeM listing filters

The repository’s captured request and probe tests verify GET `/all-bids` to
initialize the session, followed by form-encoded POST `/all-bids-data`.
The form contains `payload` and `csrf_bd_gem_nk`. A valid JSON body can arrive
with an HTML content type.

```json
{
  "param": { "searchBid": "", "searchType": "fullText" },
  "filter": {
    "bidStatusType": "ongoing_bids",
    "byType": "all",
    "highBidValue": "",
    "byEndDate": { "from": "", "to": "" },
    "sort": "Bid-Start-Date-Latest"
  }
}
```

Page 1 omits `page`. Page 2 adds top-level `"page": 2`. The typed configuration
accepts exactly these observed values. The endpoint and complete serialized
query determine checkpoint compatibility. Request delay, page and record
caps remain independent run settings.

| Operation | Verified source-side coverage | Local coverage |
| --- | --- | --- |
| Ongoing listings, all types | Observed payload above | Existing status uses available text status and deadlines |
| Regular bid and reverse auction filters | Alternate `byType` values unverified | Type from the structured GeM reference |
| BOQ, custom, global, high value | Alternate values and filter keys unverified | Independent nullable flags on the local capture |
| Goods and services | No request filter or normalized discriminator verified | Filter by observed category names |
| Status, date range and sort | Only the default values above verified | Existing status, deadline and sorting filters |
| Keyword/reference search | Only empty search and `fullText` verified | PostgreSQL full-text and reference search |

To enable another source-side filter, capture one successful request per UI
choice with all other filters held constant. Record the exact decoded
`payload`, compare the returned references and offsets, then record page 2
with that same filter. Capture regular bids, reverse auctions, BOQ, custom,
goods, services, global and high value if the UI offers them. Also capture
one date range, alternate status, alternate sort, and keyword and reference
search. Remove cookies, CSRF values and all session information before
sharing. A filter value seen in the payload still requires confirmation that
the result matches the selected option.

No live GeM request was made. The source authorization boundary is
documented in [GeM data access](../GEM_DATA_ACCESS.md). A targeted live
regular-bid command requires a verified regular-bid filter and written access
permission. The current bounded command below uses the observed all-types
filter. It validates up to ten pages, with a maximum of 100 records per run.

```sh
cd backend
.venv/bin/python -m app.modules.ingest_gem --live-approved --dry-run \
  --max-pages 10 --max-records 100 --request-delay 2
```

Use the authorized delay if it exceeds the example. For a verified profile,
the existing resumable workflow can build a larger development sample via
separately authorized bounded runs using `--resume RUN_ID`. The cursor
retains the original query and sort. Do not use the all-types query to
silently scan for regular bids.
