"""Tiingo field names, the UTC session date, and rows outside the segment."""

import json
from datetime import date
from pathlib import Path

import pytest

from v2 import config, tiingo_rows


def _fixture(name: str):
    path = Path(__file__).parent / "fixtures" / name
    return json.loads(path.read_text(encoding="utf-8"))


def _bar(day: str, close: float) -> dict:
    return {
        "date": f"{day}T00:00:00.000Z",
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": close,
        "adjOpen": close,
        "adjHigh": close,
        "adjLow": close,
        "adjClose": close,
        "adjVolume": close,
        "divCash": 0.0,
        "splitFactor": 1.0,
    }


def _numbers(bar: dict) -> tuple:
    return (
        bar["open"],
        bar["high"],
        bar["low"],
        bar["close"],
        float(bar["volume"]),
        bar["adjOpen"],
        bar["adjHigh"],
        bar["adjLow"],
        bar["adjClose"],
        float(bar["adjVolume"]),
        bar["divCash"],
        bar["splitFactor"],
    )


def test_utc_midnight_stays_on_that_calendar_day() -> None:
    assert tiingo_rows.session_date("2024-06-10T00:00:00.000Z") == date(2024, 6, 10)
    # 03:59Z is still 10 June in UTC, and 9 June in New York.
    assert tiingo_rows.session_date("2024-06-10T03:59:00Z") == date(2024, 6, 10)
    assert tiingo_rows.session_date("2024-06-10T00:00:00+00:00") == date(2024, 6, 10)


def test_a_date_without_a_zone_is_rejected() -> None:
    with pytest.raises(RuntimeError, match="timezone"):
        tiingo_rows.session_date("2024-06-10T00:00:00")
    with pytest.raises(RuntimeError, match="not a time"):
        tiingo_rows.session_date("10 June 2024")


def test_fixture_maps_fields_and_drops_dates_outside_the_window() -> None:
    body = _fixture("tiingo_daily.json")
    item = ("NVDA", "NVDA", config.PRICE_HISTORY_START, config.LAST_INCLUDED_DATE)
    rows = tiingo_rows.rows_from(body, item)
    assert [row[1] for row in rows] == [date(2024, 6, 7), date(2024, 6, 10)]
    assert rows[0][0] == "NVDA"
    assert rows[0][2:] == _numbers(body[1])
    assert rows[1][2:] == _numbers(body[2])
    assert rows[1][13] == 10.0
    assert date(2010, 12, 31) not in [row[1] for row in rows]
    assert date(2026, 5, 1) not in [row[1] for row in rows]


def test_the_member_is_stored_and_the_last_copy_of_a_date_wins() -> None:
    item = ("FB", "META", date(2024, 6, 7), date(2024, 6, 10))
    first = _bar("2024-06-10", 1)
    second = _bar("2024-06-10", 4)
    rows = tiingo_rows.rows_from(
        [_bar("2024-06-06", 9), first, _bar("2024-06-07", 2), second, _bar("2024-06-11", 8)],
        item,
    )
    found = sorted((row[0], row[1], row[5]) for row in rows)
    assert found == [
        ("FB", date(2024, 6, 7), 2.0),
        ("FB", date(2024, 6, 10), 4.0),
    ]


def test_a_missing_number_a_bool_and_a_non_list_are_rejected() -> None:
    item = ("NVDA", "NVDA", date(2024, 6, 10), date(2024, 6, 10))
    bar = _bar("2024-06-10", 1)
    del bar["splitFactor"]
    with pytest.raises(RuntimeError, match="splitFactor"):
        tiingo_rows.rows_from([bar], item)
    bar = _bar("2024-06-10", 1)
    bar["volume"] = True
    with pytest.raises(RuntimeError, match="volume"):
        tiingo_rows.rows_from([bar], item)
    bar = _bar("2024-06-10", 1)
    bar["close"] = float("nan")
    with pytest.raises(RuntimeError, match="finite"):
        tiingo_rows.rows_from([bar], item)
    with pytest.raises(RuntimeError, match="not a list"):
        tiingo_rows.rows_from({"detail": "no"}, item)
    with pytest.raises(RuntimeError, match="no date"):
        tiingo_rows.rows_from([{"close": 1}], item)
