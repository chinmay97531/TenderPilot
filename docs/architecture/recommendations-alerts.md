# Recommendations and alerts

Phase 8 already lets a signed-in account save a public tender and see a short
list of recommendations. Phase 11 keeps that workspace and adds weighted,
explainable ranking, saved searches, and an in-app notification center.
It does not add a second bookmark store, a document vault, email, SMS,
WhatsApp, or a new broker. Private preview tenders stay out of public
recommendations. No model is called.

## What Phase 8 already owned

`saved_tenders` still uses the `(user_id, tender_id)` primary key. `PUT` is
idempotent and `DELETE` removes only the caller's row. The recommendation
response still includes `tender`, `kind`, and `reasons`. Phase 11 adds
`relevance` and `signals` to that response.

`opportunity()` in the eligibility repository is unchanged. Recommendation
queries use their own public-catalog predicate so a change here cannot change
eligibility selection.

## Ranking

A recommendation is a match between the business profile and a public notice.
`relevance` is that match strength, from 0 to 1. It is not a chance of winning.

SQL selects at most 200 candidates before Python scores them. A candidate must
be catalog-visible, not `closed` or `cancelled`, and either have no deadline or
a deadline after `minimum_days_to_close`. An explicit `contract_limit_inr`
excludes a tender only when both amounts are known and the tender is larger.
A missing deadline is unknown, not a penalty and not an expiry. Private and
inaccessible tenders never enter the candidate query. Enabled saved searches
also contribute matches through the existing catalog search, still limited to
public rows.

Each known signal scores 0 or 1. A signal with nothing to compare is left out
of both the total and the denominator.

| Signal | Weight | Compared with |
| --- | --- | --- |
| Product or service | 0.40 | Preferred categories, product and service categories, and the business industry, against the tender category and title. A category hit is not an eligibility result. |
| Declared capability | 0.20 | Products, services, manufacturing, distribution, and activities, against the title. |
| Location | 0.15 | Preferred, business, delivery, and service locations, against city or state. |
| Explicit preference | 0.15 | A saved-search criterion or a preferred industry. A saved search is stored preference, not a second ranker. Preferred industries can also match the 0.40 signal when they are the business industry. |
| Remaining time | 0.10 | Only when `closes_at` is known and another signal already matched. Inside seven days scores 1, inside thirty days scores 0.6, and later scores 0.3. |

`relevance` is the weighted sum divided by the sum of weights for known
signals, quantized to four decimal places. Time is omitted when no other
signal is positive, so an open tender is not recommended only because it has a
deadline. A tender with no positive non-time signal is dropped.

Ties break by higher relevance, then earlier `closes_at` with missing deadlines
last, then tender id. Pagination is `offset` and `limit`. The default limit is
10 and the maximum is 20.

Reasons are plain sentences: category match, declared capability, preferred
location, saved search, preferred industry, closing soon, and a recorded MSME
exemption. The MSME sentence says the notice records an exemption and the
business must confirm it. Registration stage `planning` or `not_registered`
still receives interest-based recommendations. If no eligibility assessment
exists, the card says eligibility has not been assessed. A current
`potentially_eligible` assessment may add that reason and set `kind`. Category
similarity never sets that kind. A stale assessment says the saved assessment
is out of date. The saved-list status uses the full public fingerprint, which
includes the date, so a saved row can show stale on a later day. Alert
delivery does not use that daily component.

The page is cached in Valkey at
`recommendations:{user_id}:{profile_version}:{digest}:{offset}:{limit}` for
the existing cache TTL. The digest covers the latest assessment timestamp and
the saved-search id, update time, and enabled flag, so a profile edit, a new
assessment, or a saved-search change misses the old page. The user id keeps
accounts apart. A Redis error does not fail the request; the page is computed
and returned uncached. Catalog edits that do not change the profile rely on
the TTL. There is no new environment variable.

## Saved tenders

`GET /saved-tenders` accepts `sort=saved|deadline|relevance` and a status
filter. One query joins the public catalog row, the latest public eligibility
result, and the owned preparation workspace. Eligibility is `not_assessed`,
`current`, or `stale`. Preparation is `none`, `active`, or
`needs_reconciliation`. Expired and cancelled tenders remain in the saved list
and are labeled. They do not appear in active recommendations. Relevance
sorting ranks at most 100 saved rows in the request, then applies the page.

Saving a tender records an alert watch with the deadline and the latest
corrigendum id seen at that moment. A repeated save does not reset that
baseline. Removing the save deletes the watch.

## Saved searches and preferences

Migration `0013_alerts` revises `0012_bid_preparation`.

- `saved_searches` stores the owner, name, enabled flag, notify flag, catalog
  `TenderFilters` JSON, and `last_matched_at`. Names are unique per user.
  An account can keep 20 searches. A duplicate name returns 409.
- `notification_preferences` is one row per user. When the row is absent, the
  code defaults apply: reminders at 7, 3, and 1 days, and every in-app type
  enabled. There is no SMS, WhatsApp, or email channel.
- `notifications` stores the type, title, message, optional tender id, a
  server-built relative href, `created_at`, `read_at`, and `dedup_key`.
  `(user_id, dedup_key)` is unique.
- `alert_watches` stores the last seen deadline and corrigendum id for each
  saved tender.

Notification copy names the tender and the event. It does not include profile
or financial details. Href values are `/tenders/{id}` or
`/tenders/{id}/eligibility`, and only when the tender is catalog-visible. A
private tender notification has no public href.

Account routes, all behind the existing session:

- `GET` and `POST /saved-searches`
- `PATCH` and `DELETE /saved-searches/{id}`
- `GET` and `PUT /notification-preferences`
- `GET /notifications` and `GET /notifications/unread-count`
- `POST /notifications/{id}/read` and `POST /notifications/read`

Saved-search matching calls `search_tenders()` with the stored filters and
does not include private rows. The Next.js workspace proxy allowlist includes
these routes. Request bodies stay inside the existing size limit.

## Alert delivery

`tenderpilot.dispatch_alerts` is a task on the existing Celery app. Tests call
the same async function directly. `make worker` still starts the worker;
delivery on a schedule also needs Celery beat, which is not a new service.
The beat interval is 900 seconds and lives in code.

A run takes the PostgreSQL transaction advisory lock `872211`, so overlapping
runs wait instead of double-inserting. Inserts use `ON CONFLICT DO NOTHING` on
the dedup key. Each run processes at most 50 watches, 50 enabled searches, 50
profiles from a rotating offset, 50 assessments, and 50 preparation
workspaces.

Dedup keys:

- saved search: `search:{search_id}:{tender_id}`
- recommendation: `recommendation:{tender_id}`
- deadline: `deadline:{tender_id}:{closes_at}:{days}`
- deadline change: `deadline-changed:{tender_id}:{closes_at}`
- corrigendum: `corrigendum:{corrigendum_id}`
- stale public assessment: `stale-assessment:{assessment_id}:{release_id}:{profile_version}:{source_fingerprint}`
- preparation reconciliation: `preparation:{workspace_id}:{assessment_id}`
- expired or cancelled: `closed:{tender_id}:{status}`

Deadline windows are disjoint. A closing time inside 7 days uses the 7-day
reminder, inside 3 days uses 3, and inside 1 day uses 1. A later window does
not repeat an earlier one because the dedup key includes the window and the
timestamp. The first saved-search scan notifies the current matches once;
later scans do not repeat those tenders.

A stale-assessment alert fires when the release id or the profile version no
longer matches. It does not fire only because the public fingerprint's date
component changed, which would notify every day. Preparation uses the existing
workspace assessment mismatch: the latest local assessment id differs from the
id stored on the workspace. The worker does not recalculate eligibility and
does not call a model. Comparisons use timezone-aware datetimes.

```mermaid
flowchart LR
  worker[ExistingCeleryWorker] --> scan[BoundedAlertScan]
  scan --> lock[PostgresAdvisoryLock]
  lock --> searches[SavedSearches]
  lock --> watches[SavedTenderWatches]
  searches --> insert[IdempotentNotificationInsert]
  watches --> insert
  insert --> inbox[AccountNotificationCenter]
```

## Dashboard

`/account` still renders the account workspace. It now shows recommendations
with reasons, saved tenders and their eligibility and preparation status,
upcoming deadlines, active preparation summaries, stale assessments, unread
notifications, and saved searches. Empty states say what to add. Cards link
to the public tender and eligibility pages. Preparation and assistant links
stay on the tender surfaces that already own them.

`/account/notifications` lists notifications and can mark one or all as read.
`/account/searches` creates, disables, and deletes saved searches. Both use
the existing glass and surface sections.

## Verification

These results were observed on 5 December 2026 against this working tree.
They are not carried over from Phase 10.

Ranking unit tests: 7 passed. The full backend suite on a disposable
PostgreSQL and Valkey project, with a clean process environment, was
148 passed and 2 skipped in 25.49 seconds. The skipped tests are the existing
opt-in external provider checks. Ruff and mypy reported no issues
(119 source files). On an earlier disposable database, Alembic upgraded to
`0013_alerts`, `alembic check` reported no new upgrade operations, downgrade
returned to `0012_bid_preparation`, and upgrade applied `0013_alerts` again.

One observed `GET /recommendations` for the single synthetic tender in
`tests/test_phase11_alerts.py` took 107.3 ms, including the HTTP handler.
That is not a catalog benchmark and not an `EXPLAIN` measurement.

Frontend: 50 tests passed, ESLint, strict TypeScript, Prettier, and
`npm run build` succeeded.

The browser walk used two synthetic accounts, an isolated PostgreSQL and
Valkey project, the API on `127.0.0.1:8011`, and the production frontend on
`127.0.0.1:3011`. A second `next dev` server could not start because the
existing frontend on port 3000 was left running. The walk signed in, saved a
preferred category, and saw the synthetic tender recommended with the
category reason, a closing-soon reason, and the note that eligibility had
not been assessed. It requested an assessment, opened **Eligibility and
preparation gaps**, saved the tender, and created a saved search. One alert
scan produced the saved-search match, the recommendation, and the 3-day
deadline reminder. Marking one notification read removed its button, and
marking all read removed the rest. After the closing time moved from 2 days
to 12 days and a corrigendum was recorded, the next scan added the deadline
change and corrigendum notices. Their links opened the public tender. The
saved list showed the tender as active, with an out-of-date assessment and
no preparation workspace. The second account's dashboard had no
recommendations, saves, searches, or alerts.

Two defects showed up in that walk and were fixed before the walk finished.
Saving a search cleared the form through the event after the request
returned, so React had already dropped `currentTarget` and the new row did
not appear until reload. The form now keeps the element and reports a failed
save. A changed notice also dropped the release match, so the dashboard hid
an assessment that the saved list already called out of date. That
assessment now stays in the review section. After the API restart, the
owner's dashboard listed it. After the frontend rebuild, a second saved
search appeared immediately and the form fields were empty.

The walk did not open the Phase 10 preparation workspace or call the mock
assistant. Those stay on the preview tender surface. The account preparation
section correctly said there was no workspace. The isolated browser project
was removed afterward. The existing servers on ports 3000 and 8000 were not
stopped. Neon was not migrated.
