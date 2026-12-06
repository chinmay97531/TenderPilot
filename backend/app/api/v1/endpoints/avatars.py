from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, Request, Response

from app.accounts.avatar_images import IMAGE_TYPES, MAX_BYTES, AvatarError, prepare_image
from app.accounts.avatars import (
    AvatarView,
    available,
    avatar_view,
    current_key,
    enqueue_removal,
    lock_user,
    read_image,
    replace_avatar,
)
from app.accounts.security import (
    CurrentUser,
    Session,
    configuration,
    protect_write,
    rate_limit,
    reject,
)
from app.core.config import Settings

router = APIRouter(
    prefix="/account/avatar", tags=["account"], dependencies=[Depends(protect_write)]
)
Config = Annotated[Settings, Depends(configuration)]
UploadContract = {
    "requestBody": {
        "required": True,
        "content": {
            media: {"schema": {"type": "string", "format": "binary"}} for media in IMAGE_TYPES
        },
    }
}


@router.get("")
async def read_avatar(principal: CurrentUser, settings: Config) -> AvatarView:
    return await avatar_view(settings, principal.user)


@router.get("/image", response_class=Response, responses={200: {"content": {"image/webp": {}}}})
async def avatar_image(principal: CurrentUser, settings: Config) -> Response:
    key = current_key(principal.user)
    if key is None:
        raise reject(404)
    if not available(settings):
        raise reject(503)
    try:
        image = await anyio.to_thread.run_sync(read_image, settings, key)
    except AvatarError as error:
        raise reject(error.status) from None
    return Response(
        image,
        media_type="image/webp",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.put("", openapi_extra=UploadContract)
async def save_avatar(
    request: Request, principal: CurrentUser, settings: Config, session: Session
) -> AvatarView:
    user_id = principal.user.id
    await rate_limit(request, "avatar_write", str(user_id), count=5)
    if not available(settings):
        raise reject(503)
    media = request.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if media not in IMAGE_TYPES:
        raise reject(415)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BYTES:
            raise reject(413)
        raw.extend(chunk)
    try:
        image = await prepare_image(bytes(raw))
        user = await replace_avatar(session, settings, user_id, image, "custom")
        return await avatar_view(settings, user)
    except AvatarError as exc:
        raise reject(exc.status) from None


@router.delete("")
async def remove_avatar(
    request: Request, principal: CurrentUser, settings: Config, session: Session
) -> AvatarView:
    user_id = principal.user.id
    await rate_limit(request, "avatar_write", str(user_id), count=5)
    user = await lock_user(session, user_id)
    if user is None:
        raise reject()
    enqueue_removal(session, user.avatar_object_key)
    user.avatar_object_key = user.avatar_source = None
    user.avatar_google_checked = True
    await session.commit()
    return await avatar_view(settings, user)
