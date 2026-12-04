import ssl
from collections.abc import AsyncIterator
from typing import Any

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings


def database_url(settings: Settings, *, migration: bool = False) -> URL:
    migration_url = settings.migration_database_url if migration else None
    secret = migration_url or settings.database_url
    if secret is None:
        raise ValueError("Set DATABASE_URL before starting the API or running migrations")

    try:
        url = make_url(secret.get_secret_value())
    except (ArgumentError, ValueError):
        raise ValueError("Invalid PostgreSQL connection URL") from None

    if migration_url is None:
        if settings.db_user is not None:
            url = url.set(username=settings.db_user)
        if settings.db_password is not None:
            url = url.set(password=settings.db_password.get_secret_value())

    if url.drivername not in {"postgres", "postgresql", "postgresql+asyncpg"}:
        raise ValueError("Use a PostgreSQL URL with the asyncpg driver")
    return url.set(drivername="postgresql+asyncpg")


def create_database_engine(settings: Settings, *, migration: bool = False) -> AsyncEngine:
    url = database_url(settings, migration=migration)
    mode = settings.database_ssl_mode or url.query.get("sslmode")
    root_cert = settings.database_ssl_root_cert or url.query.get("sslrootcert")
    url = url.difference_update_query(["sslmode", "sslrootcert"])

    connect_args: dict[str, Any] = {
        "timeout": settings.db_connect_timeout,
        "server_settings": {"timezone": "UTC"},
    }
    if mode in ("verify-ca", "verify-full"):
        if root_cert is not None and not isinstance(root_cert, str):
            raise ValueError("Specify one PostgreSQL root certificate")
        context = ssl.create_default_context(cafile=root_cert)
        context.check_hostname = mode == "verify-full"
        connect_args["ssl"] = context
    elif mode in ("disable", "allow", "prefer", "require"):
        connect_args["ssl"] = mode
    elif mode is not None:
        raise ValueError("Invalid PostgreSQL SSL mode")

    if not migration:
        connect_args["command_timeout"] = settings.db_query_timeout

    if migration or settings.database_pool_mode == "null":
        return create_async_engine(
            url, connect_args=connect_args, poolclass=NullPool, hide_parameters=True
        )
    return create_async_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        hide_parameters=True,
    )


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessions: async_sessionmaker[AsyncSession] = request.app.state.sessions
    async with sessions() as session:
        yield session


async def check_database(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
