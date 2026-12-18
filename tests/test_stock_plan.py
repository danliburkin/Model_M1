"""Who is pulled: an explicit list, or the S1 members plus QQQ and SPY."""

from datetime import date

import pytest

from v2 import config, db, stock_plan


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def test_universe_s1_keeps_members_in_the_window_and_adds_the_references() -> None:
    con = _con()
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [
            (date(2024, 1, 2), "AAPL"),
            (date(2024, 1, 2), "QQQ"),
            (date(2023, 12, 29), "MSFT"),
        ],
    )
    symbols = stock_plan.universe_symbols(con, date(2024, 1, 2), date(2024, 1, 31), None)
    assert symbols == ["AAPL", "QQQ", "SPY"]


def test_empty_membership_window_raises() -> None:
    con = _con()
    with pytest.raises(RuntimeError, match="membership"):
        stock_plan.universe_symbols(con, date(2024, 1, 2), date(2024, 1, 31), None)


def test_explicit_tickers_are_uppercased_and_not_expanded() -> None:
    con = _con()
    assert stock_plan.universe_symbols(con, date(2024, 1, 2), date(2024, 1, 31), ["aapl", "msft"]) == [
        "AAPL",
        "MSFT",
    ]


def test_holdout_and_a_reversed_window_raise() -> None:
    with pytest.raises(RuntimeError, match="holdout"):
        stock_plan.check_window(date(2023, 1, 1), date(2026, 5, 1))
    with pytest.raises(RuntimeError, match="after"):
        stock_plan.check_window(date(2024, 2, 1), date(2024, 1, 1))


def test_segment_args_identify_one_finished_pull() -> None:
    item = ("FB", "META", "raw", date(2023, 6, 3), date(2023, 6, 5))
    assert stock_plan.segment_args(item) == (
        "ticker=FB query=META adjustment=raw start=2023-06-03 end=2023-06-05"
    )
