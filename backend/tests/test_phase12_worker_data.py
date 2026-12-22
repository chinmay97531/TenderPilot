from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from phase8_fixtures import synthetic
from sqlalchemy import select
from test_integration import isolated_settings as isolated_settings
from test_phase8_accounts import API, ORIGIN, register_and_login, settings

from app.alerts.service import dispatch_alerts, track_saved
from app.db.models.account import BusinessProfile, EligibilityAssessment, EligibilityRelease, User
from app.db.models.alerts import AlertScanCursor, Notification, SavedSearch
from app.db.models.preparation import PreparationWorkspace
from app.db.models.requirements import LocalAssessment, RequirementRevision
from app.db.models.tender import Tender, TenderCorrigendum
from app.eligibility import repository
from app.main import create_app

pytestmark = pytest.mark.integration


async def add_profile(session, token):
    user = User(email=f"{uuid4().hex}@example.test", full_name="Owner", password_hash="unused")
    session.add(user)
    await session.flush()
    profile = BusinessProfile(user_id=user.id, data={"preferences": {"categories": [token]}})
    session.add(profile)
    await session.flush()
    return profile


async def add_tenders(session, token, moment, count):
    first = await synthetic(session)
    row = await session.get(Tender, first)
    row.title = f"Advisory {token}"
    row.closes_at = moment + timedelta(days=2)
    rows = [row]
    for index in range(1, count):
        copy = Tender(
            source_key=row.source_key,
            external_id=f"{token}-{index}",
            reference_number=f"{token}-{index}",
            title=f"Opportunity {token}",
            catalog_visible=True,
            tender_type="bid",
            source_status="open",
            last_synced_at=moment,
            source_observed_at=moment,
            fingerprint="a" * 64,
            official_url=row.official_url,
            listing_url=row.listing_url,
            closes_at=row.closes_at + timedelta(hours=index),
        )
        session.add(copy)
        rows.append(copy)
    await session.flush()
    return rows


async def add_assessment(session, profile, tender, *, profile_version):
    release = await session.scalar(
        select(EligibilityRelease).where(EligibilityRelease.tender_id == tender.id)
    )
    release.source_fingerprint = await repository.source_fingerprint(session, tender)
    assessment = EligibilityAssessment(
        profile_id=profile.id,
        tender_id=tender.id,
        release_id=release.id,
        profile_version=profile_version,
        rules_version="test",
        fingerprint=repository.fingerprint(profile, release, tender),
        result={
            "overall": "potentially_eligible",
            "explanation": "Synthetic assessment",
            "findings": [],
            "checklist": [],
            "roadmap": [],
            "counts": {},
        },
    )
    session.add(assessment)
    return assessment


async def add_preparation(session, profile, tender):
    review = RequirementRevision(
        tender_id=tender.id,
        revision=1,
        stage="reviewed",
        source_fingerprint="a" * 64,
        contents={"items": []},
    )
    session.add(review)
    await session.flush()
    moment = datetime.now(UTC)
    assessments = [
        LocalAssessment(
            profile_id=profile.id,
            tender_id=tender.id,
            review_id=review.id,
            profile_version=profile.version,
            rules_version="test",
            fingerprint=uuid4().hex * 2,
            result={},
            created_at=moment + timedelta(seconds=index),
        )
        for index in range(2)
    ]
    session.add_all(assessments)
    await session.flush()
    workspace = PreparationWorkspace(
        profile_id=profile.id,
        tender_id=tender.id,
        assessment_id=assessments[0].id,
        review_id=review.id,
        plan={},
    )
    session.add(workspace)
    return workspace


async def test_dispatch_rotates_every_parent_and_saved_search_page(isolated_settings):
    app = create_app(settings(isolated_settings))
    token = "fairness" + uuid4().hex[:8]
    now = datetime.now(UTC)
    async with app.router.lifespan_context(app):
        async with app.state.sessions.begin() as session:
            tenders = await add_tenders(session, token, now, 22)
            profiles = [await add_profile(session, token) for _ in range(3)]
            users = {profile.user_id for profile in profiles}
            searches = [
                SavedSearch(user_id=profile.user_id, name="Matches", filters={"q": token})
                for profile in profiles
            ]
            session.add_all(searches)
            for index, profile in enumerate(profiles):
                # Exercise the composite watch key by using two tenders for one user.
                for tender in tenders[:2]:
                    await track_saved(session, profile.user_id, tender)
                await add_assessment(session, profile, tenders[0], profile_version=9)
                # Use distinct source rows because a review revision is per tender.
                await add_preparation(session, profile, tenders[index + 2])
            search_ids = {row.id for row in searches}
            search_updates = {row.id: row.updated_at for row in searches}

        for _ in range(40):
            counts = await dispatch_alerts(app.state.sessions, batch=1, now=now)
            assert counts["saved_search"] <= 20
            assert counts["recommendation"] <= 5
            assert counts["deadline"] <= 1
            assert counts["stale_assessment"] <= 1
            assert counts["preparation"] <= 1
            async with app.state.sessions() as session:
                query = select(Notification).where(Notification.user_id.in_(users))
                notices = (await session.scalars(query)).all()
            if len(notices) == 3 * (22 + 5 + 2 + 1 + 1):
                break

        for user in users:
            own = [notice for notice in notices if notice.user_id == user]
            assert {notice.tender_id for notice in own if notice.type == "saved_search"} == {
                row.id for row in tenders
            }
            assert sum(notice.type == "recommendation" for notice in own) == 5
            assert sum(notice.type == "deadline" for notice in own) == 2
            assert sum(notice.type == "stale_assessment" for notice in own) == 1
            assert sum(notice.type == "preparation" for notice in own) == 1
        async with app.state.sessions() as session:
            cursors = (await session.scalars(select(AlertScanCursor))).all()
            assert {cursor.stream for cursor in cursors} == {
                "saved_searches",
                "watches",
                "profiles",
                "assessments",
                "preparations",
            }
            saved = await session.scalars(select(SavedSearch).where(SavedSearch.id.in_(search_ids)))
            assert {search.id: search.updated_at for search in saved} == search_updates


async def test_watch_uses_exact_deadline_and_source_closed_and_assessment_ignores_day_only(
    isolated_settings, monkeypatch
):
    app = create_app(settings(isolated_settings))
    now = datetime.now(UTC)
    async with app.router.lifespan_context(app):
        async with app.state.sessions.begin() as session:
            tender_id = await synthetic(session)
            tender = await session.get(Tender, tender_id)
            baseline = (now + timedelta(days=2)).replace(microsecond=100_000)
            tender.closes_at = baseline
            profile = await add_profile(session, "nonmatching")
            user_id = profile.user_id
            await track_saved(session, user_id, tender)
            await add_assessment(session, profile, tender, profile_version=profile.version)
        query = select(Notification.type).where(Notification.user_id == user_id)
        day = repository.today()
        monkeypatch.setattr(repository, "today", lambda: day + timedelta(days=1))
        await dispatch_alerts(app.state.sessions, now=now)
        async with app.state.sessions() as session:
            before = list(await session.scalars(query))
        assert before == ["deadline"]

        async with app.state.sessions.begin() as session:
            tender = await session.get(Tender, tender_id)
            tender.closes_at = baseline + timedelta(microseconds=500)
            tender.source_status = "closed"
            session.add(
                TenderCorrigendum(
                    tender_id=tender_id,
                    external_id="phase12-source-change",
                    title="Source change",
                    url="https://example.test/phase12-correction",
                )
            )
        await dispatch_alerts(app.state.sessions, now=now)
        await dispatch_alerts(app.state.sessions, now=now)
        async with app.state.sessions() as session:
            after = list(await session.scalars(query))
        assert sorted(after) == sorted(
            ["deadline", "deadline_changed", "closed", "corrigendum", "stale_assessment"]
        )
        async with app.state.sessions.begin() as session:
            tender = await session.get(Tender, tender_id)
            tender.closes_at = baseline + timedelta(microseconds=600)
        await dispatch_alerts(app.state.sessions, now=now)
        async with app.state.sessions() as session:
            notices = list(await session.scalars(query))
        assert notices.count("deadline_changed") == 2
        assert notices.count("closed") == 1


async def test_warm_recommendations_and_account_projections_follow_lifecycle(isolated_settings):
    token = "lifecycle" + uuid4().hex[:8]
    email = f"{uuid4().hex}@example.test"
    app = create_app(settings(isolated_settings, cache_default_ttl=600))
    path = API + "/recommendations?limit=2"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            headers={"Origin": ORIGIN},
        ) as owner,
    ):
        await register_and_login(owner, email)
        created = await owner.put(
            API + "/business-profile",
            json={"version": 0, "data": {"preferences": {"categories": [token]}}},
        )
        assert created.status_code == 200
        profile_id = UUID(created.json()["id"])
        async with app.state.sessions.begin() as session:
            tenders = await add_tenders(session, token, datetime.now(UTC), 4)
            private, closed, deleted, public = tenders
            private.title = f"Non-public marker {token}"
            profile = await session.get(BusinessProfile, profile_id)
            await add_preparation(session, profile, private)
            await add_preparation(session, profile, public)
            for tender in [private, public]:
                session.add(
                    Notification(
                        user_id=profile.user_id,
                        title=tender.title,
                        message=f'An existing notice for "{tender.title}".',
                        tender_id=tender.id,
                        href=f"/tenders/{tender.id}",
                        type="preparation",
                        dedup_key=str(tender.id),
                    )
                )
            user_id = profile.user_id

        async def recommended_ids():
            response = await owner.get(path)
            assert response.status_code == 200
            return [UUID(item["tender"]["id"]) for item in response.json()]

        assert await recommended_ids() == [private.id, closed.id]
        cache = app.state.cache
        [key] = [
            key async for key in cache.scan_iter(match=f"recommendations:{user_id}:{profile_id}:*")
        ]
        await cache.set(key, '{"bad": true}', ex=600)
        assert await recommended_ids() == [private.id, closed.id]
        async with app.state.sessions.begin() as session:
            hidden = await session.get(Tender, private.id)
            hidden.catalog_visible = False
            future_closed = await session.get(Tender, closed.id)
            future_closed.source_status = "closed"
        assert await recommended_ids() == [deleted.id, public.id]
        async with app.state.sessions.begin() as session:
            await session.delete(await session.get(Tender, deleted.id))
        assert await recommended_ids() == [public.id]

        dashboard = await owner.get(API + "/account-dashboard")
        assert dashboard.status_code == 200
        assert [row["tender_id"] for row in dashboard.json()["preparations"]] == [str(public.id)]
        assert private.title not in dashboard.text and str(private.id) not in dashboard.text
        assert public.title in dashboard.text and str(public.id) in dashboard.text
        notes = (await owner.get(API + "/notifications")).json()
        [redacted] = [row for row in notes if row["tender_id"] is None]
        [visible] = [row for row in notes if row["tender_id"] == str(public.id)]
        assert visible["title"] == public.title and visible["href"] == f"/tenders/{public.id}"
        assert redacted["href"] is None and private.title not in str(redacted)
        read = await owner.post(f"{API}/notifications/{redacted['id']}/read")
        assert read.status_code == 200 and read.json()["read_at"]
        assert read.json()["tender_id"] is None and str(private.id) not in read.text
        assert private.title not in read.text

        assert (await owner.delete(API + "/business-profile")).status_code == 200
        assert await recommended_ids() == []
        recreated = await owner.put(
            API + "/business-profile",
            json={"version": 0, "data": {"preferences": {"categories": ["unmatchedcategory"]}}},
        )
        assert recreated.status_code == 200
        assert recreated.json()["version"] == created.json()["version"] == 1
        assert recreated.json()["id"] != created.json()["id"]
        assert await recommended_ids() == []


async def test_cached_recommendations_detect_first_review_on_unchanged_listing(isolated_settings):
    from app.eligibility.recommendations import cached_recommendations

    cfg = settings(isolated_settings, cache_default_ttl=600)
    app = create_app(cfg)
    token = "initial" + uuid4().hex[:8]
    async with app.router.lifespan_context(app), app.state.sessions() as session:
        profile = await add_profile(session, token)
        tender = (await add_tenders(session, token, datetime.now(UTC), 1))[0]
        release = await session.scalar(
            select(EligibilityRelease).where(EligibilityRelease.tender_id == tender.id)
        )
        evidence = release.evidence
        await session.delete(release)
        await session.flush()
        cache = app.state.cache
        [before] = await cached_recommendations(session, profile, cache, cfg)
        assert before.review_revision is None and before.documents == []
        [key] = [
            key
            async for key in cache.scan_iter(
                match=f"recommendations:{profile.user_id}:{profile.id}:*"
            )
        ]
        cached = await cache.get(key)
        assert cached

        session.add(
            EligibilityRelease(
                tender_id=tender.id,
                revision=1,
                source_fingerprint=await repository.source_fingerprint(session, tender),
                evidence=evidence,
            )
        )
        await session.flush()
        [after] = await cached_recommendations(session, profile, cache, cfg)
        assert before.tender == after.tender
        assert after.review_revision == 1
        assert "GST registration certificate" in after.documents
        assert "emd_exemption" in after.review_signals
        assert await cache.get(key) != cached


async def test_shared_candidates_isolate_assessments_and_delivery(isolated_settings):
    from app.alerts.service import _Delivery
    from app.db.models.alerts import NotificationPreference
    from app.eligibility.recommendations import recommendation_pages, recommendations
    from app.repositories.tenders import search_tenders, search_window
    from app.schemas.tenders import TenderFilters

    app = create_app(settings(isolated_settings))
    token = uuid4().hex[:10]
    now = datetime.now(UTC)
    async with app.router.lifespan_context(app), app.state.sessions() as session:
        one = await add_profile(session, token)
        two = await add_profile(session, token)
        tenders = await add_tenders(session, token, now, 21)
        await add_assessment(session, one, tenders[0], profile_version=one.version)
        session.add(NotificationPreference(user_id=two.user_id, enabled_types=[]))
        await session.flush()
        for n in (1, 2, 3):
            filters = TenderFilters(q=token, page=n, page_size=20)
            normal = await search_tenders(session, filters)
            items, more = await search_window(session, filters)
            assert items == normal.items and more == (n == 1)
        pages = await recommendation_pages(session, [one, two], limit=5, now=now)
        for profile in (one, two):
            assert pages[profile.user_id] == await recommendations(
                session, profile, limit=5, now=now
            )
        assert pages[one.user_id][0].kind == "potentially_eligible"
        assert pages[two.user_id][0].kind == "relevant"
        pending = _Delivery()
        for owner in (one.user_id, two.user_id):
            for i in range(502):
                pending.add(
                    owner,
                    kind="deadline",
                    title="Closing",
                    message="private details",
                    tender_id=tenders[0].id,
                    href=None,
                    dedup_key=str(i % 501),
                )
        assert (await pending.deliver(session))["deadline"] == 501
        assert not any((await pending.deliver(session)).values())
        notices = (
            await session.scalars(
                select(Notification).where(Notification.user_id.in_([one.user_id, two.user_id]))
            )
        ).all()
        assert len(notices) == 501
        assert all(n.user_id == one.user_id and "private details" not in n.message for n in notices)
