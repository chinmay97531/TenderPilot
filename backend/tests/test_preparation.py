import asyncio
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from phase8_fixtures import synthetic
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings
from test_phase8_accounts import ORIGIN, register_and_login
from test_retrieval import page, version_for
from test_tender_assistant import PREVIEW, config

from app.db.models.account import User
from app.db.models.retrieval import DocumentChunk
from app.db.models.tender import Tender, TenderCorrigendum, TenderDocument
from app.db.session import create_database_engine
from app.eligibility.private_review import ReviewInput, save_review
from app.main import create_app
from app.modules.evaluate_preparation import evaluate
from app.modules.evaluate_preparation import synthetic as scenario_rows
from app.preparation.engine import financial_summary, reconcile
from app.preparation.evaluation import funds_for, plan_for, task_for
from app.preparation.spec import validate_dependencies
from app.repositories.tenders import IST
from app.retrieval.jobs import enqueue, process_index

TURNOVER = (
    "Minimum annual turnover is INR 55 lakh in FY 2024–25. "
    "Provide the audited financial statement for that year."
)
EMD = "The refundable earnest money deposit is INR 84,500, payable before bid submission."
SEQUENCE = "Verify the turnover requirement before preparing the earnest money deposit."
WAIVER = "MSMEs are exempt from the earnest money deposit if they provide current Udyam proof."
AMEND = "The refundable earnest money deposit is now INR 85,000, payable before bid submission."


def test_readiness_matrix():
    rows = scenario_rows()
    result = evaluate(rows)
    assert result["scenarios"] >= 40
    assert result["matched"] == len(rows), result
    assert result["false_positive_readiness"] == 0


def test_finance_deduplicates_and_keeps_stages_separate():
    result = financial_summary(
        plan_for(
            obligations=[
                funds_for(),
                funds_for(),
                funds_for(kind="fee", name="Fee", treatment="expense", amount_inr=Decimal("15.99")),
                funds_for(name="Post award", stage="after_award", amount_inr=Decimal("9000")),
                funds_for(name="Conditional", stage="conditional", amount_inr=Decimal("99")),
                funds_for(name="Waived", exempt=True, amount_inr=Decimal("800")),
                funds_for(name="Unknown", amount_inr=None),
            ]
        )
    )
    assert result.upfront_expenses_inr == Decimal("15.99")
    assert result.upfront_refundable_inr == Decimal("2500.25")
    assert result.unknown == result.conditional == 1


def test_reconciliation_and_dependency_validation():
    with pytest.raises(ValueError, match="cycle"):
        validate_dependencies({"a": ["b"], "b": ["a"]})
    prior = plan_for(
        tasks=[
            task_for("same", material="one", state="prepared", notes="Retain"),
            task_for("changed", material="old", state="prepared", notes="Check amendment"),
            task_for("old", material="old", state="prepared", notes="Keep history"),
        ]
    )
    new = plan_for(
        tasks=[
            task_for("same", material="one"),
            task_for("changed", material="new"),
            task_for("added"),
        ]
    )
    updated = reconcile(prior, new)
    same, changed, added, removed = updated.tasks
    assert (same.state, same.notes, same.change) == ("prepared", "Retain", "unchanged")
    assert (changed.state, changed.notes, changed.change) == (
        "needs_verification",
        "Check amendment",
        "modified",
    )
    assert added.change == "added"
    assert (removed.change, removed.notes) == ("superseded", "Keep history")


def profile_payload(version=0):
    return {
        "version": version,
        "data": {
            "business": {"registration_stage": "planning"},
            "financials": {
                "turnover": [{"start_year": 2024, "turnover_inr": "5500000"}],
                "emd_budget_inr": "90000",
            },
        },
    }


async def prepare_source(sessions, cfg):
    async with sessions.begin() as session:
        tender_id = await synthetic(session)
        tender = await session.get(Tender, tender_id)
        assert tender is not None and tender.closes_at
        tender.catalog_visible = False
        deadline = (tender.closes_at - timedelta(days=7)).astimezone(IST)
        date_clause = "Clarifications are due " + deadline.strftime("%d %b %Y at %H:%M IST") + "."
        document_id = await session.scalar(
            select(TenderDocument.id).where(TenderDocument.tender_id == tender.id)
        )
        version = await version_for(
            session,
            document_id,
            [
                page(1, "TURNOVER\n\n" + TURNOVER),
                page(2, "EMD\n\n" + EMD),
                page(3, "SEQUENCE\n\n" + SEQUENCE),
                page(4, "WAIVER\n\n" + WAIVER),
                page(5, "DATE_CLAUSE\n\n" + date_clause),
            ],
        )
        await enqueue(session, version, cfg)
    while await process_index(sessions, cfg):
        pass
    async with sessions() as session:
        chunks = await session.scalars(
            select(DocumentChunk).where(DocumentChunk.version_id == version)
        )
        indexed = [(chunk.id, chunk.content) for chunk in chunks]
    refs = {
        key: {
            "chunk_id": str(next(ident for ident, text in indexed if sentence in text)),
            "passage": sentence,
        }
        for key, sentence in (
            ("turnover", TURNOVER),
            ("emd", EMD),
            ("sequence", SEQUENCE),
            ("waiver", WAIVER),
            ("clarification", date_clause),
        )
    }
    return tender_id, version, refs, deadline


def reviewed(refs, deadline, *, emd="84500", include_date=True):
    result = [
        {
            "id": "turnover",
            "title": "Annual turnover",
            "state": "verified",
            "sources": [refs["turnover"]],
            "rule": {
                "title": "Annual turnover",
                "category": "financial",
                "classification": "mandatory",
                "expression": {
                    "op": "gte",
                    "field": "turnover_minimum",
                    "years": [2024],
                    "value": "55",
                    "unit": "lakh",
                },
            },
            "preparation": {
                "documents": [{"name": "Audited financial statement", "financial_year": 2024}],
            },
        },
        {
            "id": "security",
            "title": "Earnest money deposit",
            "state": "verified",
            "sources": [refs.get("amendment", refs["emd"]), refs["sequence"]],
            "exemption_sources": [refs["waiver"]],
            "rule": {
                "title": "Earnest money deposit",
                "category": "financial",
                "classification": "mandatory",
                "expression": {"op": "gte", "field": "emd_budget", "value": emd, "unit": "INR"},
                "exemption": {
                    "op": "all_of",
                    "children": [
                        {"op": "exists", "field": "udyam"},
                        {"op": "exists", "field": "udyam_proof"},
                    ],
                },
                "exemption_label": "Udyam-backed EMD exemption",
            },
            "preparation": {
                "category": "emd",
                "dependencies": ["turnover"],
                "financial": [
                    {
                        "name": "Earnest money deposit",
                        "kind": "emd",
                        "stage": "before_submission",
                        "treatment": "refundable_deposit",
                        "amount_inr": emd,
                        "waived_by_requirement_exemption": True,
                    }
                ],
            },
        },
    ]
    if include_date:
        result.append(
            {
                "id": "clarification",
                "title": "Clarification deadline",
                "state": "verified",
                "sources": [refs["clarification"]],
                "rule": {
                    "title": "Clarification deadline",
                    "category": "review",
                    "classification": "optional",
                    "expression": {"op": "manual"},
                },
                "preparation": {
                    "category": "submission",
                    "milestones": [
                        {
                            "name": "Last time for clarifications",
                            "kind": "clarification",
                            "at": deadline.isoformat(),
                        }
                    ],
                },
            }
        )
    return result


async def add_amendment(sessions, cfg, tender_id: UUID):
    async with sessions.begin() as session:
        tender = await session.get(Tender, tender_id)
        assert tender is not None and tender.closes_at is not None
        tender.closes_at += timedelta(days=3)
        url = "https://example.test/synthetic-prep-corrigendum"
        session.add(
            TenderCorrigendum(
                tender_id=tender_id,
                external_id="prep-amendment",
                title="Security correction",
                url=url,
            )
        )
        document = TenderDocument(
            tender_id=tender_id,
            title="Synthetic preparation corrigendum",
            url=url,
            document_type="corrigendum",
        )
        session.add(document)
        await session.flush()
        version = await version_for(session, document.id, [page(1, AMEND)])
        await enqueue(session, version, cfg)
    while await process_index(sessions, cfg):
        pass
    async with sessions() as session:
        chunk = await session.scalar(
            select(DocumentChunk.id).where(DocumentChunk.version_id == version)
        )
    return {"chunk_id": str(chunk), "passage": AMEND}


@pytest.mark.integration
async def test_preparation_end_to_end(isolated_settings):
    cfg = config(isolated_settings)
    app = create_app(cfg)
    engine = create_database_engine(cfg)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 55110))
    email = f"{uuid4().hex}@example.test"
    try:
        tender, version, refs, clarification = await prepare_source(sessions, cfg)
        scope = f"/api/v1/development/tenders/{tender}"
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1", headers={"Origin": ORIGIN}
            ) as owner,
            httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1", headers={"Origin": ORIGIN}
            ) as stranger,
        ):
            await register_and_login(owner, email)
            await register_and_login(stranger, f"{uuid4().hex}@example.test")
            assert (await owner.get(scope + "/preparation")).status_code == 401
            owner.headers["Authorization"] = stranger.headers["Authorization"] = PREVIEW
            assert not (await owner.get(scope + "/preparation")).json()["has_profile"]
            for client in (owner, stranger):
                assert (
                    await client.put("/api/v1/business-profile", json=profile_payload())
                ).status_code == 200
            async with sessions.begin() as session:
                user = await session.scalar(select(User).where(User.email == email))
                assert user is not None
                user.role = "admin"
            root = scope + "/preparation"
            assert (await owner.post(root)).status_code == 409
            review_endpoint = scope + "/eligibility/requirements/review"
            items = reviewed(refs, clarification)
            invalid = reviewed(refs, clarification)
            invalid[0]["preparation"]["dependencies"] = ["security"]
            assert (
                await owner.post(review_endpoint, json={"complete": True, "items": invalid})
            ).status_code == 422
            first = await owner.post(review_endpoint, json={"complete": True, "items": items})
            assert first.status_code == 201, first.text
            assessment = await owner.post(scope + "/eligibility")
            assert assessment.json()["snapshot"]["result"]["overall"] == "potentially_eligible"
            a, b = await asyncio.gather(owner.post(root), owner.post(root))
            assert {a.status_code, b.status_code} == {200, 201}
            view = a.json()
            assert view["id"] == b.json()["id"]
            assert view["assessment_id"] == assessment.json()["id"]
            assert view["revision"] == 1 and version in {
                UUID(v) for v in view["plan"]["source_versions"]
            }
            assert view["finance"]["upfront_refundable_inr"] == "84500"
            assert view["finance"]["upfront_expenses_inr"] == "0"
            assert {row["kind"] for row in view["plan"]["milestones"]} == {
                "clarification",
                "submission",
            }
            endpoint = root + "/" + view["id"]
            assert (await stranger.get(endpoint)).status_code == 404
            assert (await stranger.get(endpoint + "/report")).status_code == 404
            assert (
                await stranger.patch(endpoint, json={"operation": "archive", "version": 1})
            ).status_code == 404
            assert (await stranger.get("/api/v1/development/preparation")).json() == []

            async def change(**data):
                nonlocal view
                response = await owner.patch(endpoint, json={"version": view["version"], **data})
                assert response.status_code == 200, response.text
                view = response.json()

            assert (
                await owner.patch(
                    endpoint,
                    json={
                        "operation": "task",
                        "version": 1,
                        "task_id": "rule-turnover",
                        "status": "not_applicable",
                    },
                )
            ).status_code == 422
            await change(
                operation="task",
                task_id="rule-turnover",
                status="prepared",
                notes="Saved owner note",
            )
            assert view["readiness"]["status"] == "verification_required"
            assert (
                await owner.patch(endpoint, json={"operation": "archive", "version": 1})
            ).status_code == 409
            proof = view["plan"]["documents"][0]
            await change(
                operation="document",
                document_id=proof["id"],
                availability="available",
                status="prepared",
                self_checked=True,
                notes="Reviewed June copy",
            )
            await change(operation="task", task_id="rule-security", status="prepared")
            assert view["readiness"]["status"] == "checklist_completed"
            await change(operation="estimate", working_capital_inr="34050.25")
            await change(
                operation="reminder",
                title="Cross-check the bid",
                at=(datetime.now(UTC) + timedelta(days=1)).isoformat(),
            )
            assert view["finance"]["working_capital_inr"] == "34050.25"
            assert any(not item["official"] for item in view["plan"]["milestones"])
            report = await owner.get(endpoint + "/report")
            assert "attachment" in report.headers["Content-Disposition"]
            assert report.json()["workspace"]["assessment_id"] == assessment.json()["id"]

            conversation = await owner.post(scope + "/assistant/conversations", json={})
            chat_id = conversation.json()["id"]
            stream = await owner.post(
                scope + f"/assistant/conversations/{chat_id}/messages",
                json={"question": "Explain my bid preparation workspace"},
            )
            final = json.loads(stream.text.split("event: answer\ndata: ", 1)[1].splitlines()[0])
            assert final["answer"]["preparation_status"] == "checklist_completed"
            assert "Saved owner note" not in stream.text

            published = f"/api/v1/tenders/{tender}/preparation"
            assert (await owner.get(published)).status_code == 404
            async with sessions.begin() as session:
                (await session.get(Tender, tender)).catalog_visible = True
                for document in await session.scalars(
                    select(TenderDocument).where(TenderDocument.tender_id == tender)
                ):
                    document.assistant_searchable = True
            assert (await owner.get(published + "/eligibility")).json()["review"][
                "stage"
            ] == "reviewed"
            assert (await owner.post(published)).json()["id"] == view["id"]
            assert (await owner.get(published + "/" + view["id"] + "/report")).status_code == 200
            assert (await stranger.get(published + "/" + view["id"] + "/report")).status_code == 404

            refs["amendment"] = await add_amendment(sessions, cfg, tender)
            assert (await owner.get(published)).status_code == 404
            async with sessions.begin() as session:
                (await session.get(Tender, tender)).catalog_visible = False
            current = (await owner.get(endpoint)).json()
            assert (
                current["stale"]
                and current["readiness"]["status"] == "eligibility_reassessment_required"
            )
            assert current["current_deadline"] != current["plan"]["deadline"]
            assert (
                await owner.patch(
                    endpoint, json={"operation": "reconcile", "version": view["version"]}
                )
            ).status_code == 409
            corrected = await owner.post(
                review_endpoint,
                json={
                    "based_on": first.json()["review"]["id"],
                    "complete": True,
                    "items": reviewed(refs, clarification, emd="85000", include_date=False),
                },
            )
            assert corrected.status_code == 201, corrected.text
            assert (await owner.post(scope + "/eligibility")).status_code == 200
            await change(operation="reconcile")
            assert not view["stale"] and view["revision"] == 2
            assert view["finance"]["upfront_refundable_inr"] == "85000"
            turnover, security, removed = view["tasks"]
            assert (turnover["notes"], turnover["status"]) == (
                "Saved owner note",
                "needs_verification",
            )
            assert security["change"] == "modified" and removed["change"] == "superseded"
            prior = (await owner.get(endpoint + "/history")).json()[0]
            snapshot = (
                await owner.get(endpoint + "/history", params={"version": prior["version"]})
            ).json()
            assert snapshot["plan"]["tasks"][0]["notes"] == "Saved owner note"
            await change(operation="archive")
            assert view["archived_at"]
            assert (
                await owner.delete(endpoint, params={"version": view["version"]})
            ).status_code == 204
            assert (await owner.get(endpoint + "/report")).status_code == 404
    finally:
        await engine.dispose()


async def save_seed_review(sessions, tender_id, reviewer_id, refs, clarification):
    async with sessions.begin() as session:
        tender = await session.get(Tender, tender_id)
        assert tender is not None
        await save_review(
            session,
            tender,
            reviewer_id,
            ReviewInput.model_validate({"complete": True, "items": reviewed(refs, clarification)}),
        )
