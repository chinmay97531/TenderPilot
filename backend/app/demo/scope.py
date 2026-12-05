from uuid import UUID, uuid5

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.account import User
from app.db.models.tender import Tender, TenderDocument

SOURCE = "synthetic-judge-demo"
NAMESPACE = UUID("f33bc76a-090e-4696-bbd0-aedc55a04429")
TENDER = uuid5(NAMESPACE, "tender")
OWNER = uuid5(NAMESPACE, "owner")
OTHER = uuid5(NAMESPACE, "other")
REVIEWER = uuid5(NAMESPACE, "reviewer")
NOTICE = uuid5(NAMESPACE, "notice")
AMENDMENT = uuid5(NAMESPACE, "amendment")
OWNER_EMAIL = "bidder@synthetic.example"
OTHER_EMAIL = "bidder-two@synthetic.example"
REVIEWER_EMAIL = "reviewer@synthetic.example"


async def isolated(session: AsyncSession) -> bool:
    """Reject accidentally mixed databases, including on aggregate account endpoints."""
    for query in (
        select(Tender.id).where(or_(Tender.id != TENDER, Tender.source_key != SOURCE)).limit(1),
        select(TenderDocument.id).where(~TenderDocument.id.in_((NOTICE, AMENDMENT))).limit(1),
        select(User.id)
        .where(
            ~(
                ((User.id == OWNER) & (User.email == OWNER_EMAIL) & (User.role == "user"))
                | ((User.id == OTHER) & (User.email == OTHER_EMAIL) & (User.role == "user"))
                | (
                    (User.id == REVIEWER)
                    & (User.email == REVIEWER_EMAIL)
                    & (User.role == "admin")
                    & (User.status == "disabled")
                )
            )
        )
        .limit(1),
    ):
        if await session.scalar(query) is not None:
            return False
    return True
