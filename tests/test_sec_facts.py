"""companyfacts keeps §5.20 tags and stores each published unit."""

import json
from datetime import date
from pathlib import Path

from v2 import config, sec_facts

FIXTURES = Path(__file__).parent / "fixtures"
CIK = 320193


def _rows():
    payload = json.loads((FIXTURES / "sec_companyfacts.json").read_text(encoding="utf-8"))
    return sec_facts.rows_from(payload, CIK)


def test_units_are_stored_as_published() -> None:
    rows = _rows()
    units = {(row[1], row[2], row[5]) for row in rows}
    assert ("EarningsPerShareDiluted", "USD/shares", "0000320193-24-000012") in units
    assert ("EarningsPerShareDiluted", "pure", "0000320193-24-000099") in units
    assert ("Revenues", "USD", "0000320193-24-000012") in units
    assert (
        "WeightedAverageNumberOfDilutedSharesOutstanding",
        "shares",
        "0000320193-24-000012",
    ) in units


def test_other_tags_and_holdout_filed_dates_are_left_out() -> None:
    rows = _rows()
    tags = {row[1] for row in rows}
    assert "Assets" not in tags
    filed = {row[10] for row in rows}
    assert date(2026, 5, 1) not in filed
    eps = [row for row in rows if row[1] == config.EPS_TAG and row[2] == config.EPS_UNIT]
    assert eps == [
        (
            CIK,
            "EarningsPerShareDiluted",
            "USD/shares",
            date(2023, 10, 1),
            date(2023, 12, 30),
            "0000320193-24-000012",
            2.18,
            2024,
            "Q1",
            "10-Q",
            date(2024, 2, 2),
        )
    ]


def test_fact_filed_on_the_last_included_day_is_kept_and_2026_05_04_is_not() -> None:
    payload = {
        "facts": {
            "us-gaap": {
                "EarningsPerShareDiluted": {
                    "units": {
                        "USD/shares": [
                            {
                                "start": "2026-01-01",
                                "end": "2026-03-28",
                                "val": 1.4,
                                "accn": "KEEP",
                                "fy": 2026,
                                "fp": "Q1",
                                "form": "10-Q",
                                "filed": "2026-04-30",
                            },
                            {
                                "start": "2026-01-01",
                                "end": "2026-03-28",
                                "val": 1.5,
                                "accn": "LATE",
                                "fy": 2026,
                                "fp": "Q1",
                                "form": "10-Q",
                                "filed": "2026-05-04",
                            },
                        ]
                    }
                }
            }
        }
    }
    rows = sec_facts.rows_from(payload, CIK)
    assert [row[5] for row in rows] == ["KEEP"]
    assert rows[0][10] == date(2026, 4, 30)


def test_parsed_count_includes_every_tag_and_holdout_keeps_stored_tags() -> None:
    payload = json.loads((FIXTURES / "sec_companyfacts.json").read_text(encoding="utf-8"))
    assert sec_facts.parsed_count(payload) == 6
    assert sec_facts.holdout_rows(payload) == 1


def test_facts_url_pads_the_cik() -> None:
    assert sec_facts.facts_url(CIK) == (
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"
    )
