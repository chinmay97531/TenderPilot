# Tender data coverage

| Source evidence | Local representation |
| --- | --- |
| `b_id`, fallback `id`, `b_bid_number` | Provider identity, reference and `B` or `R` classification |
| `b_id_parent`, `b_bid_number_parent` | Parent provider identity and reference. Resolution requires a same-source regular bid and agreement when both are present. |
| Category, quantity, ministry, department and description fields | Existing nullable normalized columns |
| `bd_details_is_boq`, `b_is_custom_item`, `ba_is_global_tendering`, `is_high_value` | Independent nullable indicators, based on observed single-value arrays |
| Start/end source fields | Existing timestamp normalization. Offset-aware instants only. Date-only start kept as a day. |
| `bid_schedule`, `parent_bid_schedule`, `b_bid_type` and numeric statuses | Retained in captured raw metadata pending a verified interpretation |
| Observation, synchronization and source identity | Existing ingestion bookkeeping, source-scoped identity and checkpoints |

Regular and reverse auction records can both carry BOQ and custom flags.
A missing flag is unknown. A listing start is displayed as a start, including
the legacy source date stored internally in `published_on`. Independent GeM
publication dates and a listing-to-PDF date comparison remain unverified.
Goods and services are represented through their categories pending a
verified separate source discriminator.

The tender coverage migration is additive. Backfill reads only existing
stored metadata and updates private tender normalization fields without
changing publication flags. Relationship resolution runs on local detail
reads, so a parent arriving after an auction becomes immediately available.
Ambiguous or conflicting relationships remain unresolved. The protected
catalog exposes BOQ and custom filters and the detail shows all four flags
and locally known relationships. The development overview reports applicable
flag counts and categories. The public query masks connector-only fields.

```sh
cd backend
.venv/bin/python -m app.modules.backfill_gem --dry-run
.venv/bin/python -m app.modules.backfill_gem --apply
.venv/bin/python -m app.modules.backfill_gem --dry-run
```

[Verified filters and authorization](gem-filter-investigation.md)
