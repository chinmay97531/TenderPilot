import asyncio

from sqlalchemy.engine import Connection

from alembic import context
from app.core.config import Settings
from app.db.models import Base, analysis, assistant, document, requirements, retrieval  # noqa: F401
from app.db.models import account as _account  # noqa: F401
from app.db.models import alerts as _alerts  # noqa: F401
from app.db.models import preparation as _preparation  # noqa: F401
from app.db.models import tender as _tender  # noqa: F401
from app.db.session import create_database_engine, database_url
from app.demo.config import DemoSettings


def run_migrations_offline(settings: Settings) -> None:
    context.configure(
        url=database_url(settings, migration=True),
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online(settings: Settings) -> None:
    engine = create_database_engine(settings, migration=True)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


settings = context.config.attributes.get("settings")
if settings is None:
    settings = Settings()
    demo = DemoSettings.from_env()
    settings.validate_process("migration", isolated_demo=demo is not None)
else:
    settings.validate_process("migration")
if context.is_offline_mode():
    run_migrations_offline(settings)
else:
    asyncio.run(run_migrations_online(settings))
