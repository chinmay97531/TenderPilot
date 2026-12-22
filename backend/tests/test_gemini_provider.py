import json
import os
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings
from test_retrieval import page, synthetic, version_for

from app.ai.gemini import gemini_model
from app.ai.gemini_quota import (
    GeminiQuotaTransport,
    clear_operator_embed_pause,
    operator_embed_pause_key,
    set_operator_embed_pause,
)
from app.assistant.agent import run
from app.assistant.evidence import EvidenceScope
from app.core.config import GEMINI_EMBEDDING_MODEL, GEMINI_GENERATION_MODEL, Settings
from app.db.models.retrieval import ChunkEmbedding
from app.db.models.tender import Tender, TenderDocument
from app.db.session import create_database_engine
from app.eligibility.gemini_extraction import extract_proposals
from app.eligibility.private_review import resolve_sources
from app.retrieval.jobs import enqueue, process_index
from app.retrieval.provider import EmbeddingError, GeminiEmbeddings, embedding_provider, profile
from app.retrieval.search import SearchInput, retrieve

EMD = "The earnest money deposit (EMD) is INR 20,000 and must be paid with the bid."


def test_defaults_opt_in_and_precedence(tmp_path, monkeypatch):
    config_file = tmp_path / ".env"
    config_file.write_text("RAG_DIMENSIONS=512\nGEMINI_API_KEY=fixture-file-secret\n")
    cfg = Settings(_env_file=config_file)
    assert cfg.rag_dimensions == 512
    assert not cfg.embedding_available and not cfg.assistant_available
    assert "fixture-file-secret" not in repr(cfg)
    monkeypatch.setenv("RAG_DIMENSIONS", "1024")
    assert Settings(_env_file=config_file).rag_dimensions == 1024
    assert Settings(_env_file=config_file, rag_dimensions=768).rag_dimensions == 768
    monkeypatch.delenv("RAG_DIMENSIONS")
    assert Settings(_env_file=None).rag_dimensions == 768
    offline = Settings(_env_file=None, rag_provider="mock", assistant_provider="mock")
    assert offline.rag_dimensions == 256 and offline.embedding_available
    assert offline.assistant_available and offline.rag_model == "mock-v1"
    with pytest.raises(EmbeddingError, match="external_queries_disabled"):
        embedding_provider(cfg, "search")
    no_key = Settings(_env_file=None, rag_enabled=True, rag_allow_external_private=True)
    assert not no_key.embedding_available
    with pytest.raises(EmbeddingError, match="external_embedding_disabled"):
        GeminiEmbeddings(no_key)
    assert profile(cfg) != profile(cfg.model_copy(update={"rag_provider": "mock"}))
    assert profile(cfg) != profile(cfg.model_copy(update={"rag_dimensions": 768}))


@pytest.mark.parametrize(
    "status,code", [(429, "embedding_rate_limit"), (403, "embedding_rejected")]
)
async def test_sanitized_gemini_failure(status, code):
    calls = 0

    def fail(request):
        nonlocal calls
        calls += 1
        assert request.headers["x-goog-api-key"] == "fixture-key"
        assert request.url.query == b""
        return httpx.Response(status, json={"error": {"message": "fixture-key private payload"}})

    cfg = Settings(
        _env_file=None, gemini_api_key=SecretStr("fixture-key"), rag_allow_external_private=True
    )
    client = GeminiEmbeddings(cfg, httpx.MockTransport(fail))
    started = datetime.now(UTC)
    with pytest.raises(EmbeddingError, match=f"^{code}$") as exc:
        await client.one("Synthetic question")
    assert calls == 1
    if status == 429:
        pause = timedelta(seconds=cfg.gemini_quota_pause_seconds)
        assert exc.value.retryable
        assert started + pause <= exc.value.not_before <= datetime.now(UTC) + pause
    else:
        assert not exc.value.retryable
        assert exc.value.not_before is None


async def test_gemini_embedding_dimensions_modes_and_timeout():
    tasks = []

    def respond(request):
        data = json.loads(request.content)["requests"]
        assert request.url.path.endswith(f"/{GEMINI_EMBEDDING_MODEL}:batchEmbedContents")
        tasks.extend(item["taskType"] for item in data)
        assert all(item["outputDimensionality"] == 3 for item in data)
        return httpx.Response(200, json={"embeddings": [{"values": [3, 4, 0]} for _ in data]})

    cfg = Settings(
        _env_file=None,
        gemini_api_key=SecretStr("fixture-key"),
        rag_allow_external_private=True,
        rag_dimensions=3,
        rag_request_retries=0,
    )
    client = GeminiEmbeddings(cfg, httpx.MockTransport(respond))
    assert await client.batch(["One", "Two"]) == [[0.6, 0.8, 0.0]] * 2
    assert await client.one("Question") == [0.6, 0.8, 0.0]
    assert tasks == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]

    def time_out(request):
        raise httpx.ReadTimeout("fixture-key", request=request)

    with pytest.raises(EmbeddingError, match="^embedding_transport$"):
        await GeminiEmbeddings(cfg, httpx.MockTransport(time_out)).one("Question")
    with pytest.raises(EmbeddingError, match="^invalid_embeddings$"):
        await GeminiEmbeddings(
            cfg, httpx.MockTransport(lambda _: httpx.Response(200, json={"embeddings": []}))
        ).one("Question")


@pytest.mark.asyncio
async def test_operator_embed_pause_blocks_upstream_without_network(monkeypatch):
    from unittest.mock import AsyncMock

    calls = 0

    def respond(_):
        nonlocal calls
        calls += 1
        return httpx.Response(200)

    key = SecretStr(uuid4().hex)
    pause_key = operator_embed_pause_key(key)
    store: dict[str, str] = {}

    cache = AsyncMock()
    cache.exists = AsyncMock(side_effect=lambda name: name in store)
    cache.set = AsyncMock(side_effect=lambda name, value, ex=None: store.__setitem__(name, value))
    cache.delete = AsyncMock(side_effect=lambda name: 1 if store.pop(name, None) is not None else 0)
    cache.aclose = AsyncMock()
    cache.eval = AsyncMock(return_value=2)
    cache.ttl = AsyncMock(return_value=0)

    monkeypatch.setattr("app.ai.gemini_quota.create_cache", lambda _settings: cache)
    monkeypatch.setattr(
        "app.ai.gemini_quota.AsyncHTTPTransport", lambda **_: httpx.MockTransport(respond)
    )
    cfg = Settings(
        _env_file=None,
        gemini_api_key=key,
        gemini_requests_per_minute=10,
        rag_allow_external_private=True,
    )
    url = "https://generativelanguage.googleapis.com/v1beta/models/synthetic:embedContent"
    await set_operator_embed_pause(cache, key)
    assert pause_key in store
    async with httpx.AsyncClient(transport=GeminiQuotaTransport(cfg)) as client:
        result = await client.post(url)
        assert result.status_code == 429
        assert result.headers["X-TenderPilot-Limit"] == "operator"
        assert "operator" in result.json()["error"]["message"].lower()
    assert calls == 0
    await clear_operator_embed_pause(cache, key)
    async with httpx.AsyncClient(transport=GeminiQuotaTransport(cfg)) as client:
        assert (await client.post(url)).status_code == 200
    assert calls == 1


@pytest.mark.integration
async def test_gemini_quota_is_shared_and_stops_upstream_calls(isolated_settings, monkeypatch):
    calls = 0
    status = 200
    # Both clients must reserve against the same minute, even at a clock boundary.
    monkeypatch.setattr("app.ai.gemini_quota.time", lambda: 120)

    def respond(_):
        nonlocal calls
        calls += 1
        return httpx.Response(status)

    monkeypatch.setattr(
        "app.ai.gemini_quota.AsyncHTTPTransport", lambda **_: httpx.MockTransport(respond)
    )
    cfg = isolated_settings.model_copy(
        update={
            "gemini_api_key": SecretStr(uuid4().hex),
            "gemini_requests_per_minute": 1,
        }
    )
    url = "https://generativelanguage.googleapis.com/v1beta/models/synthetic:generateContent"
    async with httpx.AsyncClient(transport=GeminiQuotaTransport(cfg)) as client:
        assert (await client.post(url)).status_code == 200
    async with httpx.AsyncClient(transport=GeminiQuotaTransport(cfg)) as client:
        result = await client.post(url)
        assert result.status_code == 429
        assert result.headers["X-TenderPilot-Limit"] == "minute"
    assert calls == 1
    status = 429
    cfg = cfg.model_copy(update={"gemini_api_key": SecretStr(uuid4().hex)})
    async with httpx.AsyncClient(transport=GeminiQuotaTransport(cfg)) as client:
        upstream = await client.post(url)
        assert upstream.status_code == 429
        assert "X-TenderPilot-Limit" not in upstream.headers
        assert int(upstream.headers["Retry-After"]) == cfg.gemini_quota_pause_seconds
    async with httpx.AsyncClient(transport=GeminiQuotaTransport(cfg)) as client:
        result = await client.post(url)
        assert result.status_code == 429
        assert result.headers["X-TenderPilot-Limit"] == "quota"
        assert 0 < int(result.headers["Retry-After"]) <= cfg.gemini_quota_pause_seconds
    assert calls == 2


class SmokeBudget(httpx.AsyncBaseTransport):
    def __init__(self, real: httpx.AsyncHTTPTransport, *, prior_requests=0, prior_tokens=0):
        self.real = real
        self.prior_requests = prior_requests
        self.prior_tokens = prior_tokens
        self.requests = 0
        self.reserved_input = 0
        self.reported_input = 0
        self.reported_output = 0
        self.stopped = False
        self.statuses: list[int] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.url.scheme == "https" and request.method == "POST"
        assert request.url.path.rsplit("/", 1)[-1] in {
            f"{GEMINI_EMBEDDING_MODEL}:batchEmbedContents",
            f"{GEMINI_GENERATION_MODEL}:generateContent",
        }
        estimate = len(await request.aread()) // 2 + 1
        if (
            self.stopped
            or self.prior_requests + self.requests >= 20
            or self.prior_tokens + self.reserved_input + estimate > 20_000
        ):
            raise httpx.TransportError("Synthetic Gemini smoke budget stopped")
        self.requests += 1
        self.reserved_input += estimate
        response = await self.real.handle_async_request(request)
        try:
            await response.aread()
        finally:
            await response.aclose()
        self.statuses.append(response.status_code)
        if response.status_code >= 400:
            self.stopped = True
            # Print only non-sensitive response fields, including after an exception.
            return response
        usage = response.json().get("usageMetadata", {})
        self.reported_input += usage.get("promptTokenCount", 0)
        self.reported_output += usage.get("candidatesTokenCount", 0)
        if self.reported_input >= 20_000:
            self.stopped = True
        return response


async def validate_provider(cfg, transport, *, remaining_only=False, extraction_only=False):
    client = GeminiEmbeddings(cfg, transport)
    engine = create_database_engine(cfg)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as session:
            tender = await synthetic(session)
            row = await session.get(Tender, tender)
            assert row is not None
            row.catalog_visible = False
            document = await session.scalar(
                select(TenderDocument.id).where(TenderDocument.tender_id == tender)
            )
            version = await version_for(
                session,
                document,
                [
                    page(1, "Earnest money deposit\n\n" + EMD),
                    page(2, "Delivery schedule\n\nPumps must be delivered within 30 days."),
                ],
            )
            await enqueue(session, version, cfg, force=True)
        started = monotonic()
        assert await process_index(sessions, cfg, client)
        index_ms = round(1000 * (monotonic() - started), 2)
        query = "What is the required earnest money deposit?"
        metrics = {}
        async with sessions() as session:
            vectors = (
                await session.scalars(
                    select(ChunkEmbedding).where(ChunkEmbedding.profile == profile(cfg))
                )
            ).all()
            assert vectors and {row.dimensions for row in vectors} == {768}
            for mode in () if remaining_only else ("keyword", "semantic", "hybrid"):
                started = monotonic()
                hits = await retrieve(
                    session, cfg, tender, SearchInput(query=query, mode=mode), client
                )
                rank = next((i for i, hit in enumerate(hits[:5], 1) if EMD in hit.content), 0)
                assert rank and all(
                    hit.version_id == version and hit.tender_id == tender for hit in hits
                )
                metrics[mode] = {
                    "recall_5": int(rank > 0),
                    "mrr_5": 1 / rank,
                    "latency_ms": round(1000 * (monotonic() - started), 2),
                }
        # Generation uses the same key. Keep query calls on the metered direct adapter above.
        scope_cfg = cfg.model_copy(update={"rag_allow_external_queries": False})
        started = monotonic()
        assert cfg.gemini_api_key is not None
        async with gemini_model(
            cfg, cfg.assistant_model, cfg.assistant_timeout, transport=transport
        ) as model:
            answer = None
            if not remaining_only:
                answer = await run(
                    EvidenceScope(sessions, scope_cfg, tender, query, external=True), override=model
                )
                assert answer.answer.status == "answered", answer.answer.status
                assert [c for c in answer.answer.citations if c.passage == EMD]
                assert answer.usage["tool_calls"] >= 1
            unknown = None
            if not extraction_only:
                unknown = await run(
                    EvidenceScope(
                        sessions, scope_cfg, tender, "What is the warranty duration?", external=True
                    ),
                    override=model,
                )
                assert (
                    unknown.answer.status == "insufficient_evidence"
                    and not unknown.answer.citations
                )
            proposed, usage = await extract_proposals(
                EvidenceScope(sessions, scope_cfg, tender, query, external=True),
                model,
            )
        assert proposed, "No structured requirements were returned"
        rule, quote, _ = proposed[0]
        assert quote.passage == EMD and rule.classification == "mandatory"
        assert rule.expression.field == "emd_budget"
        async with sessions() as session:
            sources = await resolve_sources(session, tender, [quote])
            assert next(iter(sources.values())).version_id == version
        return {
            "index_ms": index_ms,
            "vectors": len(vectors),
            "dimensions": 768,
            "retrieval": metrics,
            "generation_ms": round(1000 * (monotonic() - started), 2),
            "assistant": answer.usage if answer else None,
            "abstention": unknown.usage if unknown else None,
            "extraction": usage,
            "supported": True if answer else None,
            "abstained": True if unknown else None,
            "exact_cited_candidate": True,
        }
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test_gemini_wire_contract_against_simulated_service(isolated_settings):
    calls = {"embedding": 0, "generation": 0}

    def respond(request):
        assert request.headers["x-goog-api-key"] == "fixture-key"
        payload = json.loads(request.content)
        if request.url.path.endswith(":batchEmbedContents"):
            calls["embedding"] += 1
            return httpx.Response(
                200,
                json={
                    "embeddings": [{"values": [1.0] + [0.0] * 767} for _ in payload["requests"]],
                },
            )
        calls["generation"] += 1
        assert request.url.path.endswith(f"/{GEMINI_GENERATION_MODEL}:generateContent")
        tools = [row["name"] for group in payload["tools"] for row in group["functionDeclarations"]]
        output = next(name for name in tools if name.startswith("final_result"))
        if "proposals_json" in json.dumps(payload["tools"]):
            proposal = {
                "title": "Earnest money deposit",
                "category": "financial",
                "classification": "mandatory",
                "source": {"evidence": "E1", "quote": EMD},
                "terms": [{"op": "gte", "field": "emd_budget", "value": "20000", "unit": "INR"}],
            }
            call, arguments = output, {"proposals_json": [json.dumps(proposal)]}
        elif not any(
            "functionResponse" in part
            for content in payload["contents"]
            for part in content["parts"]
        ):
            call, arguments = "search_tender", {}
        else:
            call = output
            arguments = {
                "selections": []
                if "warranty" in request.content.decode()
                else [
                    {"evidence": "E1", "quote": EMD},
                ]
            }
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": call,
                                        "args": arguments,
                                    }
                                }
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {"promptTokenCount": 84, "candidatesTokenCount": 12},
            },
        )

    cfg = isolated_settings.model_copy(
        update={
            "gemini_api_key": SecretStr("fixture-key"),
            "rag_enabled": True,
            "rag_allow_external_private": True,
            "rag_allow_external_queries": True,
            "assistant_allow_external_private": True,
            "rag_request_retries": 0,
            "assistant_retries": 0,
        }
    )
    assert (await validate_provider(cfg, httpx.MockTransport(respond)))["exact_cited_candidate"]
    assert calls == {"embedding": 3, "generation": 5}


@pytest.mark.integration
async def test_phase95_gemini_smoke(isolated_settings):
    if os.getenv("TENDERPILOT_GEMINI_SMOKE") != "approved-no-billing-synthetic":
        pytest.skip("Opt-in Gemini synthetic smoke requires confirmed free-tier approval")
    configured = Settings()
    assert configured.gemini_api_key, "Gemini key is missing"
    cfg = isolated_settings.model_copy(
        update={
            "gemini_api_key": configured.gemini_api_key,
            "rag_enabled": True,
            "rag_allow_external_private": True,
            "rag_allow_external_queries": True,
            "assistant_allow_external_private": True,
            "rag_request_retries": 0,
            "assistant_retries": 0,
        }
    )
    remaining_only = os.getenv("TENDERPILOT_GEMINI_REMAINING_ONLY") == "yes"
    extraction_only = os.getenv("TENDERPILOT_GEMINI_EXTRACTION_ONLY") == "yes"
    assert not extraction_only or remaining_only
    prior_requests = int(os.getenv("TENDERPILOT_GEMINI_PRIOR_REQUESTS", "0"))
    prior_tokens = int(os.getenv("TENDERPILOT_GEMINI_PRIOR_TOKENS", "0"))
    assert 0 <= prior_requests < 20 and 0 <= prior_tokens < 20_000
    async with httpx.AsyncHTTPTransport(retries=0) as network:
        metered = SmokeBudget(network, prior_requests=prior_requests, prior_tokens=prior_tokens)
        failure = None
        try:
            metrics = await validate_provider(
                cfg,
                metered,
                remaining_only=remaining_only,
                extraction_only=extraction_only,
            )
            print(json.dumps(metrics))
        except Exception as exc:
            failure = type(exc).__name__
        finally:
            print(
                json.dumps(
                    {
                        "requests": metered.requests,
                        "http_statuses": metered.statuses,
                        "estimated_input_budget_used": metered.reserved_input,
                        "reported_generation_input": metered.reported_input,
                        "reported_generation_output": metered.reported_output,
                    }
                )
            )
        if failure:
            pytest.fail(f"Gemini smoke stopped at {failure}", pytrace=False)


def test_retry_window_respects_header_body_and_fallback():
    from app.ai.gemini_quota import retry_seconds

    payload = {"error": {"details": [{"@type": "google.rpc.RetryInfo", "retryDelay": "123.5s"}]}}
    assert retry_seconds("90", payload, 3600) == 124
    assert retry_seconds("300", payload, 3600) == 300
    assert retry_seconds("invalid", None, 3600) == 3600
    assert retry_seconds("200", None, 3600) == 200


@pytest.mark.integration
async def test_quota_stops_before_second_claim_and_preserves_attempts(
    isolated_settings, monkeypatch
):
    from app.db.models.retrieval import IndexJob
    from app.services.serverless_ingestion import index_until_blocked

    cfg = isolated_settings.model_copy(
        update=dict(
            gemini_api_key=SecretStr(uuid4().hex),
            rag_provider="gemini",
            rag_enabled=True,
            rag_allow_external_private=True,
        )
    )
    engine = create_database_engine(cfg)
    # Keep both synthetic tenders out of subsequent catalog and recommendation tests.
    connection = await engine.connect()
    transaction = await connection.begin()
    sessions = async_sessionmaker(
        connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )
    calls = []

    def limit(request):
        calls.append(request.method)
        return httpx.Response(429, headers={"Retry-After": "180"})

    monkeypatch.setattr(
        "app.ai.gemini_quota.AsyncHTTPTransport", lambda **_: httpx.MockTransport(limit)
    )
    keys = []
    try:
        async with sessions.begin() as session:
            for i in range(2):
                tender = await synthetic(session)
                document = await session.scalar(
                    select(TenderDocument.id).where(TenderDocument.tender_id == tender)
                )
                version = await version_for(session, document, [page(1, EMD + str(i))])
                keys.append(await enqueue(session, version, cfg, force=True))
        start = datetime.now(UTC)
        for _ in range(2):
            stages = []
            assert await index_until_blocked(sessions, cfg, monotonic() + 90, stages) == (
                0,
                "embedding_rate_limit",
            )
            assert stages[0]["status"] == "deferred"
        assert calls == ["POST"]
        async with sessions.begin() as session:
            jobs = list(
                (await session.scalars(select(IndexJob).where(IndexJob.id.in_(keys)))).all()
            )
            assert len(jobs) == 2
            assert all(
                j.status == "queued"
                and j.attempts == 0
                and j.claim is None
                and j.lease_until is None
                for j in jobs
            )
            assert sum(j.error_code == "embedding_rate_limit" for j in jobs) == 1
            assert sum(j.available_at >= start + timedelta(seconds=180) for j in jobs) == 1
    finally:
        await transaction.rollback()
        await connection.close()
        await engine.dispose()
