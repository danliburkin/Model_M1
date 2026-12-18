"""Who is pulled: an explicit list, or the S2 members plus QQQ and SPY."""

from datetime import date

import pytest

from v2 import config, db, tiingo_plan


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def test_universe_s2_uses_2012_through_2026_and_adds_the_references() -> None:
    con = _con()
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [
            (date(2012, 1, 3), "AAPL"),
            (date(2012, 1, 3), "QQQ"),
            (date(2012, 1, 2), "OLD"),
            (date(2026, 4, 30), "TSLA"),
        ],
    )
    symbols = tiingo_plan.universe_symbols(con, None)
    assert symbols == ["AAPL", "QQQ", "SPY", "TSLA"]


def test_empty_membership_raises() -> None:
    con = _con()
    with pytest.raises(RuntimeError, match="membership"):
        tiingo_plan.universe_symbols(con, None)


def test_explicit_tickers_are_not_expanded() -> None:
    con = _con()
    assert tiingo_plan.universe_symbols(con, ["spy", "aapl"]) == ["AAPL", "SPY"]


def test_an_alias_splits_the_price_history_and_another_source_does_not() -> None:
    rows = [
        ("FB", "tiingo", date(2020, 1, 1), "META", date(2020, 12, 31), "rename"),
        ("FB", "alpaca", date(2011, 1, 1), "META", None, "not tiingo"),
        ("OLD", "tiingo", date(2010, 1, 1), "ZZZ", None, "whole window"),
    ]
    assert tiingo_plan.work_items(rows, ["FB", "OLD"]) == [
        ("FB", "FB", date(2011, 1, 1), date(2019, 12, 31)),
        ("FB", "META", date(2020, 1, 1), date(2020, 12, 31)),
        ("FB", "FB", date(2021, 1, 1), date(2026, 4, 30)),
        ("OLD", "ZZZ", date(2011, 1, 1), date(2026, 4, 30)),
    ]


def test_no_alias_is_one_request_for_the_whole_price_history() -> None:
    items = tiingo_plan.work_items([], ["AAPL"])
    assert items == [("AAPL", "AAPL", config.PRICE_HISTORY_START, config.LAST_INCLUDED_DATE)]


def test_segment_args_identify_one_finished_request() -> None:
    item = ("FB", "META", date(2020, 1, 1), date(2020, 12, 31))
    assert tiingo_plan.segment_args(item) == (
        "ticker=FB query=META start=2020-01-01 end=2020-12-31"
    )
