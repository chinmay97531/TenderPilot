import json
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings
from test_phase8_accounts import ORIGIN, register_and_login
from test_tender_assistant import PREVIEW, config, fixture

from app.accounts.profile import ProfileData
from app.db.models.account import User
from app.db.models.tender import TenderCorrigendum
from app.db.session import create_database_engine
from app.eligibility.engine import apply_rule
from app.eligibility.phase9_evaluation import ON
from app.eligibility.rules import Expression
from app.main import create_app
from app.modules.evaluate_phase9 import evaluate


def test_phase9_matrix_and_no_unverified_positives():
    counts = evaluate()
    assert counts["scenarios"] >= 50
    assert counts["overall"] == counts["scenarios"]
    assert counts["rules"] == counts["matched_rules"]
    assert counts["false_positive"] == 0
    assert counts["abstentions"] == counts["matched_abstentions"]
    assert counts["sources"] == counts["valid_sources"]
    with pytest.raises(ValueError):
        Expression(op="between", field="net_worth", value=["50", "10"], unit="lakh")
    with pytest.raises(ValueError):
        Expression(op="gte", field="government_contracts", value="1", unit="crore")
    assert (
        apply_rule(
            Expression(op="gte", field="turnover_minimum", years=[2024], value="20", unit="lakh"),
            ProfileData(),
            ON,
        ).state
        == "unknown"
    )


def draft(ident, source, *, threshold="55"):
    return {
        "id": ident,
        "state": "verified",
        "title": "Annual turnover",
        "sources": [{"chunk_id": str(source["chunk_id"]), "passage": source["passage"]}],
        "rule": {
            "title": "Annual turnover",
            "classification": "mandatory",
            "category": "financial",
            "expression": {
                "op": "gte",
                "field": "turnover_minimum",
                "years": [2024],
                "value": threshold,
                "unit": "lakh",
            },
        },
    }


def declaration(version, amount):
    return {
        "version": version,
        "data": {
            "business": {"registration_stage": "planning"},
            "financials": {"turnover": [{"start_year": 2024, "turnover_inr": amount}]},
        },
    }


@pytest.mark.integration
async def test_operator_review_private_assessment_and_assistant(isolated_settings):
    cfg = config(isolated_settings)
    app = create_app(cfg)
    engine = create_database_engine(cfg)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        tender, _, version, unrelated = await fixture(sessions, cfg)
        path = f"/api/v1/development/tenders/{tender}/eligibility"
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 54821))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1", headers={"Origin": ORIGIN}
            ) as admin,
            httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1", headers={"Origin": ORIGIN}
            ) as bidder,
        ):
            mail = f"{uuid4().hex}@example.test"
            await register_and_login(admin, mail)
            await register_and_login(bidder, f"{uuid4().hex}@example.test")
            assert (await bidder.get(path)).status_code == 401
            admin.headers["Authorization"] = bidder.headers["Authorization"] = PREVIEW
            assert (await bidder.get(path.replace("/development", ""))).status_code == 404
            assert (await bidder.post(path + "/requirements/extract", json={})).status_code == 403
            async with sessions.begin() as session:
                reviewer = await session.scalar(select(User).where(User.email == mail))
                reviewer.role = "admin"
            assert (
                await bidder.put("/api/v1/business-profile", json=declaration(0, "5000000"))
            ).status_code == 200
            extracted = await admin.post(
                path + "/requirements/extract",
                json={"query": "What minimum annual turnover applies?"},
            )
            assert extracted.status_code == 201, extracted.text
            report = extracted.json()["review"]
            items = report["contents"]["items"]
            assert report["stage"] == "extracted" and items
            assert all(
                item["state"] == "evidence_validated" and item["rule"] is None for item in items
            )
            assert (await bidder.post(path)).status_code == 409

            turnover = next(item for item in items if "55 lakh" in item["sources"][0]["passage"])
            references = draft(turnover["id"], turnover["sources"][0])
            entries = [references]
            for item in items:
                if item["id"] != turnover["id"]:
                    entries.append(
                        {
                            "id": item["id"],
                            "title": item["title"],
                            "state": "rejected",
                            "sources": [
                                {
                                    "chunk_id": item["sources"][0]["chunk_id"],
                                    "passage": item["sources"][0]["passage"],
                                }
                            ],
                        }
                    )
            bad = draft(
                turnover["id"], {**turnover["sources"][0], "passage": "Fabricated floor at INR 12."}
            )
            assert (
                await admin.post(
                    path + "/requirements/review", json={"based_on": report["id"], "items": [bad]}
                )
            ).status_code == 422
            wrong = path.replace(str(tender), str(unrelated))
            assert (
                await admin.post(wrong + "/requirements/review", json={"items": [references]})
            ).status_code == 422
            rejected = await bidder.post(
                path + "/requirements/review", json={"based_on": report["id"], "items": entries}
            )
            assert rejected.status_code == 403
            approved = await admin.post(
                path + "/requirements/review",
                json={"based_on": report["id"], "complete": True, "items": entries},
            )
            assert approved.status_code == 201, approved.text
            assert approved.json()["review"]["coverage"]["complete"]

            assessment = (await bidder.post(path)).json()
            assert assessment["snapshot"]["first_time_bidder"]
            finding = assessment["snapshot"]["result"]["findings"][0]
            assert finding["status"] == "not_satisfied"
            assert finding["action_category"] == "mandatory_requirement"
            assert finding["evidence"][0]["url"].endswith(f"/{version}?page=2")
            assert (await bidder.post(path)).json()["id"] == assessment["id"]
            assert (
                await admin.get(path + "/history", params={"assessment_id": assessment["id"]})
            ).status_code == 404
            assert (
                await bidder.put("/api/v1/business-profile", json=declaration(1, "5500000"))
            ).status_code == 200
            assert (await bidder.get(path)).json()["assessment"]["stale"]
            rerun = (await bidder.post(path)).json()
            assert rerun["id"] != assessment["id"]
            assert rerun["snapshot"]["result"]["overall"] == "potentially_eligible"

            assistant = path.replace("/eligibility", "/assistant")
            created = await bidder.post(assistant + "/conversations", json={})
            chat_id = created.json()["id"]
            stream = await bidder.post(
                assistant + f"/conversations/{chat_id}/messages",
                json={"question": "Explain my eligibility assessment"},
            )
            assert stream.status_code == 200
            final = json.loads(stream.text.split("event: answer\ndata: ", 1)[1].splitlines()[0])
            assert final["answer"]["assessment_status"] == "potentially_eligible"
            assert "5500000" not in stream.text

            async with sessions.begin() as session:
                session.add(
                    TenderCorrigendum(
                        tender_id=tender,
                        external_id="synthetic-amendment",
                        title="Unindexed amendment",
                        url="https://example.test/uncaptured-amendment",
                    )
                )
            assert (await bidder.get(path)).json()["assessment"]["stale"]
            assert (await bidder.post(path)).status_code == 409
            refreshed = await admin.post(
                path + "/requirements/review",
                json={
                    "based_on": approved.json()["review"]["id"],
                    "complete": True,
                    "items": [references],
                },
            )
            assert refreshed.status_code == 201
            assert not refreshed.json()["review"]["coverage"]["complete"]
            assert (await bidder.post(path)).json()["snapshot"]["result"][
                "overall"
            ] == "manual_review_required"
            assert len((await admin.get(path + "/requirements/history")).json()) == 3
    finally:
        await engine.dispose()
