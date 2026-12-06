import re
from datetime import UTC, datetime
from secrets import compare_digest, token_urlsafe
from typing import Annotated
from urllib.parse import unquote, urlencode, urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.accounts.avatars import available, import_google_avatar
from app.accounts.google import authorization_url, exchange
from app.accounts.schemas import Confirmation
from app.accounts.security import (
    CurrentUser,
    Session,
    configuration,
    cookies,
    digest,
    identify,
    open_session,
    protect_write,
    rate_limit,
    reject,
    verifies,
)
from app.core.config import Settings
from app.db.models.account import User

avatar_router = APIRouter(prefix="/account/avatar", tags=["account"])
router = APIRouter(prefix="/auth/google", tags=["account"])
Config = Annotated[Settings, Depends(configuration)]
COOKIE = "tp_google_state"
STATE = re.compile(r"[A-Za-z0-9_-]{43}")
TTL = 600


class Flow(BaseModel):
    nonce: str
    verifier: str
    destination: str
    user_id: UUID | None = None
    session_id: UUID | None = None
    restore_avatar: bool = False


def destination(value: str) -> str:
    decoded = unquote(value)
    if (
        not value.startswith("/")
        or decoded.startswith("//")
        or not decoded.startswith("/")
        or "\\" in decoded
        or any(ord(char) < 32 or ord(char) == 127 for char in decoded)
        or urlsplit(decoded).netloc
        or len(value) > 800
    ):
        return "/account"
    return value


def require_enabled(settings: Settings) -> None:
    if (
        not settings.google_client_id
        or not settings.google_client_secret
        or not settings.cors_origins
    ):
        raise reject(404)


def response_for(settings: Settings, target: str) -> RedirectResponse:
    response = RedirectResponse(target, status_code=303, headers={"Referrer-Policy": "no-referrer"})
    response.delete_cookie(
        COOKIE,
        path="/api/workspace/auth/google",
        httponly=True,
        samesite="lax",
        secure=settings.cors_origins[0].startswith("https://"),
    )
    return response


@router.get("/status")
async def status(settings: Config) -> dict[str, bool]:
    return {
        "available": bool(
            settings.google_client_id and settings.google_client_secret and settings.cors_origins
        ),
    }


async def start_flow(request: Request, response: Response, settings: Settings, flow: Flow) -> str:
    state = token_urlsafe(32)
    try:
        await request.app.state.cache.set(
            "tp:google:" + digest(state), flow.model_dump_json(), ex=TTL
        )
    except RedisError:
        raise reject(503) from None
    response.set_cookie(
        COOKIE,
        state,
        max_age=TTL,
        httponly=True,
        samesite="lax",
        secure=settings.cors_origins[0].startswith("https://"),
        path="/api/workspace/auth/google",
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return authorization_url(settings, state, flow.nonce, flow.verifier)


@router.get("/start")
async def start(request: Request, settings: Config, next: str = "/account") -> RedirectResponse:
    require_enabled(settings)
    await rate_limit(request, "google_start", count=30)
    flow = Flow(nonce=token_urlsafe(32), verifier=token_urlsafe(48), destination=destination(next))
    response = RedirectResponse("/", status_code=303)
    response.headers["Location"] = await start_flow(request, response, settings, flow)
    return response


@router.post("/link", dependencies=[Depends(protect_write)])
async def link(
    request: Request, response: Response, settings: Config, user: CurrentUser, body: Confirmation
) -> dict[str, str]:
    require_enabled(settings)
    await rate_limit(request, "google_link", str(user.user.id), count=5)
    if user.user.google_subject or not await verifies(
        body.current_password.get_secret_value(), user.user.password_hash
    ):
        raise reject(403)
    flow = Flow(
        nonce=token_urlsafe(32),
        verifier=token_urlsafe(48),
        destination="/account/settings",
        user_id=user.user.id,
        session_id=user.session_id,
    )
    return {"authorization_url": await start_flow(request, response, settings, flow)}


@avatar_router.post("/restore-google", dependencies=[Depends(protect_write)])
async def restore_google(
    request: Request, response: Response, settings: Config, principal: CurrentUser
) -> dict[str, str]:
    require_enabled(settings)
    if not available(settings):
        raise reject(503)
    if not principal.user.google_subject:
        raise reject(409)
    await rate_limit(request, "avatar_write", str(principal.user.id), count=5)
    flow = Flow(
        nonce=token_urlsafe(32),
        verifier=token_urlsafe(48),
        destination="/account/settings",
        user_id=principal.user.id,
        session_id=principal.session_id,
        restore_avatar=True,
    )
    return {"authorization_url": await start_flow(request, response, settings, flow)}


@router.get("/callback")
async def callback(
    request: Request, settings: Config, session: Session, state: str = "", code: str = ""
) -> RedirectResponse:
    require_enabled(settings)
    await rate_limit(request, "google_callback", count=30)
    failure = response_for(settings, "/account/login?google=failed")
    cookie = request.cookies.get(COOKIE, "")
    if (
        not STATE.fullmatch(state)
        or not STATE.fullmatch(cookie)
        or not compare_digest(state, cookie)
    ):
        return failure
    try:
        raw = await request.app.state.cache.getdel("tp:google:" + digest(state))
    except RedisError:
        raise reject(503) from None
    if not raw:
        return failure
    try:
        flow = Flow.model_validate_json(raw)
    except ValidationError:
        return failure
    failure = response_for(
        settings, "/account/login?" + urlencode({"google": "failed", "next": flow.destination})
    )
    if flow.restore_avatar:
        failure = response_for(settings, "/account/settings?avatar=authorization-failed")
    if not code or len(code) > 2048 or request.query_params.get("error"):
        return failure
    try:
        identity = await exchange(settings, code, flow.nonce, flow.verifier)
    except ValueError:
        return failure

    if flow.restore_avatar:
        try:
            principal = await identify(request, session)
        except HTTPException:
            return failure
        if (
            principal.user.id != flow.user_id
            or principal.session_id != flow.session_id
            or principal.user.google_subject != identity.sub
        ):
            return failure
        result = await import_google_avatar(
            session, settings, principal.user.id, identity, restore=True
        )
        return response_for(settings, "/account/settings?avatar=" + result)

    if flow.user_id:
        try:
            async with session.begin():
                principal = await identify(request, session)
                if principal.user.id != flow.user_id or principal.session_id != flow.session_id:
                    return failure
                linking_user = await session.scalar(
                    select(User)
                    .where(User.id == flow.user_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                if (
                    linking_user is None
                    or linking_user.google_subject
                    or linking_user.email != identity.email
                ):
                    return failure
                linking_user.google_subject = identity.sub
                linking_user.verified_at = linking_user.verified_at or datetime.now(UTC)
            await import_google_avatar(session, settings, flow.user_id, identity)
            return response_for(settings, "/account/settings")
        except (IntegrityError, HTTPException):
            return failure

    async with session.begin():
        user = await session.scalar(
            select(User).where(User.google_subject == identity.sub).with_for_update()
        )
        if user is None:
            user = await session.scalar(
                insert(User)
                .values(
                    email=identity.email,
                    full_name=identity.name or identity.email[:120],
                    password_hash="google-only",
                    google_subject=identity.sub,
                    verified_at=datetime.now(UTC),
                )
                .on_conflict_do_nothing()
                .returning(User)
            )
            if user is None:
                user = await session.scalar(
                    select(User).where(User.google_subject == identity.sub).with_for_update()
                )
        if user is None or user.status != "active":
            return failure
        record, token = await open_session(session, settings, user)
    response = response_for(settings, destination(flow.destination))
    cookies(response, settings, record, token)
    await import_google_avatar(session, settings, user.id, identity)
    return response
