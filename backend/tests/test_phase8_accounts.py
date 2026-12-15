import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from phase8_fixtures import synthetic
from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from test_integration import isolated_settings as isolated_settings

from app.accounts.profile import ProfileData
from app.accounts.security import AUDIENCE, ISSUER, signing_key
from app.core.config import Settings
from app.db.models.account import AccountToken, User, UserSession
from app.db.models.tender import Tender, TenderDocument
from app.eligibility.evaluation import CASES, MSME, STARTUP, YEARS, financial
from app.eligibility.recommendations import reviewed_signals
from app.eligibility.rules import RuleSet
from app.main import create_app
from app.modules.evaluate_eligibility import evaluate

ORIGIN = "http://localhost:3000"
PASSWORD = "local synthetic long password #81"
TOKEN_KEY = "b" * 64
API = "/api/v1"


def test_exemption_filters_require_confirmed_evidence() -> None:
    conflict = MSME.model_copy(update={"source_status": "conflict"})
    assert reviewed_signals(RuleSet(rules=[YEARS, conflict])) == []
    assert reviewed_signals(RuleSet(rules=[STARTUP, MSME])) == [
        "emd_exemption",
        "experience_exemption",
    ]
    zero = YEARS.model_copy(
        update={
            "category": "experience",
            "expression": YEARS.expression.model_copy(update={"value": 0}),
        }
    )
    assert reviewed_signals(RuleSet(rules=[zero])) == []
    assert reviewed_signals(RuleSet(rules=[zero], complete=True)) == ["zero_years"]


def test_deterministic_reviewed_cases() -> None:
    outcome = evaluate()
    assert outcome["overall_matches"] == len(CASES)
    assert outcome["rule_cases"] == outcome["rule_matches"]
    assert outcome["false_positive"] == outcome["false_negative"] == 0


def test_profile_rejects_duplicates_sensitive_fields_and_bad_certification() -> None:
    with pytest.raises(ValidationError):
        ProfileData.model_validate(
            {
                "financials": {
                    "turnover": [
                        {"start_year": 2022, "turnover_inr": "2000000"},
                        {"start_year": 2022, "turnover_inr": "3000000"},
                    ]
                }
            }
        )
    with pytest.raises(ValidationError):
        ProfileData.model_validate({"registrations": [{"kind": "pan", "number": "ignored"}]})
    with pytest.raises(ValidationError):
        ProfileData.model_validate(
            {
                "certifications": [
                    {"kind": "BIS", "issued_on": "2022-01-01", "expires_on": "2021-01-01"},
                ]
            }
        )
    with pytest.raises(ValidationError):
        ProfileData.model_validate({"completed": True, "business": {"business_type": "llp"}})


def settings(source: Settings, **values) -> Settings:
    return source.model_copy(
        update={"auth_signing_key": SecretStr(TOKEN_KEY), "cors_origins": [ORIGIN], **values}
    )


def credentials(email: str, **fields) -> dict:
    return {"email": email, "password": PASSWORD, **fields}


async def register_and_login(client: AsyncClient, email: str) -> None:
    added = await client.post(
        API + "/auth/register", json=credentials(email, full_name="Synthetic User")
    )
    assert added.status_code == 202
    login = await client.post(API + "/auth/login", json=credentials(email))
    assert login.status_code == 200
    assert login.json()["role"] == "user" and "password_hash" not in login.json()
    assert "private, no-store" == login.headers["Cache-Control"]
    assert all("HttpOnly" in item for item in login.headers.get_list("Set-Cookie"))


@pytest.mark.integration
async def test_auth_refresh_reuse_revocation_and_csrf(isolated_settings):
    app = create_app(settings(isolated_settings))
    email = f"{uuid4().hex}@example.test"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            headers={"Origin": ORIGIN},
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            headers={"Origin": ORIGIN},
        ) as replay,
    ):
        assert (
            await client.post(
                API + "/auth/register",
                headers={"Origin": "https://foreign.test"},
                json=credentials(email, full_name="Synthetic User"),
            )
        ).status_code == 403
        assert (
            await client.post(
                API + "/auth/register",
                json=credentials(email, full_name="Synthetic User", role="admin"),
            )
        ).status_code == 422
        await register_and_login(client, email.upper())
        again = await client.post(
            API + "/auth/register", json=credentials(email, full_name="Other")
        )
        assert again.status_code == 202
        assert (
            await client.post(API + "/auth/login", json={"email": email, "password": "bad"})
        ).status_code == 401
        initial_refresh = client.cookies["tp_refresh"]
        viewed = await client.get(API + "/auth/me")
        assert viewed.status_code == 200
        user_id = viewed.json()["id"]
        session_id = initial_refresh.split(".")[0]
        async with app.state.sessions() as session:
            user = await session.scalar(select(User).where(User.email == email))
            assert user and user.password_hash.startswith("$argon2id$")
            row = await session.scalar(select(UserSession).where(UserSession.user_id == user.id))
            assert row and initial_refresh.split(".")[1] != row.refresh_hash
        expired = jwt.encode(
            {
                "sub": user_id,
                "sid": session_id,
                "typ": "access",
                "iss": ISSUER,
                "aud": AUDIENCE,
                "iat": datetime.now(UTC) - timedelta(minutes=2),
                "exp": datetime.now(UTC) - timedelta(seconds=1),
            },
            signing_key(settings(isolated_settings)),
            algorithm="HS256",
        )
        assert (
            await replay.get(API + "/auth/me", headers={"Cookie": "tp_access=" + expired})
        ).status_code == 401
        assert (await client.post(API + "/auth/refresh")).status_code == 200
        assert client.cookies["tp_refresh"] != initial_refresh
        assert (
            await replay.post(
                API + "/auth/refresh", headers={"Cookie": "tp_refresh=" + initial_refresh}
            )
        ).status_code == 401
        assert (await client.get(API + "/auth/me")).status_code == 401
        assert (await client.post(API + "/auth/login", json=credentials(email))).status_code == 200
        sid = (await client.get(API + "/auth/sessions")).json()[0]["id"]
        assert (await client.delete(API + "/auth/sessions/" + sid)).status_code == 200
        assert (await client.get(API + "/auth/me")).status_code == 401
        for _ in range(8):
            limited = await client.post(
                API + "/auth/login", json={"email": "invalid@example.test", "password": "wrong"}
            )
        assert limited.status_code == 401
        assert (
            await client.post(
                API + "/auth/login", json={"email": "invalid@example.test", "password": "wrong"}
            )
        ).status_code == 429


@pytest.mark.integration
async def test_account_recovery_and_scoped_deletion(isolated_settings, tmp_path, monkeypatch):
    monkeypatch.setattr("app.accounts.recovery.ROOT", tmp_path)
    app = create_app(settings(isolated_settings, app_env="development", auth_dev_outbox=True))
    email = f"{uuid4().hex}@example.test"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            headers={"Origin": ORIGIN},
        ) as client,
    ):
        await register_and_login(client, email)
        outbox = tmp_path / "account-outbox"
        issued = [json.loads(item.read_text()) for item in outbox.glob("*.json")]
        raw = next(
            item["token"] for item in issued if item["email"] == email and item["kind"] == "verify"
        )
        assert (
            await client.post(API + "/auth/verify-email", json={"token": raw})
        ).status_code == 200
        assert (
            await client.post(API + "/auth/verify-email", json={"token": raw})
        ).status_code == 400
        assert (await client.get(API + "/auth/me")).json()["verified_at"]
        assert (
            await client.post(API + "/auth/forgot-password", json={"email": email})
        ).status_code == 202
        reset = next(
            json.loads(item.read_text())["token"]
            for item in outbox.glob("*.json")
            if json.loads(item.read_text())["kind"] == "reset"
        )
        async with app.state.sessions.begin() as session:
            row = await session.scalar(select(AccountToken).where(AccountToken.kind == "reset"))
            assert row
            row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        assert (
            await client.post(
                API + "/auth/reset-password", json={"token": reset, "password": PASSWORD}
            )
        ).status_code == 400
        assert (
            await client.request("DELETE", API + "/auth/me", json={"current_password": PASSWORD})
        ).status_code == 200
        assert (await client.get(API + "/auth/me")).status_code == 401


@pytest.mark.integration
async def test_assessment_workflow_and_isolation(isolated_settings):
    app = create_app(settings(isolated_settings))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            headers={"Origin": ORIGIN},
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            headers={"Origin": ORIGIN},
        ) as other,
    ):
        async with app.state.sessions.begin() as session:
            tender_id = await synthetic(session)
            private_id = await synthetic(session)
            private = await session.get(Tender, private_id)
            assert private
            private.catalog_visible = False
        await register_and_login(client, f"{uuid4().hex}@example.test")
        await register_and_login(other, f"{uuid4().hex}@example.test")
        profile = {
            "business": {"business_type": "sole_proprietorship", "name": "Synthetic Pump Supplier"},
            "registrations": [
                {"kind": "gst", "status": "available"},
                {"kind": "udyam", "status": "available", "supporting_document": "available"},
            ],
            "financials": {**financial("2500000"), "emd_budget_inr": "30000"},
            "experience": {"relevant_years": "1"},
            "preferences": {"locations": ["Delhi"]},
            "completed": True,
        }
        created = await client.put(API + "/business-profile", json={"version": 0, "data": profile})
        assert created.status_code == 200
        assert (await other.get(API + "/business-profile")).json()["id"] is None
        assert (
            await client.put(API + "/business-profile", json={"version": 0, "data": profile})
        ).status_code == 409

        path = f"{API}/tenders/{tender_id}/eligibility"
        first = (await client.post(path)).json()
        assert first["result"]["overall"] == "requirements_not_met"
        assert any(row["status"] == "exempted" for row in first["result"]["findings"])
        assert (await client.post(path)).json()["id"] == first["id"]
        assert (await other.get(path, params={"assessment_id": first["id"]})).status_code == 404
        assert (
            await other.patch(
                f"{path}/{first['id']}/checklist/{first['result']['checklist'][0]['id']}",
                json={"status": "available"},
            )
        ).status_code == 404
        item = first["result"]["checklist"][0]["id"]
        assert (
            await client.patch(
                f"{path}/{first['id']}/checklist/{item}",
                json={"status": "available", "notes": "Prepared offline."},
            )
        ).status_code == 200
        current = (await client.get(path)).json()["assessment"]
        assert current["result"]["checklist"][0]["status"] == "available"
        assert (await client.put(f"{API}/saved-tenders/{tender_id}")).status_code == 200
        assert (await other.get(API + "/saved-tenders")).json() == []
        assert any(
            r["tender"]["id"] == str(tender_id)
            for r in (await client.get(API + "/recommendations")).json()
        )
        assert (await client.get(API + "/account-dashboard")).status_code == 200

        profile["experience"]["relevant_years"] = "5"
        assert (
            await client.put(API + "/business-profile", json={"version": 1, "data": profile})
        ).status_code == 200
        assert (await client.get(path)).json()["assessment"]["stale"] is True
        second = (await client.post(path)).json()
        assert second["id"] != first["id"] and second["result"]["overall"] == "potentially_eligible"
        assert (await client.get(path, params={"assessment_id": first["id"]})).json()["assessment"][
            "stale"
        ] is True
        for endpoint in (f"/tenders/{private_id}/eligibility", f"/saved-tenders/{private_id}"):
            assert (await client.get(API + endpoint)).status_code == 404
        assert (await client.get(f"{API}/tenders/{private_id}/analysis")).status_code == 404

        async def recommendation():
            return next(
                item
                for item in (await client.get(API + "/recommendations")).json()
                if item["tender"]["id"] == str(tender_id)
            )

        # An incomplete declaration on another account must never inherit the
        # first owner's positive result, even when both have the same location.
        assert (
            await other.put(
                API + "/business-profile",
                json={"version": 0, "data": {"preferences": {"locations": ["Delhi"]}}},
            )
        ).status_code == 200
        incomplete = (await other.post(path)).json()
        assert incomplete["result"]["overall"] == "more_information_required"
        assert incomplete["id"] != second["id"]
        match = await recommendation()
        assert "emd_exemption" in match["review_signals"]
        assert "GST registration certificate" in match["documents"]
        assert match["kind"] == "potentially_eligible"
        async with app.state.sessions.begin() as session:
            document = await session.scalar(
                select(TenderDocument).where(TenderDocument.tender_id == tender_id)
            )
            document.processing_status = "unverified"
        stale = await recommendation()
        assert stale["kind"] == "relevant"
        assert stale["review_signals"] == [] and stale["documents"] == []
        assert (await client.get(path)).json()["status"] == "evidence_unavailable"
        await client.delete(API + "/business-profile")
        assert (await client.get(path)).json()["status"] == "profile_required"
