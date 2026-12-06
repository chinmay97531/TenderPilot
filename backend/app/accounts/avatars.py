"""Account avatar state and private S3 lifecycle."""

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

import anyio
from botocore.exceptions import BotoCoreError, ClientError  # type: ignore[import-untyped]
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.accounts.avatar_images import AvatarError, google_image
from app.accounts.google import GoogleIdentity, picture_url
from app.core.config import Settings
from app.db.models.account import AvatarCleanup, User
from app.services.document_storage import DocumentError
from app.services.s3_storage import S3Storage

Source = Literal["google", "custom"]
ImportResult = Literal[
    "restored", "skipped", "no-photo", "profile-failed", "download-failed", "storage-failed"
]
UUID_PATTERN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
KEY = re.compile(rf"avatars/{UUID_PATTERN}/{UUID_PATTERN}\.webp")
STAGING_GRACE = timedelta(minutes=15)
MAX_STORED_BYTES = 1024 * 1024
IMMEDIATE_CLEANUP_SECONDS = 3
logger = logging.getLogger(__name__)


class AvatarView(BaseModel):
    user_id: UUID
    source: Source | None = None
    url: str | None = None
    expires_at: datetime | None = None
    image_version: UUID | None = None
    google_linked: bool
    storage_available: bool


def available(settings: Settings) -> bool:
    return bool(settings.aws_s3_bucket and settings.aws_region)


class S3AvatarStorage(S3Storage):
    @staticmethod
    def checked(key: str) -> str:
        if not KEY.fullmatch(key):
            raise AvatarError(503)
        return key

    def put(self, key: str, image: bytes) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=self.checked(key),
            Body=image,
            ContentLength=len(image),
            ContentType="image/webp",
            CacheControl="private, no-store",
            IfNoneMatch="*",
        )

    def signed(self, key: str) -> str:
        url: str = self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": self.checked(key)},
            ExpiresIn=self.expiry,
        )
        return url

    def read(self, key: str) -> bytes:
        result = self.client.get_object(Bucket=self.bucket, Key=self.checked(key))
        body = result["Body"]
        try:
            size = result["ContentLength"]
            if result.get("ContentType") != "image/webp" or not 12 <= size <= MAX_STORED_BYTES:
                raise AvatarError(503)
            image: bytes = body.read(size + 1)
            if len(image) != size or image[:4] != b"RIFF" or image[8:12] != b"WEBP":
                raise AvatarError(503)
            return image
        finally:
            body.close()

    def remove(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self.checked(key))


def upload(settings: Settings, key: str, raw: bytes) -> None:
    try:
        S3AvatarStorage(settings).put(key, raw)
    except (DocumentError, BotoCoreError, ClientError) as error:
        fields = {"error_type": type(error).__name__}
        if isinstance(error, ClientError):
            code = error.response.get("Error", {}).get("Code")
            if code in ("AccessDenied", "NoSuchBucket", "InvalidAccessKeyId", "ExpiredToken"):
                fields["aws_code"] = code
        logger.warning("avatar.upload_failed", extra={"event_fields": fields})
        raise AvatarError(503) from None


def read_image(settings: Settings, key: str) -> bytes:
    try:
        return S3AvatarStorage(settings).read(key)
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        if code in ("NoSuchKey", "NotFound", "404"):
            logger.warning("avatar.read_missing")
            raise AvatarError(404) from None
        logger.warning(
            "avatar.read_unavailable",
            extra={
                "event_fields": {
                    "error_type": type(error).__name__,
                    "access_denied": code == "AccessDenied",
                }
            },
        )
        raise AvatarError(503) from None
    except (BotoCoreError, DocumentError, AvatarError) as error:
        logger.warning(
            "avatar.read_unavailable", extra={"event_fields": {"error_type": type(error).__name__}}
        )
        raise AvatarError(503) from None


def current_key(user: User) -> str | None:
    key = user.avatar_object_key
    if key and key.startswith(f"avatars/{user.id}/") and KEY.fullmatch(key):
        return key
    return None


def sign(settings: Settings, key: str) -> str:
    return S3AvatarStorage(settings).signed(key)


async def avatar_view(settings: Settings, user: User) -> AvatarView:
    source: Source | None = None
    if user.avatar_source == "google":
        source = "google"
    elif user.avatar_source == "custom":
        source = "custom"
    view = AvatarView(
        user_id=user.id,
        source=source,
        google_linked=user.google_linked,
        storage_available=available(settings),
    )
    key = current_key(user)
    if not (view.storage_available and key):
        return view
    view.image_version = UUID(key.rsplit("/", 1)[1].removesuffix(".webp"))
    try:
        expiry = datetime.now(UTC) + timedelta(seconds=settings.s3_presigned_url_expiry)
        view.url = await anyio.to_thread.run_sync(sign, settings, key)
        view.expires_at = expiry
    except (AvatarError, DocumentError, BotoCoreError, ClientError):
        logger.warning("avatar.sign_unavailable")
    return view


async def lock_user(session: AsyncSession, user_id: UUID) -> User | None:
    row: User | None = await session.scalar(
        select(User)
        .where(User.id == user_id, User.status == "active")
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return row


def enqueue_removal(session: AsyncSession, key: str | None) -> None:
    if key is not None:
        session.add(AvatarCleanup(object_key=key, not_before=datetime.now(UTC)))


async def replace_avatar(
    session: AsyncSession,
    settings: Settings,
    user_id: UUID,
    raw: bytes,
    source: Source,
    *,
    google_subject: str | None = None,
    only_if_empty: bool = False,
) -> User:
    if not available(settings):
        raise AvatarError(503)
    key = f"avatars/{user_id}/{uuid4()}.webp"
    session.add(AvatarCleanup(object_key=key, not_before=datetime.now(UTC) + STAGING_GRACE))
    await session.commit()
    await anyio.to_thread.run_sync(upload, settings, key, raw)
    # Lock the staging record before promotion so cleanup cannot race this write.
    staging = await session.get(AvatarCleanup, key, with_for_update=True)
    user = await lock_user(session, user_id)
    if staging is None or user is None:
        raise AvatarError(409)
    if source == "google" and (
        user.google_subject != google_subject or (only_if_empty and user.avatar_object_key)
    ):
        raise AvatarError(409)
    previous = current_key(user)
    enqueue_removal(session, previous)
    user.avatar_object_key = key
    user.avatar_source = source
    user.avatar_google_checked = True
    await session.delete(staging)
    await session.commit()
    if previous is not None:
        await try_cleanup_previous(settings, session, previous)
    return user


async def import_google_avatar(
    session: AsyncSession,
    settings: Settings,
    user_id: UUID,
    identity: GoogleIdentity,
    *,
    restore: bool = False,
) -> ImportResult:
    if not available(settings):
        return "storage-failed"
    failure: ImportResult = "storage-failed"
    try:
        if not restore:
            user = await lock_user(session, user_id)
            if user is None or user.avatar_google_checked or user.avatar_object_key:
                await session.rollback()
                return "skipped"
            user.avatar_google_checked = True
            await session.commit()
        failure = "profile-failed"
        picture = await picture_url(identity)
        if not picture:
            return "no-photo"
        failure = "download-failed"
        raw = await google_image(picture)
        failure = "storage-failed"
        await replace_avatar(
            session,
            settings,
            user_id,
            raw,
            "google",
            google_subject=identity.sub,
            only_if_empty=not restore,
        )
        return "restored"
    except (AvatarError, SQLAlchemyError) as error:
        try:
            await session.rollback()
        except SQLAlchemyError:
            pass
        logger.warning(
            "avatar.google_import_unavailable",
            extra={"event_fields": {"stage": failure, "error_type": type(error).__name__}},
        )
        return failure


def delete_image(settings: Settings, key: str) -> None:
    S3AvatarStorage(settings).remove(key)


async def cleanup_row(settings: Settings, session: AsyncSession, row: AvatarCleanup) -> None:
    if not KEY.fullmatch(row.object_key):
        logger.warning("avatar.cleanup_invalid_key")
    elif not await session.scalar(select(User.id).where(User.avatar_object_key == row.object_key)):
        try:
            await anyio.to_thread.run_sync(
                delete_image, settings, row.object_key, abandon_on_cancel=True
            )
        except (BotoCoreError, ClientError, DocumentError) as error:
            row.not_before = datetime.now(UTC) + STAGING_GRACE
            fields = {"error_type": type(error).__name__}
            if (
                isinstance(error, ClientError)
                and error.response.get("Error", {}).get("Code") == "AccessDenied"
            ):
                fields["aws_code"] = "AccessDenied"
            logger.warning("avatar.cleanup_unavailable", extra={"event_fields": fields})
            return
    await session.delete(row)


async def try_cleanup_previous(settings: Settings, session: AsyncSession, key: str) -> None:
    # The replacement and queue entry are already committed. A separate transaction keeps
    # a cleanup failure from expiring the new avatar's account state or reverting the write.
    cleanup_sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    try:
        with anyio.move_on_after(IMMEDIATE_CLEANUP_SECONDS):
            async with cleanup_sessions.begin() as cleanup:
                row = await cleanup.scalar(
                    select(AvatarCleanup)
                    .where(AvatarCleanup.object_key == key)
                    .with_for_update(skip_locked=True)
                )
                if row is not None:
                    await cleanup_row(settings, cleanup, row)
    except SQLAlchemyError:
        logger.warning("avatar.cleanup_queue_unavailable")


async def clean_avatars(settings: Settings, sessions: async_sessionmaker[AsyncSession]) -> None:
    for _ in range(8):
        async with sessions.begin() as session:
            row = await session.scalar(
                select(AvatarCleanup)
                .where(AvatarCleanup.not_before <= datetime.now(UTC))
                .order_by(AvatarCleanup.not_before)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if row is None:
                return
            await cleanup_row(settings, session, row)
