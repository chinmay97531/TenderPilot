from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.account import EligibilityRelease
from app.db.models.tender import Tender, TenderDocument, TenderSource
from app.eligibility.evaluation import GST, MSME, TURNOVER, YEARS
from app.eligibility.repository import source_fingerprint
from app.eligibility.rules import RuleSet


async def synthetic(session: AsyncSession) -> UUID:
    key = "p8-" + uuid4().hex[:10]
    session.add(
        TenderSource(
            key=key, name="Synthetic verification source", homepage="https://example.test/"
        )
    )
    await session.flush()
    now = datetime.now(UTC)
    tender = Tender(
        source_key=key,
        external_id=key,
        reference_number=key.upper(),
        title="Synthetic tender · water pump supply",
        tender_type="bid",
        catalog_visible=True,
        source_status="open",
        last_synced_at=now,
        source_observed_at=now,
        fingerprint="8" * 64,
        official_url="https://example.test/synthetic-notice.pdf",
        listing_url="https://example.test/",
        closes_at=now + timedelta(days=45),
        state="Delhi",
    )
    session.add(tender)
    await session.flush()
    session.add(
        TenderDocument(
            tender_id=tender.id,
            title="Synthetic reviewed notice",
            url=tender.official_url,
            document_type="bid",
            processing_status="linked",
        )
    )
    await session.flush()
    rules = [
        GST.model_copy(
            update={"category": "registrations", "documents": ["GST registration certificate"]}
        ),
        TURNOVER.model_copy(update={"category": "financial"}),
        YEARS.model_copy(
            update={"category": "experience", "documents": ["Completion certificate"]}
        ),
        MSME.model_copy(update={"category": "financial", "documents": ["EMD or exemption proof"]}),
    ]
    review = RuleSet(rules=rules, complete=True)
    session.add(
        EligibilityRelease(
            tender_id=tender.id,
            revision=1,
            source_fingerprint=await source_fingerprint(session, tender),
            evidence=review.model_dump(mode="json"),
        )
    )
    return tender.id
