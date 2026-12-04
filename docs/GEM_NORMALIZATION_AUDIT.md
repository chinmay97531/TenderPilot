# Live GeM normalization audit

**4 December 2026 IST**

The configured local PostgreSQL database contained 100 GeM rows with raw
metadata. All were reverse auctions and all were private. The dry run
projected changes to 100 records. The backfill applied those changes, and
a separate read-only run found zero remaining changes. All counts below
are from the stored local sample. No GeM requests were made.

## Stored coverage before and after

| Database column | Initially populated | Initially missing | Populated after | Missing after |
| --- | ---: | ---: | ---: | ---: |
| `starts_at` | 0 | 100 | 100 | 0 |
| `closes_at` | 0 | 100 | 100 | 0 |
| `published_on` | 0 | 100 | 100 | 0 |
| `ministry` | 0 | 100 | 70 | 30 |
| `department` | 0 | 100 | 97 | 3 |
| `quantity` | 100 | 0 | 100 | 0 |
| `category_id` | 100 | 0 | 100 | 0 |
| `tender_type` | 100 | 0 | 100 | 0 |
| `parent_reference` | 0 | 100 | 100 | 0 |
| `external_id` | 100 | 0 | 100 | 0 |
| `provider_external_id` | 100 | 0 | 100 | 0 |
| `reference_number` | 100 | 0 | 100 | 0 |
| `source_status (known values)` | 0 | 100 | 0 | 100 |

Zero records failed normalization or conflicted with their stored tender
identity. The source supplied an explicit UTC offset in all 100
`final_start_date_sort` and `final_end_date_sort` values. All 100 ends were
later than their starts. The four older date aliases were absent in this
sample. They remain supported as fallbacks. A parseable date without a
timezone can supply its written calendar day but leaves the instant
unset. The raw timestamp strings stay intact.

## Raw source field coverage

Counts are mutually exclusive per field across the 100 raw rows. Missing
includes empty arrays and recognized placeholders. Invalid means a value
failed the applicable type, format, or target-column check.

| Source field | Database column or use | Populated | Missing | Invalid |
| --- | --- | ---: | ---: | ---: |
| `id` | `provider_external_id (fallback)` | 100 | 0 | 0 |
| `b_id` | `external_id, provider_external_id` | 100 | 0 | 0 |
| `b_bid_number` | `reference_number, tender_type` | 100 | 0 | 0 |
| `b_bid_type` | Raw metadata only | 100 | 0 | 0 |
| `b_category_name` | `category_id` | 100 | 0 | 0 |
| `bd_category_name` | `category_id (fallback)` | 67 | 12 | 21 |
| `b_total_quantity` | `quantity` | 100 | 0 | 0 |
| `final_start_date_sort` | `starts_at, published_on` | 100 | 0 | 0 |
| `final_end_date_sort` | `closes_at` | 100 | 0 | 0 |
| `final_start_date` | `starts_at, published_on` | 0 | 100 | 0 |
| `final_end_date` | `closes_at` | 0 | 100 | 0 |
| `b_start_date` | `starts_at, published_on` | 0 | 100 | 0 |
| `b_end_date` | `closes_at` | 0 | 100 | 0 |
| `ba_official_details_minName` | `ministry` | 70 | 30 | 0 |
| `ba_official_details_deptName` | `department` | 97 | 3 | 0 |
| `b_id_parent` | Raw metadata only | 100 | 0 | 0 |
| `b_bid_number_parent` | `parent_reference` | 100 | 0 | 0 |
| `b_status` | Raw metadata only | 100 | 0 | 0 |
| `ra_b_status` | Raw metadata only | 100 | 0 | 0 |
| `b_is_inactive` | Raw metadata only | 100 | 0 | 0 |
| `b_is_custom_item` | Raw metadata only | 100 | 0 | 0 |
| `is_high_value` | Raw metadata only | 100 | 0 | 0 |
| `ba_is_global_tendering` | Raw metadata only | 100 | 0 | 0 |
| `ba_is_limited_tendering` | Raw metadata only | 100 | 0 | 0 |
| `ba_is_single_packet` | Raw metadata only | 100 | 0 | 0 |
| `bid_schedule` | Raw metadata only | 12 | 88 | 0 |
| `parent_bid_schedule` | Raw metadata only | 12 | 88 | 0 |
| `b_bid_to_ra` | Raw metadata only | 100 | 0 | 0 |
| `b_buyer_status` | Raw metadata only | 100 | 0 | 0 |
| `b_cat_id` | Raw metadata only | 100 | 0 | 0 |
| `b_department_name` | `department (fallback)` | 0 | 100 | 0 |
| `b_eval_type` | Raw metadata only | 100 | 0 | 0 |
| `b_is_bunch` | Raw metadata only | 100 | 0 | 0 |
| `b_ministry_name` | `ministry (fallback)` | 0 | 100 | 0 |
| `b_organization_name` | `organization` | 0 | 100 | 0 |
| `b_ra_to_bid` | Raw metadata only | 100 | 0 | 0 |
| `b_type` | Raw metadata only | 100 | 0 | 0 |
| `bd_details_is_boq` | Raw metadata only | 11 | 89 | 0 |
| `bd_details_new_boq` | Raw metadata only | 11 | 89 | 0 |
| `is_rc_bid` | Raw metadata only | 100 | 0 | 0 |
| `parent_bid_number` | `parent_reference (fallback)` | 0 | 100 | 0 |
| `ra_b_buyer_status` | Raw metadata only | 100 | 0 | 0 |

- `id` and `b_id` agreed in all 100 rows. Tender type remains derived
  from the bid reference. Numeric bid type and status codes remain in
  raw metadata without interpretation. All stored source statuses remain
  `unknown`.
- `b_category_name` was usable for all 100 records. Of the 88 non-empty
  `bd_category_name` values, 31 differed from the primary category and 21
  exceeded the normalized 180-character limit. All were preserved in raw
  metadata. The backfill did not truncate the fallback or replace the
  primary category. Extra raw-only fields are counted by presence unless
  their shape is explicitly checked by the audit.
- Ministry was absent for 30 records. Three department values were
  placeholders and remain unset. Organization was absent from the
  listing metadata.

## Identity, parents, and publication

- Zero duplicate external IDs, provider IDs, or bid references were found.
- All 100 reverse auctions supplied a bid-type parent reference and a
  parent ID. The audit found zero self-references. All 100 parents were absent
  from the local sample, so agreement between parent IDs and references
  could not be verified against the parent records themselves.
- Before and after fingerprints of stored identity, raw metadata, source
  observation and synchronization timestamps, publication flags, and
  document IDs, links, and processing status matched. The public count
  stayed at zero.

The sample confirms timestamp coverage for the stored reverse auctions.
It does not establish the provider's sort order or field coverage for
regular live bids. No status meanings, parent records, or missing
organizational values were inferred.

## Reproduce the audit

With local TenderPilot PostgreSQL configured, run from `backend/`:

```sh
uv run --locked python -m app.modules.backfill_gem --dry-run
uv run --locked python -m app.modules.backfill_gem --apply
uv run --locked python -m app.modules.backfill_gem --dry-run
```

Apply updates only the private normalized fields and associated content
fingerprints. The audit records malformed rows and conflicting identities
without rewriting those rows. It does not overwrite a stored value with
a missing value. The command uses the existing schema.

The complete backend suite passed all 82 tests using disposable
PostgreSQL and Valkey. Ruff lint and format checks, mypy,
`alembic check`, and the production backend image build passed.
[Sanitized regression fixture](../backend/tests/fixtures/gem-normalization-sanitized.json)
