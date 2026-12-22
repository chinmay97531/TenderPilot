from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from app.accounts.profile import ProfileData
from app.alerts.ranking import open_for_recommendation, rank_tenders
from app.alerts.service import reminder_day
from app.schemas.tenders import TenderFilters, TenderSummary

NOW = datetime(2026, 6, 1, tzinfo=UTC)


def summary(**overrides: object) -> TenderSummary:
    values: dict[str, object] = {
        "id": UUID("00000000-0000-4000-8000-000000000001"),
        "reference_number": "SYNTH-1",
        "title": "Water pump supply",
        "organization": None,
        "ministry": None,
        "tender_type": "bid",
        "quantity": None,
        "parent_reference": None,
        "starts_at": None,
        "is_boq": None,
        "is_custom": None,
        "is_global": None,
        "is_high_value": None,
        "starts_on": None,
        "official_url": "https://example.test/notice",
        "department": None,
        "state": None,
        "city": None,
        "category": None,
        "estimated_value": None,
        "emd": None,
        "published_on": None,
        "closes_at": NOW + timedelta(days=20),
        "status": "active",
        "msme_exemption": None,
        "source_key": "synthetic",
        "source_name": "Synthetic",
    }
    values.update(overrides)
    return TenderSummary.model_validate(values)


def profile(**data: object) -> ProfileData:
    return ProfileData.model_validate(data)


def test_category_match_is_not_an_eligibility_result() -> None:
    ranked = rank_tenders(
        profile(
            business={"registration_stage": "planning"},
            capabilities={"product_categories": ["Pumps"]},
        ),
        [summary(category="Pumps")],
        [],
        now=NOW,
    )
    assert ranked[0].reasons[0] == "Matches your business category."
    assert "Previously evaluated requirements satisfied." not in ranked[0].reasons
    assert all(signal.name != "location" for signal in ranked[0].signals)


def test_missing_location_and_deadline_are_not_penalties() -> None:
    ranked = rank_tenders(
        profile(preferences={"locations": ["Delhi"], "categories": ["Pumps"]}),
        [summary(category="Pumps", closes_at=None)],
        [],
        now=NOW,
    )
    names = {signal.name for signal in ranked[0].signals}
    assert "location" not in names
    assert "time" not in names
    assert ranked[0].relevance > 0


def test_time_alone_does_not_recommend_a_tender() -> None:
    assert rank_tenders(profile(), [summary(closes_at=NOW + timedelta(days=2))], [], now=NOW) == []


def test_expired_and_over_limit_tenders_are_excluded() -> None:
    data = profile(
        preferences={"categories": ["Pumps"]},
        financials={"contract_limit_inr": "1000"},
    )
    assert not open_for_recommendation("expired", NOW - timedelta(days=1), NOW)
    ranked = rank_tenders(
        data,
        [
            summary(status="expired", category="Pumps"),
            summary(
                id=UUID("00000000-0000-4000-8000-000000000002"),
                category="Pumps",
                estimated_value=Decimal("2000"),
            ),
        ],
        [],
        now=NOW,
    )
    assert ranked == []


def test_saved_search_and_stable_tie_break() -> None:
    first = summary(id=UUID("00000000-0000-4000-8000-000000000002"), title="Pump set")
    second = summary(
        id=UUID("00000000-0000-4000-8000-000000000001"),
        title="Pump set",
    )
    ranked = rank_tenders(
        profile(),
        [first, second],
        [TenderFilters(q="pump")],
        now=NOW,
    )
    assert [item.tender.id for item in ranked] == [second.id, first.id]
    assert ranked[0].reasons[0] == "Matches your saved search."
    assert ranked[0].relevance == ranked[1].relevance


def test_msme_notice_does_not_assume_the_business_qualifies() -> None:
    ranked = rank_tenders(
        profile(
            business={"registration_stage": "not_registered"},
            preferences={"categories": ["Pumps"]},
        ),
        [summary(category="Pumps", msme_exemption=True, closes_at=NOW + timedelta(days=2))],
        [],
        now=NOW,
    )
    assert any("Confirm that it applies" in reason for reason in ranked[0].reasons)
    assert "Closing soon." in ranked[0].reasons


def test_reminder_windows_are_disjoint() -> None:
    assert reminder_day(NOW + timedelta(days=6), NOW, [7, 3, 1]) == 7
    assert reminder_day(NOW + timedelta(days=2), NOW, [7, 3, 1]) == 3
    assert reminder_day(NOW + timedelta(hours=12), NOW, [7, 3, 1]) == 1
    assert reminder_day(NOW + timedelta(days=8), NOW, [7, 3, 1]) is None
    assert reminder_day(NOW - timedelta(hours=1), NOW, [7, 3, 1]) is None


def test_organization_match_uses_the_buyer_name() -> None:
    buyer = summary(organization="Synthetic Laboratory")
    search = [TenderFilters(organization="LAB")]
    assert rank_tenders(profile(), [buyer], search, now=NOW)[0].tender == buyer
    assert not rank_tenders(profile(), [summary(title="Lab")], search, now=NOW)
