"""Seed or advance the assigned synthetic scenario from the isolated backend container."""

import argparse
import asyncio
from datetime import UTC, datetime, timedelta
from io import BytesIO
from os import environ
from secrets import token_urlsafe
from uuid import UUID, uuid5

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.accounts.profile import ProfileData
from app.accounts.security import make_hash
from app.alerts.service import dispatch_alerts, track_saved
from app.core.config import Settings
from app.db.models.account import BusinessProfile, SavedTender, User
from app.db.models.alerts import SavedSearch
from app.db.models.document import DocumentVersion
from app.db.models.retrieval import DocumentChunk, IndexJob
from app.db.models.tender import Tender, TenderCorrigendum, TenderDocument, TenderSource
from app.db.session import create_database_engine, database_url
from app.demo.config import DemoSettings
from app.demo.fixture import (
    AMENDMENT_PAGES,
    EMD_TEXT,
    GST_TEXT,
    NOTICE_PAGES,
    PACKAGING_TEXT,
    WAIVER_TEXT,
    items,
    pdf,
)
from app.demo.scope import (
    AMENDMENT,
    NAMESPACE,
    NOTICE,
    OTHER,
    OTHER_EMAIL,
    OWNER,
    OWNER_EMAIL,
    REVIEWER,
    REVIEWER_EMAIL,
    SOURCE,
    TENDER,
    isolated,
)
from app.eligibility.local_assessment import persist
from app.eligibility.private_review import ReviewInput, latest, save_review
from app.preparation.service import create
from app.retrieval.jobs import process_index
from app.retrieval.provider import MockEmbeddings, layout
from app.retrieval.provider import profile as embedding_profile
from app.schemas.tenders import TenderFilters
from app.services.document_jobs import process_one
from app.services.document_storage import document_storage

LOCK = 1200120012
CORRIGENDUM = uuid5(NAMESPACE, "corrigendum")
FIXTURE_URL = "https://synthetic.example/"
VERSION_NOTICE = uuid5(NAMESPACE, "notice-pdf-v1")
VERSION_AMENDMENT = uuid5(NAMESPACE, "amendment-pdf-v1")


async def baseline(session: AsyncSession, password: str, now: datetime) -> None:
    if not await session.get(TenderSource, SOURCE):
        session.add(TenderSource(key=SOURCE, name="Synthetic judge demo", homepage=FIXTURE_URL))
        await session.flush()
    session.add(
        Tender(
            id=TENDER,
            source_key=SOURCE,
            external_id="SYN-WATER-001",
            reference_number="SYN-WATER-001",
            title="Synthetic tender: water pump kits",
            description="Fictional water pump supply opportunity for the judge walkthrough.",
            organization="Synthetic Water Works",
            department="Fixture Purchasing",
            state="Delhi",
            city="New Delhi",
            tender_type="bid",
            catalog_visible=True,
            source_status="open",
            estimated_value=400_000,
            emd=50_000,
            msme_exemption=True,
            published_on=now.date(),
            closes_at=now + timedelta(days=30),
            official_url=FIXTURE_URL + "notice.pdf",
            listing_url=FIXTURE_URL,
            last_synced_at=now,
            source_observed_at=now,
            fingerprint="1" * 64,
        )
    )
    session.add_all(
        [
            User(
                id=OWNER,
                email=OWNER_EMAIL,
                password_hash=await make_hash(password),
                full_name="Synthetic Bidder",
                role="user",
                account_type="owner",
                verified_at=now,
            ),
            User(
                id=REVIEWER,
                email=REVIEWER_EMAIL,
                password_hash=await make_hash(token_urlsafe(32)),
                full_name="Synthetic Reviewer",
                role="admin",
                status="disabled",
            ),
        ]
    )
    await session.flush()
    profile = ProfileData.model_validate(
        {
            "business": {
                "name": "Synthetic Pump Cooperative",
                "business_type": "private_limited",
                "registration_stage": "registered",
            },
            "registrations": [
                {"kind": "gst", "status": "available", "supporting_document": "available"},
                {
                    "kind": "udyam",
                    "status": "available",
                    "supporting_document": "available",
                    "expires_on": (now + timedelta(days=365)).date(),
                },
            ],
            "financials": {"emd_budget_inr": "1000"},
            "capabilities": {"products": ["Water pump kits"], "delivery_locations": ["Delhi"]},
            "preferences": {"locations": ["Delhi"]},
            "completed": True,
        }
    )
    session.add(BusinessProfile(user_id=OWNER, data=profile.model_dump(mode="json")))


async def attach(session: AsyncSession, settings: Settings, *, amended: bool) -> UUID:
    doc, version, name, pages = (
        (AMENDMENT, VERSION_AMENDMENT, "corrigendum-01.pdf", AMENDMENT_PAGES)
        if amended
        else (NOTICE, VERSION_NOTICE, "notice.pdf", NOTICE_PAGES)
    )
    stored = await asyncio.to_thread(
        document_storage(settings).store, BytesIO(pdf(pages)), settings.document_max_bytes
    )
    if await session.get(DocumentVersion, version):
        return version
    session.add(
        TenderDocument(
            id=doc,
            tender_id=TENDER,
            title="Synthetic corrigendum 01" if amended else "Synthetic bid notice",
            url=FIXTURE_URL + name,
            document_type="corrigendum" if amended else "bid",
            content_hash=stored.checksum,
        )
    )
    await session.flush()
    session.add(
        DocumentVersion(
            id=version,
            document_id=doc,
            version_number=1,
            sha256=stored.checksum,
            storage_key=stored.key,
            original_filename=name,
            mime_type="application/pdf",
            size_bytes=stored.size,
            max_attempts=settings.document_max_attempts,
        )
    )
    return version


async def review(session: AsyncSession, tender: Tender, *, amended: bool) -> None:
    previous = await latest(session, tender.id)
    revision = 2 if amended else 1
    if previous and previous.revision >= revision:
        return
    clauses = [GST_TEXT, EMD_TEXT, WAIVER_TEXT]
    if amended:
        clauses.append(PACKAGING_TEXT)
    rows = await session.execute(
        select(DocumentChunk.id, DocumentChunk.content)
        .where(
            DocumentChunk.version_id.in_(
                (VERSION_NOTICE, VERSION_AMENDMENT) if amended else (VERSION_NOTICE,)
            )
        )
        .order_by(DocumentChunk.id)
    )
    passages: dict[str, UUID] = {}
    for ident, content in rows:
        for clause in clauses:
            if clause in content:
                passages.setdefault(clause, ident)
    if set(passages) != set(clauses):
        raise RuntimeError("The synthetic clauses were not found in the extracted evidence")
    saved = await save_review(
        session,
        tender,
        REVIEWER,
        ReviewInput(
            based_on=previous.id if previous else None,
            complete=True,
            items=items(passages, advanced=amended),
        ),
    )
    if not saved.contents["complete"]:
        raise RuntimeError("Synthetic review does not cover all fixture documents")
    if not amended:
        profile = await session.scalar(
            select(BusinessProfile).where(BusinessProfile.user_id == OWNER)
        )
        if profile is None or await persist(session, profile, saved, tender) is None:
            raise RuntimeError("Unable to seed the synthetic assessment")
        await create(session, OWNER, TENDER)
        session.add(SavedTender(user_id=OWNER, tender_id=TENDER))
        await track_saved(session, OWNER, tender)
        session.add(
            SavedSearch(
                user_id=OWNER,
                name="Synthetic water pump tenders",
                filters=TenderFilters(q="water pump", source=SOURCE).model_dump(mode="json"),
            )
        )


async def perform(
    settings: Settings, command: str, password: str = "", second_password: str = ""
) -> None:
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with engine.connect() as lock:
            if not await lock.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK}):
                raise RuntimeError("Another demo scenario command is already running")
            try:
                await update_scenario(sessions, settings, command, password, second_password)
            finally:
                await lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK})
    finally:
        await engine.dispose()


async def update_scenario(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    command: str,
    password: str,
    second_password: str,
) -> None:
    amended = command == "advance"
    now = datetime.now(UTC)
    async with sessions.begin() as session:
        if not await isolated(session):
            raise RuntimeError("Refusing to modify a non-demo database")
        if not amended and second_password and await session.get(User, OTHER) is None:
            session.add(
                User(
                    id=OTHER,
                    email=OTHER_EMAIL,
                    full_name="Synthetic Second Bidder",
                    password_hash=await make_hash(second_password),
                    verified_at=now,
                )
            )
        tender = await session.get(Tender, TENDER)
        if tender is None:
            if amended:
                raise RuntimeError("Seed the initial scenario before advancing")
            await baseline(session, password, now)
            tender = await session.get(Tender, TENDER)
            assert tender is not None
        if amended:
            previous = await latest(session, TENDER)
            if previous is None:
                raise RuntimeError("Finish seeding the initial scenario before advancing")
            if not await session.get(TenderCorrigendum, CORRIGENDUM):
                assert tender.closes_at is not None
                tender.closes_at += timedelta(days=7)
                tender.fingerprint = "2" * 64
                tender.has_corrigendum = True
                session.add(
                    TenderCorrigendum(
                        id=CORRIGENDUM,
                        tender_id=TENDER,
                        external_id="SYN-WATER-001-C1",
                        title="Synthetic corrigendum 01: reusable packaging",
                        url=FIXTURE_URL + "corrigendum-01.pdf",
                        published_on=now.date(),
                    )
                )
        version = await attach(session, settings, amended=amended)
    await process_one(sessions, settings)
    await process_index(sessions, settings, MockEmbeddings(settings.rag_dimensions))
    async with sessions.begin() as session:
        job = await session.scalar(
            select(IndexJob).where(
                IndexJob.version_id == version,
                IndexJob.profile == embedding_profile(settings),
                IndexJob.layout == layout(settings),
            )
        )
        if job is None or job.status != "ready" or not job.embedded_count:
            raise RuntimeError("Fixture index is not ready; check the seed container and retry")
        tender = await session.get(Tender, TENDER)
        assert tender is not None
        await review(session, tender, amended=amended)
    await dispatch_alerts(sessions)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["seed", "advance"])
    args = parser.parse_args()
    demo = DemoSettings.from_env()
    if demo is None:
        raise SystemExit("Use the explicitly enabled demo environment")
    settings = Settings(_env_file=None)
    demo.validate_app(settings)
    settings.validate_process("api", isolated_demo=True)
    # This operator tool runs only against the dedicated Compose database, not a supplied URL.
    db = database_url(settings)
    if (
        db.host != "demo-postgres"
        or db.database != "tenderpilot_demo"
        or settings.document_storage_path is None
        or settings.document_storage_path.resolve().name != "judge-demo"
    ):
        raise SystemExit("Use the isolated demo Compose database and document volume")
    password = environ.get("DEMO_BIDDER_PASSWORD", "")
    second_password = environ.get("DEMO_SECOND_PASSWORD", "")
    if args.command == "seed" and (
        not 16 <= len(password.encode()) <= 128 or len(set(password)) < 8
    ):
        raise SystemExit("Set a distinct random DEMO_BIDDER_PASSWORD of 16–128 bytes for seeding")
    if args.command == "seed" and (
        not 16 <= len(second_password.encode()) <= 128
        or len(set(second_password)) < 8
        or second_password == password
    ):
        raise SystemExit("Set a separate random DEMO_SECOND_PASSWORD of 16–128 bytes for seeding")
    asyncio.run(perform(settings, args.command, password, second_password))
    print(f"Demo {args.command} complete. Tender: {TENDER}")


if __name__ == "__main__":
    main()
