import pytest
from pydantic import ValidationError
from test_integration import isolated_settings as isolated_settings

from app.integrations.tenders.gem_connector import normalize_gem
from app.integrations.tenders.gem_http import LISTING_QUERY, GemListingFilters


def test_listing_filter_only_accepts_observed_contract():
    assert GemListingFilters().checkpoint_key() == LISTING_QUERY
    with pytest.raises(ValidationError):
        GemListingFilters.model_validate({"bid_type": "unverified_value"})


def test_bid_flags_and_unresolved_parent_are_classified_independently():
    parent = {
        "b_id": [120],
        "b_bid_number": ["GEM/2099/B/120"],
        "b_bid_type": [987],
        "bd_details_is_boq": [True],
        "b_is_custom_item": [1],
        "ba_is_global_tendering": [0],
        "is_high_value": [False],
        "b_category_name": ["Synthetic technical services"],
        "b_status": [123],
        "final_start_date_sort": ["2099-04-03T12:15:00"],
    }
    bid = normalize_gem(parent)
    assert bid.tender_type == "bid" and bid.status == "unknown"
    assert bid.is_boq and bid.is_custom and bid.is_global is False and bid.is_high_value is False
    assert bid.starts_at is None and bid.raw_metadata["b_status"] == [123]
    auction = normalize_gem(
        {
            "b_id": [130],
            "b_bid_number": ["GEM/2099/R/130"],
            "b_id_parent": [120],
            "bid_schedule": [{"date": "unverified"}],
        }
    )
    assert auction.tender_type == "reverse_auction" and auction.parent_provider_id == "120"
    assert auction.is_boq is None and auction.parent_reference is None


@pytest.mark.integration
async def test_parent_arrives_later_and_replay_is_idempotent(isolated_settings, tmp_path):
    import json

    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.db.models.tender import Tender
    from app.db.session import create_database_engine
    from app.repositories.tenders import get_tender
    from app.services.source_ingestion import ingest_gem_json

    auction = {
        "b_id": [86005601],
        "b_bid_number": ["GEM/2099/R/86005601"],
        "b_id_parent": [86005602],
        "b_bid_number_parent": ["GEM/2099/B/86005602"],
        "b_category_name": ["Synthetic goods"],
        "bd_details_is_boq": [True],
    }
    parent = {
        "b_id": [86005602],
        "b_bid_number": ["GEM/2099/B/86005602"],
        "b_category_name": ["Synthetic services"],
        "b_is_custom_item": [1],
    }
    source = tmp_path / "gem.json"

    async def ingest(*rows):
        source.write_text(
            json.dumps(
                {
                    "response": {
                        "response": {
                            "numFound": len(rows),
                            "start": 0,
                            "docs": rows,
                        }
                    }
                }
            )
        )
        return await ingest_gem_json(isolated_settings, source)

    assert (await ingest(auction)).inserted == 1
    engine = create_database_engine(isolated_settings)
    sessions = async_sessionmaker(engine)
    try:
        async with sessions() as session:
            auction_id = await session.scalar(
                select(Tender.id).where(
                    Tender.source_key == "gem",
                    Tender.provider_external_id == "86005601",
                )
            )
            before = await get_tender(session, auction_id, include_private=True)
            assert before.parent is None and before.parent_reference == "GEM/2099/B/86005602"
        mixed = await ingest(auction, parent)
        assert (mixed.inserted, mixed.updated, mixed.skipped) == (1, 0, 1)
        replay = await ingest(auction, parent)
        assert (replay.inserted, replay.updated, replay.skipped) == (0, 0, 2)
        changed = await ingest(auction, {**parent, "b_total_quantity": [33]})
        assert (changed.inserted, changed.updated) == (0, 1)
        async with sessions() as session:
            after = await get_tender(session, auction_id, include_private=True)
            assert (
                after.parent is not None
                and after.parent.reference_number == parent["b_bid_number"][0]
            )
            parent_detail = await get_tender(session, after.parent.id, include_private=True)
            assert [relation.id for relation in parent_detail.reverse_auctions] == [auction_id]
            assert parent_detail.quantity == 33 and parent_detail.is_custom
            assert await get_tender(session, auction_id) is None
            assert await get_tender(session, after.parent.id) is None
    finally:
        await engine.dispose()
