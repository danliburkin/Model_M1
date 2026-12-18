"""Median member: January raw dollar volume, index floor(n/2)."""

import sys
from datetime import date

import pytest

from v2 import checks, config, db, pilot_rank


def test_median_index_is_floor_half() -> None:
    ranked = [("A", 1.0), ("B", 2.0), ("C", 3.0), ("D", 4.0)]
    assert pilot_rank.median_of(ranked) == "C"
    assert pilot_rank.names_with("C") == config.PILOT_TICKERS + ("C",)
    assert pilot_rank.names_with("AAPL") == config.PILOT_TICKERS


def test_even_count_takes_the_upper_middle() -> None:
    con = _raw()
    _session(con, date(2025, 1, 31))
    for ticker, volume in (("A", 1), ("B", 2), ("C", 3), ("D", 4)):
        _member(con, ticker)
        _bar(con, ticker, date(2025, 1, 31), 1, volume)
    assert pilot_rank.median_member(con) == "C"
    con.close()


def test_equal_volume_breaks_by_ticker() -> None:
    con = _raw()
    _session(con, date(2025, 1, 31))
    for ticker in ("CCC", "AAA", "BBB"):
        _member(con, ticker)
        _bar(con, ticker, date(2025, 1, 31), 2, 5)
    assert [ticker for ticker, _ in pilot_rank.ranked_members(con)] == ["AAA", "BBB", "CCC"]
    assert pilot_rank.median_member(con) == "BBB"
    con.close()


def test_missing_bars_rank_as_zero() -> None:
    con = _raw()
    _session(con, date(2025, 1, 31))
    for ticker in ("AAA", "BBB", "CCC"):
        _member(con, ticker)
    _bar(con, "AAA", date(2025, 1, 31), 2, 5)
    _bar(con, "CCC", date(2025, 1, 31), 6, 5)
    assert [ticker for ticker, _ in pilot_rank.ranked_members(con)] == ["BBB", "AAA", "CCC"]
    assert pilot_rank.median_member(con) == "AAA"
    con.close()


def test_january_sessions_are_summed() -> None:
    con = _raw()
    _session(con, date(2025, 1, 2))
    _session(con, date(2025, 1, 31))
    _member(con, "AAA")
    _member(con, "BBB")
    _bar(con, "AAA", date(2025, 1, 2), 2, 5)
    _bar(con, "AAA", date(2025, 1, 31), 1, 5)
    _bar(con, "BBB", date(2025, 1, 31), 4, 5)
    assert pilot_rank.ranked_members(con) == [("AAA", 15.0), ("BBB", 20.0)]
    assert pilot_rank.median_member(con) == "BBB"
    con.close()


def test_only_members_raw_january_sessions_count() -> None:
    con = _raw()
    _session(con, date(2025, 1, 2))
    _session(con, date(2025, 1, 31))
    _session(con, date(2025, 2, 3))
    for ticker in ("AAA", "BBB", "CCC"):
        _member(con, ticker)
    _bar(con, "AAA", date(2025, 1, 1), 1_000_000, 1_000_000)
    _bar(con, "AAA", date(2025, 1, 31), 1_000_000, 1_000_000, "all")
    _bar(con, "AAA", date(2025, 2, 3), 1_000_000, 1_000_000)
    _bar(con, "AAA", date(2025, 1, 2), 2, 5)
    _bar(con, "BBB", date(2025, 1, 31), 6, 5)
    _bar(con, "CCC", date(2025, 1, 31), 4, 5)
    _bar(con, "ZZZ", date(2025, 1, 31), 1_000_000, 1_000_000)
    con.execute(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [date(2025, 1, 2), "DDD"],
    )
    _bar(con, "DDD", date(2025, 1, 2), 1_000_000, 1_000_000)
    assert pilot_rank.ranked_members(con) == [
        ("AAA", 10.0),
        ("CCC", 20.0),
        ("BBB", 30.0),
    ]
    assert pilot_rank.median_member(con) == "CCC"
    con.close()


def test_no_members_raises() -> None:
    con = _raw()
    with pytest.raises(RuntimeError, match="no members on 2025-01-31"):
        pilot_rank.median_member(con)
    con.close()


def test_pilot_pick_prints_the_ticker(monkeypatch, capsys) -> None:
    con = _raw()
    _session(con, date(2025, 1, 31))
    _member(con, "CCC")
    _bar(con, "CCC", date(2025, 1, 31), 1, 1)

    def connect(name, read_only=False):
        assert name == "raw"
        assert read_only is True
        return con

    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(sys, "argv", ["v2.checks", "pilot-pick"])
    checks.main()
    assert capsys.readouterr().out == "CCC\n"


def _raw():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _session(con, day) -> None:
    con.execute("INSERT INTO session (date) VALUES (?)", [day])


def _member(con, ticker: str) -> None:
    con.execute(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [config.PILOT_RANK_DATE, ticker],
    )


def _bar(con, ticker: str, day, vwap, volume, adjustment="raw") -> None:
    con.execute(
        """
        INSERT INTO alpaca_stock_bar (ticker, date, adjustment, vwap, volume)
        VALUES (?, ?, ?, ?, ?)
        """,
        [ticker, day, adjustment, vwap, volume],
    )
