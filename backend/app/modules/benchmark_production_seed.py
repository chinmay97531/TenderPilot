"""Synthetic, disposable fixtures for the production-path performance harness."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models.account import (
    BusinessProfile,
    EligibilityRelease,
    SavedTender,
    User,
    UserSession,
)
from app.db.models.alerts import AlertWatch, Notification, SavedSearch
from app.db.models.document import DocumentVersion
from app.db.models.retrieval import ChunkEmbedding, DocumentChunk, IndexJob
from app.db.models.tender import Tender, TenderCategory, TenderDocument, TenderSource
from app.eligibility.evaluation import EMD, GST, TURNOVER, YEARS
from app.eligibility.local_assessment import persist
from app.eligibility.private_review import ReviewInput, save_review
from app.eligibility.repository import create_assessment, source_fingerprint
from app.eligibility.rules import RuleSet
from app.preparation.service import create
from app.retrieval.chunking import normalize
from app.retrieval.provider import MockEmbeddings, layout, profile

USERS = 12
OWNER_SAVED = 120
OWNER_NOTICES = 200
CHUNKS = 100
CATEGORIES = ("Water pumps", "Electrical equipment", "Office furniture")
PASSAGE = "A submission requires INR 50,000 as earnest money deposit."


@dataclass(frozen=True)
class Fixture:
    user: UUID
    session: UUID
    tender: UUID
    workspace: UUID
    now: datetime


async def catalog(session: AsyncSession, size: int, now: datetime) -> list[Tender]:
    categories = [TenderCategory(name=name) for name in CATEGORIES]
    session.add_all(
        [
            *categories,
            TenderSource(
                key="performance",
                name="Synthetic Performance Catalog",
                homepage="https://example.test/",
            ),
        ]
    )
    await session.flush()
    await session.execute(
        text("""
        INSERT INTO tenders (
            id, source_key, external_id, reference_number, title, description,
            category_id, state, city, department, organization, estimated_value, emd,
            tender_type, source_status, catalog_visible, closes_at, published_on, official_url,
            listing_url, fingerprint, source_observed_at, last_synced_at
        )
        SELECT gen_random_uuid(), 'performance', i::text,
               'SYN/B/' || lpad(i::text, 6, '0'),
               CASE WHEN i % 5 = 0 THEN 'Water pumps'
                    WHEN i % 2 = 0 THEN 'Electrical equipment' ELSE 'Office furniture' END
                    || ' supply lot ' || i,
               'Synthetic tender for service and procurement lot ' || i,
               CASE WHEN i % 5 = 0 THEN CAST(:water AS uuid)
                    WHEN i % 2 = 0 THEN CAST(:electrical AS uuid) ELSE CAST(:furniture AS uuid) END,
               CASE i % 3 WHEN 0 THEN 'Delhi' WHEN 1 THEN 'Gujarat' ELSE 'Maharashtra' END,
               CASE i % 3 WHEN 0 THEN 'New Delhi' WHEN 1 THEN 'Ahmedabad' ELSE 'Pune' END,
               'Department ' || i % 12, 'Synthetic Buyer ' || i % 40,
               100000 + (i % 79) * 9500, 1000 + (i % 21) * 500, 'bid',
               CASE WHEN i % 17 = 0 THEN 'cancelled'
                    WHEN i % 7 = 0 THEN 'closed' ELSE 'open' END,
               i % 13 <> 0,
               CAST(:now AS timestamptz) + make_interval(
                   days => CASE WHEN i % 7 = 0 THEN -2 ELSE i % 39 + 1 END
               ),
               CAST(:now AS date) - (i % 90),
               'https://example.test/tender/' || i, 'https://example.test/',
               repeat('a', 64), :now, :now
        FROM generate_series(1, :size) AS series(i)
        """),
        {
            "size": size,
            "now": now,
            "water": categories[0].id,
            "electrical": categories[1].id,
            "furniture": categories[2].id,
        },
    )
    return list(
        await session.scalars(
            select(Tender)
            .where(Tender.source_key == "performance", Tender.catalog_visible.is_(True))
            .order_by(Tender.reference_number)
            .limit(OWNER_SAVED)
        )
    )


async def requirements(
    session: AsyncSession, cfg: Settings, owner: User, business: BusinessProfile, tender: Tender
) -> UUID:
    document = TenderDocument(
        tender_id=tender.id, title="Synthetic notice", url=tender.official_url
    )
    session.add(document)
    await session.flush()
    version = DocumentVersion(
        document_id=document.id,
        version_number=1,
        sha256="1" * 64,
        storage_key="synthetic.pdf",
        original_filename="synthetic.pdf",
        mime_type="application/pdf",
        status="completed",
        max_attempts=3,
        size_bytes=1,
    )
    session.add(version)
    await session.flush()
    passages = [PASSAGE] + [
        f"Performance bank guarantee for synthetic lot {i} must accompany the tender."
        for i in range(1, CHUNKS)
    ]
    provider = MockEmbeddings(cfg.rag_dimensions)
    chunks = [uuid4() for _ in passages]
    session.add(
        IndexJob(
            version_id=version.id,
            profile=profile(cfg),
            layout=layout(cfg),
            status="ready",
            chunks_built=True,
            chunk_count=CHUNKS,
            embedded_count=CHUNKS,
        )
    )
    await session.execute(
        insert(DocumentChunk),
        [
            {
                "id": ident,
                "version_id": version.id,
                "ordinal": i,
                "section": "Guarantee",
                "page_start": 1 + i // 10,
                "page_end": 1 + i // 10,
                "kind": "text",
                "content": passage,
                "normalized": normalize(passage),
                "digest": sha256(passage.encode()).hexdigest(),
                "tokens": len(passage.split()),
            }
            for i, (ident, passage) in enumerate(zip(chunks, passages, strict=True))
        ],
    )
    await session.execute(
        insert(ChunkEmbedding),
        [
            {
                "chunk_id": ident,
                "profile": profile(cfg),
                "model": cfg.rag_model,
                "dimensions": cfg.rag_dimensions,
                "embedding": await provider.one(passage),
            }
            for ident, passage in zip(chunks, passages, strict=True)
        ],
    )
    review = await save_review(
        session,
        tender,
        owner.id,
        ReviewInput.model_validate(
            {
                "items": [
                    {
                        "id": "emd",
                        "title": "Earnest money deposit",
                        "state": "verified",
                        "sources": [{"chunk_id": chunks[0], "passage": PASSAGE}],
                        "rule": {
                            "title": "Earnest money deposit",
                            "category": "financial",
                            "classification": "mandatory",
                            "expression": {"op": "gte", "field": "emd_budget", "value": "50000"},
                        },
                        "preparation": {
                            "category": "emd",
                            "documents": [{"name": "Deposit proof"}],
                            "financial": [
                                {
                                    "name": "Earnest money deposit",
                                    "kind": "emd",
                                    "stage": "before_submission",
                                    "treatment": "refundable_deposit",
                                    "amount_inr": "50000",
                                }
                            ],
                        },
                    }
                ]
            }
        ),
    )
    private = await persist(session, business, review, tender)
    if private is None:
        raise RuntimeError("The benchmark review did not produce an assessment")
    workspace, _, _ = await create(session, owner.id, tender.id)
    session.add(
        EligibilityRelease(
            tender_id=tender.id,
            revision=1,
            source_fingerprint=await source_fingerprint(session, tender),
            evidence=RuleSet(rules=[EMD, GST, TURNOVER, YEARS], complete=True).model_dump(
                mode="json"
            ),
        )
    )
    await session.flush()
    await create_assessment(session, owner.id, tender.id)
    return workspace.id


async def seed(session: AsyncSession, cfg: Settings, size: int) -> Fixture:
    now = datetime.now(UTC)
    saved = await catalog(session, size, now)
    target = next(item for item in saved if item.reference_number == "SYN/B/000005")
    users = [
        User(
            full_name=f"Synthetic Benchmark User {i}",
            email=f"benchmark-{i}@example.test",
            role="admin" if i == 0 else "user",
            password_hash="disabled-for-synthetic-benchmark",
        )
        for i in range(USERS)
    ]
    session.add_all(users)
    await session.flush()
    businesses = []
    for i, user in enumerate(users):
        category = CATEGORIES[i % len(CATEGORIES)]
        business = BusinessProfile(
            user_id=user.id,
            data={
                "business": {"name": "Synthetic supplier", "registration_stage": "planning"},
                "preferences": {"categories": [category]},
                "financials": {"emd_budget_inr": "90000"},
            },
        )
        businesses.append(business)
        session.add_all(
            (
                business,
                SavedSearch(
                    user_id=user.id,
                    name=f"Synthetic {category}",
                    filters={"q": category, "status": "active"},
                ),
            )
        )
        for item in saved if i == 0 else saved[i : i + 5]:
            session.add_all(
                (
                    SavedTender(
                        user_id=user.id,
                        tender_id=item.id,
                        created_at=now + timedelta(seconds=1) if item.id == target.id else now,
                    ),
                    AlertWatch(user_id=user.id, tender_id=item.id, closes_at=item.closes_at),
                )
            )

    owner = users[0]
    auth = UserSession(user_id=owner.id, expires_at=now + timedelta(days=1), refresh_hash="d" * 64)
    session.add(auth)
    await session.execute(
        insert(Notification),
        [
            {
                "user_id": owner.id,
                "type": "saved_search",
                "title": "Synthetic inbox notice",
                "message": f"Synthetic inbox item {i}",
                "dedup_key": f"benchmark-inbox:{i}",
                "created_at": now - timedelta(minutes=i),
                "read_at": now if i % 2 else None,
            }
            for i in range(OWNER_NOTICES)
        ],
    )
    await session.flush()
    workspace = await requirements(session, cfg, owner, businesses[0], target)
    return Fixture(owner.id, auth.id, target.id, workspace, now)
