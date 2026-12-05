import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from phase8_fixtures import synthetic
from sqlalchemy import func, select
from test_integration import isolated_settings as isolated_settings
from test_phase8_accounts import API, ORIGIN, register_and_login, settings

from app.alerts.service import dispatch_alerts
from app.db.models.account import BusinessProfile
from app.db.models.alerts import Notification
from app.db.models.preparation import PreparationWorkspace
from app.db.models.requirements import LocalAssessment, RequirementRevision
from app.db.models.tender import Tender, TenderCorrigendum
from app.main import create_app


@pytest.mark.integration
async def test_alerts_are_owned_deduplicated_and_idempotent(isolated_settings):
    token = "phase11" + uuid4().hex[:8]
    app = create_app(settings(isolated_settings))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            headers={"Origin": ORIGIN},
        ) as owner,
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            headers={"Origin": ORIGIN},
        ) as other,
    ):
        async with app.state.sessions.begin() as session:
            tender_id = await synthetic(session)
            hidden_id = await synthetic(session)
            hidden = await session.get(Tender, hidden_id)
            assert hidden
            hidden.catalog_visible = False
            tender = await session.get(Tender, tender_id)
            assert tender
            tender.closes_at = datetime.now(UTC) + timedelta(days=2)
            tender.title = f"Synthetic {token} opportunity"
        await register_and_login(owner, f"{uuid4().hex}@example.test")
        await register_and_login(other, f"{uuid4().hex}@example.test")
        profile = {
            "business": {
                "business_type": "individual",
                "registration_stage": "planning",
                "name": "New bidder",
            },
            "preferences": {"categories": [token]},
            "completed": True,
        }
        saved_profile = await owner.put(
            API + "/business-profile", json={"version": 0, "data": profile}
        )
        assert saved_profile.status_code == 200
        profile_id = saved_profile.json()["id"]
        assert (await owner.put(f"{API}/saved-tenders/{hidden_id}")).status_code == 404
        assert (await owner.put(f"{API}/saved-tenders/{tender_id}")).status_code == 200
        assert (await owner.put(f"{API}/saved-tenders/{tender_id}")).status_code == 200
        created = await owner.post(
            API + "/saved-searches",
            json={"name": "Pumps", "filters": {"q": token}},
        )
        assert created.status_code == 201
        search_id = created.json()["id"]
        assert (
            await owner.post(
                API + "/saved-searches", json={"name": "Pumps", "filters": {"q": token}}
            )
        ).status_code == 409
        assert (await other.get(API + "/saved-searches")).json() == []
        recommendations = (await owner.get(API + "/recommendations")).json()
        assert recommendations
        assert recommendations[0]["tender"]["id"] == str(tender_id)
        assert "Matches your business category." in recommendations[0]["reasons"]
        assert recommendations[0]["kind"] == "relevant"
        assert "Eligibility has not been assessed." in recommendations[0]["reasons"]
        started = datetime.now(UTC)
        await asyncio.gather(
            dispatch_alerts(app.state.sessions, now=started),
            dispatch_alerts(app.state.sessions, now=started),
        )
        await dispatch_alerts(app.state.sessions, now=started)
        notices = (await owner.get(API + "/notifications")).json()
        kinds = {item["type"] for item in notices}
        assert {"saved_search", "recommendation", "deadline"} <= kinds
        assert all(item["href"].startswith("/tenders/") for item in notices if item["href"])
        assert "New bidder" not in " ".join(item["message"] for item in notices)
        assert (await other.get(API + "/notifications")).json() == []
        assert (await owner.get(API + "/notifications/unread-count")).json()["unread"] == len(
            notices
        )
        target = notices[0]["id"]
        assert (await other.post(f"{API}/notifications/{target}/read")).status_code == 404
        assert (await owner.post(f"{API}/notifications/{target}/read")).status_code == 200
        assert (await owner.post(API + "/notifications/read")).json()["unread"] == 0
        async with app.state.sessions.begin() as session:
            tender = await session.get(Tender, tender_id)
            assert tender
            tender.closes_at = datetime.now(UTC) + timedelta(days=12)
            session.add(
                TenderCorrigendum(
                    tender_id=tender_id,
                    external_id="phase11-correction",
                    title="Date correction",
                    url="https://example.test/corrigendum",
                )
            )
            profile_row = await session.get(BusinessProfile, profile_id)
            assert profile_row
            revision = RequirementRevision(
                tender_id=tender_id,
                revision=9,
                stage="reviewed",
                source_fingerprint="b" * 64,
                contents={"items": []},
            )
            session.add(revision)
            await session.flush()
            first = LocalAssessment(
                profile_id=profile_row.id,
                tender_id=tender_id,
                review_id=revision.id,
                profile_version=profile_row.version,
                rules_version="phase11",
                fingerprint="c" * 64,
                result={"overall": "potentially_eligible"},
            )
            second = LocalAssessment(
                profile_id=profile_row.id,
                tender_id=tender_id,
                review_id=revision.id,
                profile_version=profile_row.version,
                rules_version="phase11",
                fingerprint="d" * 64,
                result={"overall": "potentially_eligible"},
            )
            moment = datetime.now(UTC)
            first.created_at = moment - timedelta(minutes=5)
            second.created_at = moment
            session.add_all((first, second))
            await session.flush()
            session.add(
                PreparationWorkspace(
                    profile_id=profile_row.id,
                    tender_id=tender_id,
                    assessment_id=first.id,
                    review_id=revision.id,
                    version=1,
                    plan={},
                )
            )
        await dispatch_alerts(app.state.sessions, now=datetime.now(UTC))
        again = (await owner.get(API + "/notifications")).json()
        changed = {item["type"] for item in again}
        assert {"deadline_changed", "corrigendum", "preparation"} <= changed
        saved = await owner.get(API + "/saved-tenders", params={"sort": "relevance"})
        assert saved.status_code == 200
        assert saved.json()[0]["tender"]["id"] == str(tender_id)
        assert saved.json()[0]["preparation"] == "needs_reconciliation"
        assert (await owner.delete(f"{API}/saved-searches/{search_id}")).status_code == 204
        async with app.state.sessions() as session:
            total = await session.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.type == "deadline", Notification.tender_id == tender_id)
            )
        assert total == 1
