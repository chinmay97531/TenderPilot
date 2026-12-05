"""Seed and verify upgrade invariants in the release migration rehearsal."""

import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from alembic.config import CommandLine, Config
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db.models.account import BusinessProfile, SavedTender
from app.db.models.preparation import PreparationWorkspace
from app.db.models.requirements import LocalAssessment, RequirementRevision
from app.db.models.tender import Tender, TenderCorrigendum, TenderSource
from app.db.session import create_database_engine

OWNER = UUID("3384bbab-cf1c-4c48-9b35-8ffab6c85050")
OTHER = UUID("3384bbab-cf1c-4c48-9b35-8ffab6c85051")


def rehearsal_settings() -> Settings:
    # Validate in isolation before performing any operation, including Alembic commands.
    dsn = os.environ["TEST_DATABASE_URL"]
    target = make_url(dsn)
    if (
        target.host not in {"127.0.0.1", "::1", "localhost"}
        or target.database != "tenderpilot_test"
        or target.query
    ):
        raise ValueError("This rehearsal requires a disposable loopback tenderpilot_test database")
    return Settings(
        _env_file=None,
        app_env="testing",
        database_url=SecretStr(dsn),
        migration_database_url=SecretStr(dsn),
        database_ssl_mode="disable",
    )


async def run(operation: str, settings: Settings) -> None:
    engine = create_database_engine(settings)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False).begin() as session:
            if operation == "seed":
                source = "synthetic-migration"
                session.add(
                    TenderSource(key=source, name="Synthetic", homepage="https://example.test/")
                )
                await session.flush()
                now = datetime.now(UTC)
                tender_id = uuid4()
                session.add(
                    Tender(
                        id=tender_id,
                        source_key=source,
                        external_id=source,
                        reference_number=source,
                        title="Synthetic tender",
                        official_url="https://example.test/notice.pdf",
                        listing_url="https://example.test/",
                        fingerprint="a" * 64,
                        source_observed_at=now,
                        last_synced_at=now,
                        closes_at=now + timedelta(days=10),
                    )
                )
                await session.flush()
                # This fixture runs before the identity and publication columns exist.
                await session.execute(
                    text(
                        "INSERT INTO tender_documents (id,tender_id,title,url) "
                        "VALUES (:id,:tender,'Synthetic notice','https://example.test/notice.pdf')"
                    ),
                    {"id": uuid4(), "tender": tender_id},
                )
                await session.execute(
                    text(
                        "INSERT INTO users (id,email,full_name,password_hash) "
                        "VALUES (:id,:email,'Synthetic','unused')"
                    ),
                    [{"id": ident, "email": f"{ident}@example.test"} for ident in (OWNER, OTHER)],
                )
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
                if operation != "rollback13":
                    assert (
                        await session.scalar(text("SELECT count(google_subject) FROM users")) == 0
                    )
                    assert (
                        await session.scalar(
                            text("SELECT assistant_searchable FROM tender_documents")
                        )
                        is False
                    )
                    assert await session.scalar(text("SELECT count(*) FROM viewed_tenders")) == 0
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
    settings = rehearsal_settings()
    if sys.argv[1] == "alembic":
        cli = CommandLine()
        options = cli.parser.parse_args(sys.argv[2:])
        cli.run_cmd(
            Config("alembic.ini", cmd_opts=options, attributes={"settings": settings}), options
        )
    else:
        asyncio.run(run(sys.argv[1], settings))
