"""Explicit opt-in evaluation via scripts/test-integration.sh, never a production import."""

import asyncio
import json
import subprocess
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Annotated, Literal
from uuid import uuid4

import pytest
from evaluation_metrics import TARGETS, score, write_reports
from pdf_fixture import pdf
from phase8_fixtures import synthetic
from phase15_corpus import CLAUSES, render
from phase15_corpus import questions as question_set
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings

from app.accounts.profile import ProfileData
from app.assistant.agent import run
from app.assistant.evidence import EvidenceScope
from app.assistant.schemas import CatalogScope
from app.db.models.document import DocumentPage
from app.db.models.tender import Tender, TenderDocument
from app.db.session import create_database_engine
from app.eligibility.engine import assess
from app.eligibility.evaluation import CASES as PRIOR
from app.eligibility.evaluation import ON as PRIOR_DATE
from app.eligibility.phase9_evaluation import CASES, ON
from app.eligibility.rules import Overall, RuleSet
from app.retrieval.jobs import process_index
from app.retrieval.provider import MockEmbeddings
from app.retrieval.search import SearchInput, retrieve
from app.services.document_acquisition import import_local
from app.services.document_jobs import process_one
from app.services.document_storage import WORKSPACE

ROOT = WORKSPACE / "local-data" / "evaluation"
Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Review = Literal["human_reviewed", "candidate", "synthetic_fixture"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)


class Source(Record):
    tender: str
    document: Key
    source_url: HttpUrl
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    version: int = Field(ge=1)
    kind: Literal["bid", "corrigendum"]


class Clause(Record):
    document: Key
    page: int = Field(ge=1)
    excerpt: str


class Question(Record):
    question: str = Field(min_length=2, max_length=360)
    documents: list[Key] = Field(min_length=1, max_length=20)
    expected: list[Clause]
    review: Review
    category: str | None = None


class Scenario(Record):
    name: str
    profile: ProfileData
    requirements: RuleSet
    on: date
    expected: Overall
    review: Review


class Manifest(Record):
    documents: list[Source] = Field(min_length=1)
    questions: list[Question] = Field(min_length=1)
    eligibility: list[Scenario] = Field(default_factory=list)


def read_manifest(root: Path, limit: int) -> Manifest:
    path = root / "manifest.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Supply local-data/evaluation/manifest.json")
    try:
        data = Manifest.model_validate_json(path.read_bytes())
    except ValidationError as error:
        raise ValueError(
            "Invalid manifest fields: "
            + str([item["loc"] for item in error.errors(include_input=False)])
        ) from None
    keys = set()
    urls = set()
    for doc in data.documents:
        url = doc.source_url
        if (
            url.scheme != "https"
            or url.username
            or url.password
            or url.query
            or url.fragment
            or doc.document in keys
            or (data.eligibility and url in urls)
        ):
            raise ValueError("Use unique IDs and public, unsigned HTTPS source URLs")
        keys.add(doc.document)
        urls.add(url)
        pdf_path = root / (doc.document + ".pdf")
        if pdf_path.is_symlink() or not pdf_path.is_file() or pdf_path.stat().st_size > limit:
            raise ValueError("Missing, oversized or linked PDF")
        if sha256(pdf_path.read_bytes()).hexdigest() != doc.sha256:
            raise ValueError("Document digest mismatch")
    for item in data.questions:
        scope = set(item.documents)
        if (
            len(scope) != len(item.documents)
            or not scope <= keys
            or any(c.document not in scope for c in item.expected)
            or item.review == "synthetic_fixture"
        ):
            raise ValueError("Unresolved question scope or invalid review status")
    if any(s.review == "synthetic_fixture" for s in data.eligibility):
        raise ValueError("Use real-document review statuses")
    return data


def fixtures(folder: Path) -> Manifest:
    sources = []
    for name, pages in CLAUSES.items():
        raw = pdf(*(render(heading, clause) for heading, clause, _ in pages))
        (folder / f"{name}.pdf").write_bytes(raw)
        sources.append(
            Source(
                tender="pumps" if name == "amendment" else name,
                document=name,
                source_url=HttpUrl(f"https://example.test/{name}.pdf"),
                sha256=sha256(raw).hexdigest(),
                version=1,
                kind="corrigendum" if name == "amendment" else "bid",
            )
        )
    questions = [
        Question(
            question=query,
            documents=list(names) or [name for name in CLAUSES if name != "private"],
            expected=[
                Clause(document=name, page=n, excerpt=CLAUSES[name][n - 1][1])
                for name, n in expected
            ],
            review="synthetic_fixture",
        )
        for query, _, names, expected in question_set()
    ]
    scenarios = [
        Scenario(
            name=case.name,
            profile=case.declaration,
            requirements=RuleSet(rules=list(case.rules), complete=case.complete),
            on=PRIOR_DATE if i < len(PRIOR) else ON,
            expected=case.overall,
            review="synthetic_fixture",
        )
        for i, case in enumerate(CASES)
    ]
    return Manifest(documents=sources, questions=questions, eligibility=scenarios)


def evaluate_scenarios(data: Manifest, real: bool, pages: dict) -> list[dict]:
    rows = []
    for i, case in enumerate(data.eligibility):
        links = []
        for rule in case.requirements.rules:
            for ref in rule.evidence + rule.exemption_evidence:
                source = next((d for d in data.documents if str(d.source_url) == ref.url), None)
                if real and (
                    not source or ref.quote not in pages.get((source.document, ref.page), "")
                ):
                    raise ValueError("Unverified eligibility rule citation")
                links.append(
                    {"document": source.document if source else None, **ref.model_dump(mode="json")}
                )
        start = perf_counter()
        output = assess(
            case.requirements,
            case.profile,
            case.on,
            None,
            require_readiness=real or i >= len(PRIOR),
        )
        elapsed = (perf_counter() - start) * 1000
        correct = output.overall == case.expected
        rows.append(
            {
                "scenario": case.name,
                "review": case.review,
                "expected": case.expected,
                "actual": output.overall,
                "correct": correct,
                "eligibility_ms": elapsed,
                "references": links,
                "failures": [] if correct else ["eligibility_mismatch"],
            }
        )
    return rows


async def measure(
    data: Manifest, folder: Path, sessions, cfg, real: bool, *, compare=False
) -> dict:
    tenders, docs, versions = {}, {}, {}
    async with sessions.begin() as session:
        for doc in data.documents:
            if doc.tender not in tenders:
                tenders[doc.tender] = await synthetic(session)
            tender_id = tenders[doc.tender]
            tender = await session.get(Tender, tender_id)
            tender.catalog_visible = real or doc.document != "private"
            version = await import_local(
                session, cfg, tender_id, folder / f"{doc.document}.pdf", doc.kind
            )
            if version.sha256 != doc.sha256:
                raise ValueError("PDF changed during import")
            document = await session.get(TenderDocument, version.document_id)
            document.assistant_searchable = True
            docs[doc.document] = document.id
            versions[doc.document] = version.id
    for _ in docs:
        assert await process_one(sessions, cfg)
    embed = MockEmbeddings(768)
    while await process_index(sessions, cfg, embed):
        pass
    names = {value: key for key, value in docs.items()}
    owners = {doc.document: tenders[doc.tender] for doc in data.documents}
    async with sessions() as session:
        by_version = {value: key for key, value in versions.items()}
        pages = {
            (by_version[p.version_id], p.page_number): p.original_text
            for p in await session.scalars(
                select(DocumentPage).where(DocumentPage.version_id.in_(versions.values()))
            )
        }
    for question in data.questions:
        for clause in question.expected:
            if clause.excerpt not in pages.get((clause.document, clause.page), ""):
                raise ValueError("Expected clause does not match its extracted source page")
    rows = []
    modes = (
        ["documents"] * len(data.questions)
        if real or data.questions[0].category
        else [q[1] for q in question_set()]
    )
    for item, mode in zip(data.questions, modes, strict=True):
        scope = CatalogScope(
            mode=mode,
            document_ids=[docs[k] for k in item.documents] if mode == "documents" else [],
            tender_ids=[owners[k] for k in item.documents]
            if mode in ("current", "tenders")
            else [],
        )
        start = perf_counter()
        async with sessions() as session:
            hits = await retrieve(
                session,
                cfg,
                None,
                SearchInput(query=item.question, top_k=5),
                embed,
                catalog=True,
                tenders=scope.tender_ids or None,
                documents=scope.document_ids or None,
            )
        middle = perf_counter()
        answer = (
            await run(EvidenceScope(sessions, cfg, None, item.question, catalog_scope=scope))
        ).answer
        end = perf_counter()

        # Tender-scoped requests include that tender's amendments. Explicit
        # document scope must exclude its siblings even with the same owner.
        allowed_documents = (
            [name for name, owner in owners.items() if owner in scope.tender_ids]
            if scope.tender_ids
            else item.documents
        )

        def reference(hit, allowed=allowed_documents):
            name = names[hit.document_id]
            assert name in allowed
            assert hit.tender_id == owners[name] and hit.version_id == versions[name]
            return {"document": name, "page_start": hit.page_start, "page_end": hit.page_end}

        citations = []
        for ref in answer.citations:
            link = reference(ref)
            verified = (
                ref.source_ref.endswith(f"?page={ref.page_start}")
                and ref.version_number == 1
                and any(
                    ref.passage in pages.get((link["document"], n), "")
                    for n in range(ref.page_start, ref.page_end + 1)
                )
            )
            citations.append({**link, "id": ref.id, "text": ref.passage, "verified": verified})
        row = {
            **item.model_dump(mode="json"),
            "documents": allowed_documents,
            "scope": mode,
            "retrieved": [{**reference(hit), "text": hit.content} for hit in hits],
            "generated_answer": answer.answer,
            "findings": [
                {"section": section, "text": finding.text, "source": finding.source}
                for section in ("findings", "requirements", "financial", "deadlines")
                for finding in getattr(answer, section)
            ],
            "status": answer.status,
            "citations": citations,
            "assistant_ms": 1000 * (end - middle),
            "retrieval_ms": 1000 * (middle - start),
        }
        if compare:
            # Separate retrieval probe. Do not change the assistant's original top five.
            probes = []
            order = ["keyword", "semantic", "hybrid"]
            for repeat in range(3):
                shift = (len(rows) + repeat) % len(order)
                for strategy in order[shift:] + order[:shift]:
                    tick = perf_counter()
                    async with sessions() as db:
                        matches = await retrieve(
                            db,
                            cfg,
                            None,
                            SearchInput(query=item.question, mode=strategy, top_k=10),
                            embed,
                            catalog=True,
                            tenders=scope.tender_ids or None,
                            documents=scope.document_ids or None,
                        )
                    probes.append(
                        {
                            "ms": (perf_counter() - tick) * 1000,
                            "mode": strategy,
                            "repeat": repeat,
                            "hits": [{**reference(hit), "text": hit.content} for hit in matches],
                        }
                    )
            row["probes"] = probes
        row.update(score(row))
        rows.append(row)
    return {
        "provider": "mock",
        "documents": [d.model_dump(mode="json") for d in data.documents],
        "questions": rows,
        "eligibility": evaluate_scenarios(data, real, pages),
    }


async def evaluate(
    settings,
    corpus: Literal["real", "synthetic", "import_fixture", "stress"],
    root: Path = ROOT,
    *,
    compare=False,
):
    real = corpus in ("real", "import_fixture")
    destination = root / ("study-" + corpus if compare else corpus)
    if await asyncio.to_thread(destination.resolve) != destination or not root.is_relative_to(ROOT):
        raise ValueError("Use an unlinked workspace evaluation directory")
    await asyncio.to_thread(root.mkdir, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as directory:
        folder = Path(directory)
        if corpus == "stress":
            from study_cases import fixtures as stress_cases

            sources, prompts = await asyncio.to_thread(stress_cases, folder)
            data = Manifest.model_validate({"documents": sources, "questions": prompts})
        elif real:
            data = await asyncio.to_thread(read_manifest, root, settings.document_max_bytes)
        else:
            data = await asyncio.to_thread(fixtures, folder)
        cfg = settings.model_copy(
            update={
                "document_max_pages": 200 if real else settings.document_max_pages,
                "storage_backend": "local",
                "document_storage_path": folder / "store",
                "rag_enabled": True,
                "rag_provider": "mock",
                "rag_model": "evaluation-" + uuid4().hex[:10],
                "rag_dimensions": 768,
                "assistant_provider": "mock",
                "ai_enabled": False,
            }
        )
        engine = create_database_engine(cfg)
        try:
            result = await measure(
                data,
                root if real else folder,
                async_sessionmaker(engine, expire_on_commit=False),
                cfg,
                real,
                compare=compare,
            )
        finally:
            await engine.dispose()
    result["corpus"] = corpus
    result["utc"] = datetime.now(UTC).isoformat(timespec="seconds")
    result["revision"] = (
        await asyncio.to_thread(
            subprocess.check_output, ["git", "rev-parse", "--short", "HEAD"], text=True
        )
    ).strip()
    await asyncio.to_thread(write_reports, destination, result)
    print(json.dumps(result["metrics"]))
    return result


@pytest.mark.integration
async def test_synthetic(isolated_settings):
    result = await evaluate(isolated_settings, "synthetic")
    for key, minimum in TARGETS.items():
        assert result["metrics"][key] >= minimum, key
    assert result["metrics"]["false_positive_rate"] == 0


@pytest.mark.integration
async def test_real(isolated_settings):
    await evaluate(isolated_settings, "real")


@pytest.mark.integration
async def test_manifest_import(isolated_settings):
    """Exercise the same local importer using only a generated candidate fixture."""
    if await asyncio.to_thread(ROOT.resolve) != ROOT:
        raise ValueError("Use an unlinked workspace evaluation directory")
    await asyncio.to_thread(ROOT.mkdir, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as directory:
        folder = Path(directory)
        source = await asyncio.to_thread(fixtures, folder)
        question = source.questions[0].model_copy(update={"review": "candidate"})
        data = Manifest(documents=source.documents[:1], questions=[question])
        manifest = folder / "manifest.json"
        await asyncio.to_thread(manifest.write_text, data.model_dump_json())
        result = await evaluate(isolated_settings, "import_fixture", folder)
        assert result["counts"]["candidates"] == 1
        assert result["questions"][0]["correct"]
        assert result["metrics"]["answer_correctness"] is None


@pytest.mark.integration
@pytest.mark.parametrize("corpus", ["synthetic", "real"])
async def test_model_study(isolated_settings, corpus):
    result = await evaluate(isolated_settings, corpus, compare=True)
    assert all(len(row["probes"]) == 9 for row in result["questions"])
    if corpus == "synthetic":
        assert all(result["metrics"][key] >= bound for key, bound in TARGETS.items())


@pytest.mark.integration
async def test_stress(isolated_settings):
    result = await evaluate(isolated_settings, "stress", compare=True)
    assert len(result["documents"]) == 50
    assert len(result["questions"]) == 160
    # Require true abstentions, truthful conflicts and supported answers separately.
    for row in result["questions"]:
        assert row["correct"] and not row["unsupported"], row["category"]
        if row["category"] == "conflict":
            assert row["status"] == "conflicting_evidence"
    assert result["metrics"]["citation_correctness"] == 1


@pytest.mark.integration
async def test_field_sample(isolated_settings):
    """Run only on explicitly acquired public documents, never the default CI suite."""
    result = await evaluate(isolated_settings, "real", ROOT / "dec22")
    assert result["questions"]
    if all(row["review"] == "candidate" for row in result["questions"]):
        assert result["metrics"]["answer_correctness"] is None
