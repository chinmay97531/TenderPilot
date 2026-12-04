from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.accounts.profile import ProfileData, ProfileUpdate, ProfileView, profile_view
from app.accounts.schemas import Acknowledgment
from app.accounts.security import CurrentUser, Session, protect_write, reject
from app.db.models.account import BusinessProfile, User

router = APIRouter(
    prefix="/business-profile", tags=["business profile"], dependencies=[Depends(protect_write)]
)


def view(record: BusinessProfile | None) -> ProfileView:
    if record is None:
        return profile_view(ProfileData())
    return profile_view(
        ProfileData.model_validate(record.data), record.id, record.version, record.updated_at
    )


@router.get("")
async def get_profile(principal: CurrentUser, session: Session) -> ProfileView:
    return view(
        await session.scalar(
            select(BusinessProfile).where(BusinessProfile.user_id == principal.user.id)
        )
    )


@router.put("")
async def put_profile(body: ProfileUpdate, principal: CurrentUser, session: Session) -> ProfileView:
    await session.execute(select(User.id).where(User.id == principal.user.id).with_for_update())
    row = await session.scalar(
        select(BusinessProfile)
        .where(BusinessProfile.user_id == principal.user.id)
        .with_for_update()
    )
    data = body.data.model_dump(mode="json")
    if row is None:
        if body.version != 0:
            raise reject(409)
        row = BusinessProfile(user_id=principal.user.id, data=data)
        session.add(row)
    elif body.version != row.version:
        raise reject(409)
    elif row.data != data:
        row.data, row.version = data, row.version + 1
    await session.flush()
    # SQL defaults/onupdate values can be expired in the async session.
    await session.refresh(row)
    await session.commit()
    return view(row)


@router.delete("")
async def delete_profile(principal: CurrentUser, session: Session) -> Acknowledgment:
    await session.execute(select(User.id).where(User.id == principal.user.id).with_for_update())
    row = await session.scalar(
        select(BusinessProfile).where(BusinessProfile.user_id == principal.user.id)
    )
    if row is not None:
        await session.delete(row)
    await session.commit()
    return Acknowledgment()
