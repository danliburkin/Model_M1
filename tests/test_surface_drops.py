"""Monthly surface drop counts and dividend-window fits."""

from datetime import date, timedelta

import duckdb

from v2 import config, db, surface, surface_drops


DAY = date(2024, 6, 10)
NEXT_MONTH = date(2024, 7, 10)


def test_a_small_chain_matches_a_hand_count() -> None:
    con = _chain()
    surface.run(con, DAY, DAY)
    row = con.execute(
        """
        SELECT days, market, no_dividend_data, trades, vwap, strike, otm,
               dividend_in_window
        FROM surface_month
        WHERE underlying = 'AAA' AND month = '2024-06'
        """
    ).fetchone()
    # days: expiry in 6 days. trades: 9. vwap: 0.05. strike: 140.
    # otm: call at 90. no_dividend_data: 0. dividend fit: the 30-day expiry.
    assert row == (1, 0, 0, 1, 1, 1, 1, 1)
    con.close()


def test_null_q_is_counted_and_not_priced() -> None:
    con = _chain()
    con.execute("UPDATE dividend_yield SET q = NULL")
    surface.run(con, DAY, DAY)
    assert con.execute("SELECT COUNT(*) FROM option_iv").fetchone() == (0,)
    counted = con.execute(
        "SELECT no_dividend_data FROM surface_month WHERE underlying = 'AAA'"
    ).fetchone()
    kept = con.execute(
        """
        SELECT COUNT(*)
        FROM option_bar AS bars
        JOIN option_contract AS contracts ON contracts.contract = bars.contract
        WHERE contracts.kept AND bars.date = ?
        """,
        [DAY],
    ).fetchone()
    # Days still wins for the 6-day bar. Every other kept bar has NULL q.
    assert counted == (kept[0] - 1,)
    days = con.execute(
        "SELECT days FROM surface_month WHERE underlying = 'AAA'"
    ).fetchone()
    assert days == (1,)
    con.close()


def test_two_months_are_stored_apart() -> None:
    con = _chain()
    _kept_bar(con, "july", NEXT_MONTH + timedelta(days=30), "C", 110.0, NEXT_MONTH, 1.0, 10)
    con.execute(
        "INSERT INTO alpaca_stock_bar (ticker, date, adjustment, vwap) "
        "VALUES ('AAA', ?, 'raw', 100)",
        [NEXT_MONTH],
    )
    con.execute(
        "INSERT INTO dividend_yield (ticker, date, q) VALUES ('AAA', ?, 0)",
        [NEXT_MONTH],
    )
    rows = surface_drops.month_rows(con, DAY, NEXT_MONTH)
    months = {(row[0], row[1]): row[2:] for row in rows}
    assert ("AAA", "2024-06") in months
    assert ("AAA", "2024-07") in months
    # July has one kept call that passes every filter.
    assert months[("AAA", "2024-07")] == (0, 0, 0, 0, 0, 0, 0, 0)
    con.close()


def test_rerun_replaces_the_same_month() -> None:
    con = _chain()
    first = surface_drops.build(con, DAY, DAY)
    second = surface_drops.build(con, DAY, DAY)
    assert first == second == 1
    assert con.execute("SELECT COUNT(*) FROM surface_month").fetchone() == (1,)
    con.close()


def _chain():
    con = duckdb.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    con.execute("CREATE TABLE dividend_yield (ticker VARCHAR, date DATE, q DOUBLE)")
    con.execute(
        "INSERT INTO alpaca_stock_bar (ticker, date, adjustment, vwap) "
        "VALUES ('AAA', ?, 'raw', 100)",
        [DAY],
    )
    con.execute(
        "INSERT INTO dividend_yield (ticker, date, q) VALUES ('AAA', ?, 0)",
        [DAY],
    )
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES (?, 5)",
        [date(2024, 6, 1)],
    )
    con.execute(
        "INSERT INTO tiingo_daily (ticker, date, div_cash) VALUES ('AAA', ?, 0.4)",
        [DAY + timedelta(days=10)],
    )
    _kept_bar(con, "days", DAY + timedelta(days=6), "C", 110.0, DAY, 1.0, 10)
    _kept_bar(con, "trades", DAY + timedelta(days=30), "C", 110.0, DAY, 1.0, 9)
    _kept_bar(con, "vwap", DAY + timedelta(days=30), "C", 110.0, DAY, 0.05, 10)
    _kept_bar(con, "strike", DAY + timedelta(days=30), "C", 140.0, DAY, 1.0, 10)
    _kept_bar(con, "otm", DAY + timedelta(days=30), "C", 90.0, DAY, 1.0, 10)
    _kept_bar(con, "pass", DAY + timedelta(days=30), "C", 110.0, DAY, 1.0, 10)
    con.execute(
        """
        INSERT INTO option_contract (contract, underlying, expiry, type, strike, kept)
        VALUES ('dropped', 'AAA', ?, 'C', 110, FALSE)
        """,
        [DAY + timedelta(days=30)],
    )
    con.execute(
        "INSERT INTO option_bar (contract, date, vwap, volume, trades) "
        "VALUES ('dropped', ?, 1, 10, 10)",
        [DAY],
    )
    return con


def _kept_bar(con, name, expiry, kind, strike, day, price, trades) -> None:
    con.execute(
        """
        INSERT INTO option_contract (contract, underlying, expiry, type, strike, kept)
        VALUES (?, 'AAA', ?, ?, ?, TRUE)
        """,
        [name, expiry, kind, strike],
    )
    con.execute(
        """
        INSERT INTO option_bar (contract, date, vwap, volume, trades)
        VALUES (?, ?, ?, 10, ?)
        """,
        [name, day, price, trades],
    )
