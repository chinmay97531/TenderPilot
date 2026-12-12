import json
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from test_integration import isolated_settings as isolated_settings
from test_phase8_accounts import API, ORIGIN, register_and_login
from test_tender_assistant import config, fixture

from app.db.models.tender import Tender, TenderCategory, TenderDocument
from app.main import create_app

pytestmark = pytest.mark.integration


async def test_catalog_scopes_publish_only_authorized_sources(isolated_settings):
    cfg = config(isolated_settings, assistant_requests_per_minute=30)
    app = create_app(cfg)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
        ) as owner,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
        ) as other,
    ):
        first, document, version, second = await fixture(app.state.sessions, cfg)
        hidden, hidden_document, _, _ = await fixture(app.state.sessions, cfg)
        async with app.state.sessions.begin() as session:
            category = TenderCategory(name="Synthetic laboratory supplies")
            computers = TenderCategory(name="Personal Computer")
            session.add_all((category, computers))
            await session.flush()
            first_tender = await session.get(Tender, first)
            first_tender.catalog_visible = True
            first_tender.category_id = category.id
            (await session.get(Tender, second)).category_id = computers.id
            (await session.get(TenderDocument, document)).assistant_searchable = True
            second_document = await session.scalar(
                select(TenderDocument).where(TenderDocument.tender_id == second)
            )
            second_document.assistant_searchable = True
            second_id = second_document.id
            (await session.get(TenderDocument, hidden_document)).assistant_searchable = True

        root = API + "/assistant"
        assert (await owner.get(root + "/sources")).status_code == 401
        await register_and_login(owner, f"{uuid4().hex}@example.test")
        await register_and_login(other, f"{uuid4().hex}@example.test")
        assert (await owner.get(root + f"/sources/{hidden}")).status_code == 404
        assert (await owner.put(API + f"/viewed-tenders/{hidden}")).status_code == 404
        assert (await owner.put(API + f"/viewed-tenders/{first}")).status_code == 200
        assert (await owner.put(API + f"/viewed-tenders/{first}")).status_code == 200
        dashboard = (await owner.get(API + "/account-dashboard")).json()
        assert [item["id"] for item in dashboard["recently_viewed"]] == [str(first)]
        assert (await other.get(API + "/account-dashboard")).json()["recently_viewed"] == []
        categories = await owner.get(
            root + "/sources", params={"q": "Synthetic laboratory supplies"}
        )
        assert categories.status_code == 200
        assert [(item["id"], item["category"]) for item in categories.json()] == [
            (str(first), "Synthetic laboratory supplies")
        ]
        sources = (await owner.get(root + f"/sources/{first}")).json()
        assert sources[0]["id"] == str(document)
        assert sources[0]["searchable"] is True

        conversation = await owner.post(root + "/conversations", json={"title": "Compare"})
        assert conversation.status_code == 201
        message_path = root + "/conversations/" + conversation.json()["id"] + "/messages"
        assert (await other.get(message_path)).status_code == 404
        assert (
            await owner.post(
                message_path,
                json={
                    "question": "Compare EMD requirements.",
                    "scope": {"mode": "documents", "document_ids": [str(hidden_document)]},
                },
            )
        ).status_code == 404

        for scope, expected in (
            ({"mode": "current", "tender_ids": [str(first)]}, {str(first)}),
            (
                {"mode": "tenders", "tender_ids": [str(first), str(second)]},
                {str(first), str(second)},
            ),
            ({"mode": "documents", "document_ids": [str(second_id)]}, {str(second)}),
            ({"mode": "all"}, {str(first), str(second)}),
        ):
            answer = await owner.post(
                message_path, json={"question": "Compare the EMD requirements.", "scope": scope}
            )
            assert answer.status_code == 200
            assert "event: answer" in answer.text, answer.text
            data = answer.text.split("event: answer\ndata: ", 1)[1].split("\n", 1)[0]
            citations = json.loads(data)["answer"]["citations"]
            assert {cite["tender_id"] for cite in citations} == expected
            assert all(cite["tender_reference"] and cite["version_number"] for cite in citations)
            assert all(cite["tender_id"] != str(hidden) for cite in citations)

        async def catalog_ids(question: str) -> set[str]:
            matched = await owner.post(
                message_path, json={"question": question, "scope": {"mode": "all"}}
            )
            result = json.loads(matched.text.split("event: answer\ndata: ", 1)[1].split("\n", 1)[0])
            answer = result["answer"]
            assert answer["status"] == "answered", answer
            assert answer["answer"].startswith("These public catalog records"), answer
            return {item["id"] for item in answer["opportunities"]}

        found = await catalog_ids("Find tenders for water pump")
        assert str(first) in found
        assert str(hidden) not in found
        assert str(first) in await catalog_ids("Tell me tenders related to water pump")
        supplies = await catalog_ids("Tell me tenders related to laboratory supplies")
        assert str(first) in supplies
        assert str(second) not in supplies
        assert str(first) in await catalog_ids("Tell me tenders related to furniture or water pump")
        computer_ids = await catalog_ids("Tell me tenders related to Personal Computers")
        assert computer_ids == {str(second)}

        preview = root + f"/sources/{first}/{document}/{version}"
        assert (await owner.get(preview)).json()["items"][0]["page_number"] == 1
        async with app.state.sessions.begin() as session:
            (await session.get(TenderDocument, document)).assistant_searchable = False
        assert (await owner.get(preview)).status_code == 404
        history = (await owner.get(message_path)).json()
        assert all(
            citation["document_id"] != str(document)
            for message in history
            for citation in message["answer"]["citations"]
        )
