from datetime import UTC, date, datetime

import pytest

from app.integrations.tenders.gem import SnapshotFormatError, parse_snapshot

SAMPLE_BID = "GEM/2099/B/991"

ROW = """

<tr>
<td>1</td>
<td><p>GEM/2099/B/991</p>
<a href="https://bidplus.gem.gov.in/advance-search?text=GEM%2F2099%2FB%2F991">Open on GeM</a></td>
<td>01-12-2099</td>
<td>31-12-2099 12:30 AM <span>Expiring Soon</span></td>
<td>Test example for a calibration contract</td>
<td><a href="/nicsi/pdfs/gem-bids/testing/example.pdf">View PDF</a></td>
</tr>
"""

TABLE = """
<table><thead><tr>
<th>S. No.</th><th>Bid Number</th><th>Start Date</th><th>End Date</th>
<th>Brief Description</th><th>Document</th>
</tr></thead><tbody>{rows}</tbody></table>
"""


def sample_html() -> str:
    return TABLE.format(rows=ROW)


def test_parser_preserves_reference_and_normalizes_india_deadline():
    (notice,) = parse_snapshot(sample_html())
    assert notice.reference_number == SAMPLE_BID
    assert notice.published_on == date(2099, 12, 1)
    assert notice.closes_at == datetime(2099, 12, 30, 19, 0, tzinfo=UTC)
    assert notice.document_url == "https://nicsi.nic.in/nicsi/pdfs/gem-bids/testing/example.pdf"


def test_unrecognized_markup_and_conflicting_dupes_fail():
    with pytest.raises(SnapshotFormatError, match="was not found"):
        parse_snapshot("<h1>Service temporarily unavailable</h1>")
    with pytest.raises(SnapshotFormatError, match="conflicting rows"):
        parse_snapshot(TABLE.format(rows=ROW + ROW.replace("calibration", "maintenance")))


def test_duplicate_rows_are_collapsed_and_untrusted_links_are_rejected():
    assert len(parse_snapshot(TABLE.format(rows=ROW * 2))) == 1
    html = sample_html().replace(
        'href="/nicsi/pdfs/gem-bids/testing/example.pdf"', 'href="//example.test/file.pdf"'
    )
    (notice,) = parse_snapshot(html)
    assert notice.document_url is None
    with pytest.raises(SnapshotFormatError, match="invalid reference"):
        parse_snapshot(sample_html().replace("text=GEM%2F2099%2FB%2F991", "text=other"))
