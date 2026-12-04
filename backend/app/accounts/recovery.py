"""One-time account actions and an optional local operator-only delivery sink."""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

from anyio import to_thread
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.security import digest
from app.core.config import Settings
from app.db.models.account import AccountToken, User

ROOT = Path(__file__).resolve().parents[3] / "local-data"


def spool(email: str, kind: str, raw: str) -> None:
    target = ROOT / "account-outbox"
    if target.resolve() != target:
        raise OSError("Outbox must be in the local workspace")
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.stat().st_mode & 0o077:
        raise OSError("Account outbox must be operator-only")
    fd = os.open(target / f"{uuid4()}.json", os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump({"email": email, "kind": kind, "token": raw}, file)


async def issue(session: AsyncSession, settings: Settings, user: User, kind: str) -> None:
    if settings.app_env != "development" or not settings.auth_dev_outbox:
        return
    # Lock the account so concurrent resend and reset requests use a single active token.
    await session.execute(select(User.id).where(User.id == user.id).with_for_update())
    await session.execute(
        delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.kind == kind)
    )
    raw = token_urlsafe(32)
    expires = datetime.now(UTC) + (timedelta(minutes=30) if kind == "reset" else timedelta(days=1))
    session.add(AccountToken(user_id=user.id, kind=kind, digest=digest(raw), expires_at=expires))
    await session.flush()
    await to_thread.run_sync(spool, user.email, kind, raw)


async def consume(session: AsyncSession, raw: str, kind: str) -> User | None:
    if len(raw) != 43:
        return None
    # Single-use DELETE ... RETURNING serializes repeated submissions.
    user_id = await session.scalar(
        delete(AccountToken)
        .where(
            AccountToken.digest == digest(raw),
            AccountToken.kind == kind,
            AccountToken.expires_at > datetime.now(UTC),
        )
        .returning(AccountToken.user_id)
    )
    return await session.get(User, user_id) if user_id is not None else None
