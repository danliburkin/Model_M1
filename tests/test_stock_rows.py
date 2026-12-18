"""New York bar dates and how a response becomes stored rows."""

from datetime import date

import pytest

from v2 import stock_rows


def _bar(stamp: str, close: float) -> dict:
    return {"t": stamp, "o": close, "h": close, "l": close, "c": close, "v": 1, "n": 1, "vw": close}


def test_new_york_date_crosses_midnight_in_winter_and_summer() -> None:
    assert stock_rows.ny_date("2024-03-01T05:00:00Z") == date(2024, 3, 1)
    assert stock_rows.ny_date("2024-03-01T04:59:00Z") == date(2024, 2, 29)
    assert stock_rows.ny_date("2024-07-01T04:00:00Z") == date(2024, 7, 1)
    assert stock_rows.ny_date("2024-07-01T03:59:00Z") == date(2024, 6, 30)


def test_a_timestamp_without_a_zone_is_rejected() -> None:
    with pytest.raises(RuntimeError, match="timezone"):
        stock_rows.ny_date("2024-03-01T05:00:00")


def test_next_token_is_blank_when_the_page_is_done() -> None:
    assert stock_rows.next_token({"next_page_token": None}) is None
    assert stock_rows.next_token({"next_page_token": ""}) is None
    assert stock_rows.next_token({}) is None
    assert stock_rows.next_token({"next_page_token": "p2"}) == "p2"


def test_rows_keep_the_member_symbol_and_drop_dates_outside_the_segment() -> None:
    item = ("FB", "META", "raw", date(2023, 6, 3), date(2023, 6, 5))
    page = {
        "bars": {
            "meta": [
                _bar("2023-06-01T04:00:00Z", 2),
                _bar("2023-06-05T04:00:00Z", 8),
            ]
        },
        "next_page_token": None,
    }
    rows = stock_rows.rows_from([page], [item])
    assert len(rows) == 1
    assert rows[0][0] == "FB"
    assert rows[0][1] == date(2023, 6, 5)
    assert rows[0][2] == "raw"
    assert rows[0][6] == 8


def test_batches_are_raw_first_and_at_most_the_given_size() -> None:
    start, end = date(2024, 1, 2), date(2024, 1, 3)
    items = []
    for symbol in ("CCC", "AAA", "BBB"):
        for adjustment in ("all", "raw"):
            items.append((symbol, symbol, adjustment, start, end))
    groups = stock_rows.batches(items, 2)
    assert [[item[1] for item in group] for group in groups] == [
        ["AAA", "BBB"],
        ["CCC"],
        ["AAA", "BBB"],
        ["CCC"],
    ]
    assert [group[0][2] for group in groups] == ["raw", "raw", "all", "all"]
