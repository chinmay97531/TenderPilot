"""Seed and verify upgrade invariants in the release migration rehearsal."""

import asyncio
import sys
from datetime import UTC, datetime, timedelta
from uuid import UUID

from phase8_fixtures import synthetic
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db.models.account import BusinessProfile, SavedTender, User
from app.db.models.preparation import PreparationWorkspace
from app.db.models.requirements import LocalAssessment, RequirementRevision
from app.db.models.tender import Tender, TenderCorrigendum
from app.db.session import create_database_engine, database_url

OWNER = UUID("3384bbab-cf1c-4c48-9b35-8ffab6c85050")
OTHER = UUID("3384bbab-cf1c-4c48-9b35-8ffab6c85051")


async def run(operation: str) -> None:
    settings = Settings(_env_file=None)
    target = database_url(settings)
    if (
        target.host not in {"127.0.0.1", "::1", "localhost"}
        or target.database != "tenderpilot_test"
    ):
        raise ValueError("This rehearsal requires a disposable loopback tenderpilot_test database")
    engine = create_database_engine(settings)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False).begin() as session:
            if operation == "seed":
                tender_id = await synthetic(session)
                session.add_all(
                    User(
                        id=ident,
                        email=f"{ident}@example.test",
                        full_name="Synthetic",
                        password_hash="unused",
                    )
                    for ident in (OWNER, OTHER)
                )
                await session.flush()
                profile = BusinessProfile(user_id=OWNER, data={})
                review = RequirementRevision(
                    tender_id=tender_id,
                    revision=1,
                    stage="reviewed",
                    source_fingerprint="b" * 64,
                    contents={"items": []},
                )
                session.add_all([profile, review])
                await session.flush()
                assessment = LocalAssessment(
                    profile_id=profile.id,
                    tender_id=tender_id,
                    review_id=review.id,
                    profile_version=profile.version,
                    rules_version="synthetic",
                    fingerprint="c" * 64,
                    result={"overall": "potentially_eligible"},
                )
                session.add(assessment)
                await session.flush()
                session.add_all(
                    [
                        SavedTender(user_id=OWNER, tender_id=tender_id),
                        SavedTender(user_id=OTHER, tender_id=tender_id),
                        PreparationWorkspace(
                            profile_id=profile.id,
                            tender_id=tender_id,
                            review_id=review.id,
                            assessment_id=assessment.id,
                            version=1,
                            plan={},
                        ),
                        TenderCorrigendum(
                            tender_id=tender_id,
                            external_id="rehearsal-correction",
                            title="Synthetic change",
                            url="https://example.test/correction",
                        ),
                    ]
                )
                return

            saves = (await session.scalars(select(SavedTender))).all()
            assert {item.user_id for item in saves} == {OWNER, OTHER}
            workspace = (await session.scalars(select(PreparationWorkspace))).one()
            tender = await session.get(Tender, workspace.tender_id)
            assert tender is not None
            assert all(item.tender_id == tender.id for item in saves)

            params = {
                "owner": OWNER,
                "tender": tender.id,
                "deadline": datetime.now(UTC) + timedelta(days=4),
            }
            if operation == "phase11":
                assert await session.scalar(text("SELECT count(*) FROM alert_watches")) == 0
                await session.execute(
                    text(
                        "INSERT INTO alert_watches (user_id,tender_id,closes_at) "
                        "VALUES (:owner,:tender,:deadline)"
                    ),
                    params,
                )
                await session.execute(
                    text(
                        "INSERT INTO saved_searches (id,user_id,name,filters) "
                        "VALUES (:owner,:owner,'Synthetic search','{\"q\":\"pump\"}'::jsonb)"
                    ),
                    params,
                )
            elif operation in {"release", "rollback13", "rebuilt"}:
                watches = (
                    await session.execute(
                        text("SELECT user_id, closes_at, corrigendum_id FROM alert_watches")
                    )
                ).all()
                assert {item.user_id for item in watches} == {OWNER, OTHER}
                for item in watches:
                    if item.user_id == OWNER and operation != "rebuilt":
                        assert item.closes_at != tender.closes_at and item.corrigendum_id is None
                    else:
                        assert (
                            item.closes_at == tender.closes_at and item.corrigendum_id is not None
                        )
                search_count = await session.scalar(text("SELECT count(*) FROM saved_searches"))
                assert search_count == (0 if operation == "rebuilt" else 1)
            elif operation == "rollback12":
                for table in (
                    "notifications",
                    "saved_searches",
                    "alert_watches",
                    "alert_scan_cursors",
                ):
                    assert (
                        await session.scalar(text("SELECT to_regclass(:name)"), {"name": table})
                        is None
                    )
            else:
                raise ValueError("Unknown rehearsal operation")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
