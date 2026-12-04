import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from typing import Annotated
from uuid import UUID

import anyio
import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response
from redis.exceptions import RedisError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models.account import UsedRefresh, User, UserSession
from app.db.session import get_session

ACCESS = "tp_access"
REFRESH = "tp_refresh"
ISSUER = "tenderpilot"
AUDIENCE = "tenderpilot-account"
HASHER = PasswordHasher(type=Type.ID)
DUMMY_HASH = HASHER.hash(token_urlsafe(24))
HASH_LIMIT = anyio.CapacityLimiter(4)
Session = Annotated[AsyncSession, Depends(get_session)]


def reject(code: int = 401) -> HTTPException:
    return HTTPException(code, headers={"Cache-Control": "private, no-store"})


def configuration(request: Request) -> Settings:
    request.state.private_response = True
    settings: Settings = request.app.state.settings
    signing_key(settings)
    return settings


def signing_key(settings: Settings) -> bytes:
    value = settings.auth_signing_key
    if value is None or not re.fullmatch(r"(?:[0-9a-f]{2}){32,64}", value.get_secret_value()):
        raise reject(503)
    return bytes.fromhex(value.get_secret_value())


def protect_write(request: Request, settings: Annotated[Settings, Depends(configuration)]) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    origin = request.headers.get("origin")
    if origin not in settings.cors_origins or request.headers.get("sec-fetch-site") == "cross-site":
        raise reject(403)
    if settings.app_env == "production" and not origin.startswith("https://"):
        raise reject(403)


async def rate_limit(
    request: Request, operation: str, subject: str = "", *, count: int = 8
) -> None:
    peer = request.client.host if request.client else "unknown"
    # The deployment proxy should preserve the trusted client address; never take it
    # from an arbitrary browser-supplied forwarded header.
    pairs = [(peer, 100)]
    if subject:
        pairs.append((subject, count))
    elif count != 8:
        pairs[0] = (peer, count)
    try:
        for bucket, limit in pairs:
            key = f"tp:auth:{operation}:{digest(bucket)}"
            value = await request.app.state.cache.eval(
                "local n=redis.call('INCR',KEYS[1]); "
                "if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",
                1,
                key,
            )
            if int(value) > limit:
                raise HTTPException(
                    429, headers={"Retry-After": "60", "Cache-Control": "private, no-store"}
                )
    except RedisError:
        raise reject(503) from None


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


async def make_hash(value: str) -> str:
    return await anyio.to_thread.run_sync(HASHER.hash, value, limiter=HASH_LIMIT)


async def verifies(password: str, stored: str) -> bool:
    try:
        return await anyio.to_thread.run_sync(HASHER.verify, stored, password, limiter=HASH_LIMIT)
    except (VerificationError, InvalidHashError):
        return False


def access_token(settings: Settings, user_id: UUID, session_id: UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "typ": "access",
            "sub": str(user_id),
            "sid": str(session_id),
            "iat": now,
            "exp": now + timedelta(seconds=settings.auth_access_seconds),
        },
        signing_key(settings),
        algorithm="HS256",
    )


@dataclass(frozen=True)
class Principal:
    user: User
    session_id: UUID


async def identify(request: Request, session: Session) -> Principal:
    settings = configuration(request)
    token = request.cookies.get(ACCESS)
    if not token or len(token) > 2048:
        raise reject()
    try:
        claims = jwt.decode(
            token,
            signing_key(settings),
            algorithms=["HS256"],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["exp", "iat", "iss", "aud", "typ", "sub", "sid"]},
        )
        if claims["typ"] != "access":
            raise reject()
        session_id, user_id = UUID(claims["sid"]), UUID(claims["sub"])
    except (jwt.InvalidTokenError, TypeError, ValueError, AttributeError):
        raise reject() from None
    user = await session.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            User.id == user_id,
            User.status == "active",
            UserSession.id == session_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    if user is None:
        raise reject()
    return Principal(user, session_id)


CurrentUser = Annotated[Principal, Depends(identify)]


def cookies(response: Response, settings: Settings, session: UserSession, raw: str) -> None:
    secure = settings.app_env == "production"
    response.set_cookie(
        ACCESS,
        access_token(settings, session.user_id, session.id),
        max_age=settings.auth_access_seconds,
        secure=secure,
        httponly=True,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        REFRESH,
        f"{session.id}.{raw}",
        max_age=max(0, int((session.expires_at - datetime.now(UTC)).total_seconds())),
        secure=secure,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_cookies(response: Response, settings: Settings) -> None:
    for name in (ACCESS, REFRESH):
        response.delete_cookie(
            name, path="/", httponly=True, secure=settings.app_env == "production", samesite="lax"
        )


async def open_session(
    session: AsyncSession, settings: Settings, user: User
) -> tuple[UserSession, str]:
    now = datetime.now(UTC)
    raw = token_urlsafe(32)
    record = UserSession(
        user_id=user.id,
        refresh_hash=digest(raw),
        expires_at=now + timedelta(days=settings.auth_session_days),
    )
    user.last_login_at = now
    session.add(record)
    await session.flush()
    return record, raw


async def refresh_record(session: AsyncSession, raw: str | None) -> tuple[UserSession | None, str]:
    try:
        ident, value = (raw or "").split(".", 1)
        session_id = UUID(ident)
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", value):
            raise ValueError
    except ValueError:
        return None, ""
    record = await session.scalar(
        select(UserSession).where(UserSession.id == session_id).with_for_update()
    )
    now = datetime.now(UTC)
    if record is None or record.revoked_at is not None or record.expires_at <= now:
        return None, ""
    fingerprint = digest(value)
    if not compare_digest(record.refresh_hash, fingerprint):
        if await session.get(UsedRefresh, (record.id, fingerprint)) is not None:
            record.revoked_at = now
        return None, ""
    user = await session.get(User, record.user_id)
    if user is None or user.status != "active":
        return None, ""
    session.add(UsedRefresh(session_id=record.id, digest=fingerprint))
    token = token_urlsafe(32)
    record.refresh_hash, record.last_seen_at = digest(token), now
    return record, token


async def revoke_all(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
