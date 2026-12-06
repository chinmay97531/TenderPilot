from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.accounts.avatars import enqueue_removal, lock_user
from app.accounts.recovery import consume, issue
from app.accounts.schemas import (
    AccountEdit,
    AccountView,
    Acknowledgment,
    Confirmation,
    EmailRequest,
    Login,
    PasswordChange,
    PasswordReset,
    Register,
    SessionView,
    TokenRequest,
)
from app.accounts.security import (
    DUMMY_HASH,
    HASHER,
    REFRESH,
    CurrentUser,
    Session,
    clear_cookies,
    configuration,
    cookies,
    identify,
    make_hash,
    open_session,
    protect_write,
    rate_limit,
    refresh_record,
    reject,
    revoke_all,
    verifies,
)
from app.core.config import Settings
from app.db.models.account import User, UserSession

router = APIRouter(prefix="/auth", tags=["account"], dependencies=[Depends(protect_write)])
Config = Annotated[Settings, Depends(configuration)]


@router.post("/register", status_code=202)
async def register(
    request: Request, body: Register, session: Session, settings: Config
) -> Acknowledgment:
    if settings.app_env == "production":
        raise reject(403)
    await rate_limit(request, "register", body.email, count=5)
    password = await make_hash(body.password.get_secret_value())
    async with session.begin():
        user = await session.scalar(
            insert(User)
            .values(
                email=body.email,
                password_hash=password,
                full_name=body.full_name,
                account_type=body.account_type,
            )
            .on_conflict_do_nothing(index_elements=[User.email])
            .returning(User)
        )
        if user is not None:
            await issue(session, settings, user, "verify")
    return Acknowledgment()


@router.post("/login")
async def login(
    request: Request, response: Response, body: Login, session: Session, settings: Config
) -> AccountView:
    await rate_limit(request, "login", body.email)
    async with session.begin():
        user = await session.scalar(select(User).where(User.email == body.email).with_for_update())
        raw = body.password.get_secret_value()
        if (
            not await verifies(
                raw,
                user.password_hash if user and user.password_hash != "google-only" else DUMMY_HASH,
            )
            or user is None
            or user.status != "active"
        ):
            raise reject()
        if HASHER.check_needs_rehash(user.password_hash):
            user.password_hash = await make_hash(raw)
        record, key = await open_session(session, settings, user)
    cookies(response, settings, record, key)
    return AccountView.model_validate(user)


@router.post("/refresh")
async def refresh(
    request: Request, response: Response, session: Session, settings: Config
) -> Acknowledgment:
    await rate_limit(request, "refresh", count=90)
    async with session.begin():
        row, key = await refresh_record(session, request.cookies.get(REFRESH))
    if row is None:
        raise reject()
    cookies(response, settings, row, key)
    return Acknowledgment()


@router.post("/logout")
async def logout(
    request: Request, response: Response, session: Session, settings: Config
) -> Acknowledgment:
    await rate_limit(request, "logout")
    async with session.begin():
        row, _ = await refresh_record(session, request.cookies.get(REFRESH))
        if row is None and request.cookies.get("tp_access"):
            try:
                principal = await identify(request, session)
                row = await session.get(UserSession, principal.session_id, with_for_update=True)
            except HTTPException:
                pass
        if row is not None:
            row.revoked_at = datetime.now(UTC)
    clear_cookies(response, settings)
    return Acknowledgment()


@router.get("/me")
async def me(principal: CurrentUser) -> AccountView:
    return AccountView.model_validate(principal.user)


@router.patch("/me")
async def edit(body: AccountEdit, principal: CurrentUser, session: Session) -> AccountView:
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(principal.user, key, value)
    await session.commit()
    return AccountView.model_validate(principal.user)


@router.delete("/me")
async def delete_account(
    request: Request,
    response: Response,
    body: Confirmation,
    principal: CurrentUser,
    session: Session,
    settings: Config,
) -> Acknowledgment:
    await rate_limit(request, "delete_account", str(principal.user.id))
    if not await verifies(body.current_password.get_secret_value(), principal.user.password_hash):
        raise reject()
    user = await lock_user(session, principal.user.id)
    if user is None:
        raise reject()
    enqueue_removal(session, user.avatar_object_key)
    await session.delete(user)
    await session.commit()
    clear_cookies(response, settings)
    return Acknowledgment()


@router.get("/sessions")
async def sessions(principal: CurrentUser, session: Session) -> list[SessionView]:
    rows = await session.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == principal.user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(UTC),
        )
        .order_by(UserSession.last_seen_at.desc())
        .limit(50)
    )
    return [SessionView.model_validate(item) for item in rows]


@router.delete("/sessions/{session_id}")
async def revoke(
    session_id: UUID, principal: CurrentUser, session: Session, response: Response, settings: Config
) -> Acknowledgment:
    row = await session.scalar(
        select(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == principal.user.id,
        )
        .with_for_update()
    )
    if row is None:
        raise reject(404)
    row.revoked_at = datetime.now(UTC)
    await session.commit()
    if row.id == principal.session_id:
        clear_cookies(response, settings)
    return Acknowledgment()


@router.post("/change-password")
async def change_password(
    request: Request,
    response: Response,
    body: PasswordChange,
    principal: CurrentUser,
    session: Session,
    settings: Config,
) -> Acknowledgment:
    await rate_limit(request, "change_password", str(principal.user.id))
    user = await session.scalar(
        select(User)
        .where(User.id == principal.user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None or not await verifies(
        body.current_password.get_secret_value(), user.password_hash
    ):
        raise reject()
    user.password_hash = await make_hash(body.password.get_secret_value())
    await revoke_all(session, user.id)
    await session.commit()
    clear_cookies(response, settings)
    return Acknowledgment()


async def send_action(
    request: Request, body: EmailRequest, session: Session, settings: Settings, kind: str
) -> Acknowledgment:
    if settings.app_env == "production":
        raise reject(503)
    await rate_limit(request, kind, body.email, count=4)
    async with session.begin():
        user = await session.scalar(
            select(User).where(User.email == body.email, User.status == "active")
        )
        if user and (kind == "reset" or user.verified_at is None):
            await issue(session, settings, user, kind)
    return Acknowledgment()


@router.post("/forgot-password", status_code=202)
async def forgot(
    request: Request, body: EmailRequest, session: Session, settings: Config
) -> Acknowledgment:
    return await send_action(request, body, session, settings, "reset")


@router.post("/resend-verification", status_code=202)
async def resend(
    request: Request, body: EmailRequest, session: Session, settings: Config
) -> Acknowledgment:
    return await send_action(request, body, session, settings, "verify")


@router.post("/verify-email")
async def verify(request: Request, body: TokenRequest, session: Session) -> Acknowledgment:
    await rate_limit(request, "verify_token", count=30)
    async with session.begin():
        user = await consume(session, body.token.get_secret_value(), "verify")
        if user is None or user.status != "active":
            raise reject(400)
        user.verified_at = datetime.now(UTC)
    return Acknowledgment()


@router.post("/reset-password")
async def reset(request: Request, body: PasswordReset, session: Session) -> Acknowledgment:
    await rate_limit(request, "reset_token", count=24)
    async with session.begin():
        user = await consume(session, body.token.get_secret_value(), "reset")
        if user is None or user.status != "active":
            raise reject(400)
        user.password_hash = await make_hash(body.password.get_secret_value())
        await revoke_all(session, user.id)
    return Acknowledgment()
