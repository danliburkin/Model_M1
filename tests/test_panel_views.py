"""Company-day views on a synthetic research database."""

from datetime import date, timedelta

import duckdb

from panel.const import HOLDOUT_START
from panel.db import SCHEMA_PATH, run_script
from panel.views import MEASURES, VIEWS_PATH, apply_views, bucket_names, render_views_sql

SPOT = date(2025, 4, 9)
PREV = date(2025, 4, 8)
NEXT = date(2025, 4, 10)
AFTER = date(2025, 4, 11)
EARLIER = date(2025, 4, 7)


def _con():
    con = duckdb.connect()
    run_script(con, SCHEMA_PATH.read_text())
    apply_views(con)
    return con


def _stock(con, ticker, day, close, *, open_=None, high=None, low=None, volume=1, vwap=None):
    con.execute(
        "INSERT INTO stock_bar VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ticker,
            day,
            open_ if open_ is not None else close,
            high or close,
            low or close,
            close,
            volume,
            vwap,
        ],
    )


def _session(con, day, prev):
    con.execute("INSERT INTO xnys_session VALUES (?, ?)", [day, prev])


def _contract(con, contract, underlying, expiry, contract_type, strike):
    con.execute(
        "INSERT INTO contract VALUES (?, ?, ?, ?, ?)",
        [contract, underlying, expiry, contract_type, strike],
    )


def _bar(con, contract, day, close, *, volume=1, vwap=None, trades=1, open_=None):
    con.execute(
        """
        INSERT INTO option_bar VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'massive')
        """,
        [
            contract,
            day,
            open_ if open_ is not None else close,
            close,
            close,
            close,
            volume,
            vwap,
            trades,
        ],
    )


def _sessions(con):
    _session(con, EARLIER, date(2025, 4, 4))
    _session(con, PREV, EARLIER)
    _session(con, SPOT, PREV)
    _session(con, NEXT, SPOT)
    _session(con, AFTER, NEXT)


def test_views_sql_is_the_renderer_and_has_84_measures():
    assert VIEWS_PATH.read_text() == render_views_sql()
    assert len(bucket_names()) == 12
    assert len(MEASURES) == 7
    rendered = render_views_sql()
    for name in bucket_names():
        for measure in MEASURES:
            assert f"{name}_{measure}" in rendered


def test_bucket_edges():
    con = _con()
    _sessions(con)
    _stock(con, "NVDA", SPOT, 100)
    cases = [
        ("O:NVDA250414C00085000", date(2025, 4, 14), "call", 85, "below", "short"),
        ("O:NVDA250514P00094990", date(2025, 5, 14), "put", 94.99, "below", "short"),
        ("O:NVDA250515C00095000", date(2025, 5, 15), "call", 95, "near", "long"),
        ("O:NVDA250414C00105000", date(2025, 4, 14), "call", 105, "near", "short"),
        ("O:NVDA250514C00105010", date(2025, 5, 14), "call", 105.01, "above", "short"),
        ("O:NVDA250718P00115000", date(2025, 7, 18), "put", 115, "above", "long"),
    ]
    for contract, expiry, contract_type, strike, _k, _dte in cases:
        _contract(con, contract, "NVDA", expiry, contract_type, strike)
        _bar(con, contract, SPOT, 1.0, volume=10)
    for contract, expiry, strike in (
        ("O:NVDA250414C00084990", date(2025, 4, 14), 84.99),
        ("O:NVDA250414C00115010", date(2025, 4, 14), 115.01),
        ("O:NVDA250413C00100000", date(2025, 4, 13), 100),
        ("O:NVDA250719C00100000", date(2025, 7, 19), 100),
    ):
        _contract(con, contract, "NVDA", expiry, "call", strike)
        _bar(con, contract, SPOT, 1.0, volume=99)

    rows = con.execute(
        """
        SELECT strike, k, dte FROM exposed_bar
        WHERE underlying = 'NVDA' ORDER BY strike
        """
    ).fetchall()
    assert [row[0] for row in rows] == [85, 94.99, 95, 105, 105.01, 115]
    bands = set(
        con.execute(
            """
            SELECT contract_type, k_band, dte_band
            FROM chain_bucket_daily WHERE underlying = 'NVDA'
            """
        ).fetchall()
    )
    assert ("call", "below", "short") in bands
    assert ("put", "below", "short") in bands
    assert ("call", "near", "long") in bands
    assert ("call", "near", "short") in bands
    assert ("call", "above", "short") in bands
    assert ("put", "above", "long") in bands
    classified = con.execute(
        """
        SELECT
            CASE WHEN k < 0.95 THEN 'below' WHEN k <= 1.05 THEN 'near' ELSE 'above' END,
            CASE WHEN dte <= 35 THEN 'short' ELSE 'long' END,
            k BETWEEN 0.85 AND 1.15 AND dte BETWEEN 5 AND 100
        FROM (VALUES (0.85, 5), (0.9499, 35), (0.95, 36), (1.05, 5), (1.0501, 35), (1.15, 100),
                     (0.8499, 4), (1.1501, 101)) t(k, dte)
        """
    ).fetchall()
    assert classified == [
        ("below", "short", True),
        ("below", "short", True),
        ("near", "long", True),
        ("near", "short", True),
        ("above", "short", True),
        ("above", "long", True),
        ("below", "short", False),
        ("above", "long", False),
    ]


def test_pairs_follow_the_previous_session_and_skip_splits():
    con = _con()
    _sessions(con)
    for day in (EARLIER, PREV, SPOT, NEXT, AFTER):
        _stock(con, "PAIR", day, 50)
    expiry = SPOT + timedelta(days=20)
    for name in ("A", "B", "C", "D"):
        _contract(con, f"O:PAIR250429C0005000{name}", "PAIR", expiry, "call", 50)
    _bar(con, "O:PAIR250429C0005000A", PREV, 1)
    _bar(con, "O:PAIR250429C0005000A", SPOT, 2)
    _bar(con, "O:PAIR250429C0005000B", PREV, 1)
    _bar(con, "O:PAIR250429C0005000B", AFTER, 2)
    _bar(con, "O:PAIR250429C0005000C", EARLIER, 1)
    _bar(con, "O:PAIR250429C0005000C", PREV, 2)
    con.execute(
        "INSERT INTO corporate_action VALUES ('PAIR', 'split', ?, '{}')",
        [PREV],
    )
    _stock(con, "GAP", SPOT, 50)
    previous = con.execute(
        "SELECT prev_date FROM xnys_session WHERE date = ?", [SPOT]
    ).fetchone()[0]
    assert previous == PREV
    _contract(con, "O:GAP250429C00050000", "GAP", expiry, "call", 50)
    _bar(con, "O:GAP250429C00050000", SPOT, 2)

    _bar(con, "O:GAP250429C00050000", PREV, 1)
    pairs = {
        (row[0], row[1]): row[2]
        for row in con.execute(
            "SELECT contract, date, is_pair FROM option_pair"
        ).fetchall()
    }
    assert pairs[("O:PAIR250429C0005000A", SPOT)] is True
    assert pairs[("O:PAIR250429C0005000B", AFTER)] is False
    assert pairs[("O:PAIR250429C0005000C", PREV)] is False
    assert pairs[("O:GAP250429C00050000", SPOT)] is False


def test_company_day_is_one_row_per_session_and_buckets_sum_to_the_chain():
    con = _con()
    _sessions(con)
    _stock(con, "NVDA", PREV, 100, volume=5, vwap=100)
    _stock(con, "NVDA", SPOT, 100, volume=5, vwap=100)
    _stock(con, "NVDA", NEXT, 101)
    _stock(con, "NVDA", date(2025, 4, 12), 999)
    _contract(con, "O:NVDA250429C00110000", "NVDA", date(2025, 4, 29), "call", 110)
    _bar(con, "O:NVDA250429C00110000", PREV, 1, volume=10, vwap=1)
    _bar(con, "O:NVDA250429C00110000", SPOT, 2, volume=10, vwap=2, trades=4)
    _contract(con, "O:NVDA250515P00090000", "NVDA", date(2025, 5, 15), "put", 90)
    _bar(con, "O:NVDA250515P00090000", SPOT, 3, volume=7, vwap=3, trades=2)

    day = con.execute(
        "SELECT * FROM company_day WHERE ticker = 'NVDA' AND date = ?",
        [SPOT],
    ).fetchdf()
    assert len(day) == 1
    assert day.loc[0, "call_above_short_n_bars"] == 1
    assert day.loc[0, "call_above_short_volume"] == 10
    assert day.loc[0, "call_above_short_trades"] == 4
    assert day.loc[0, "call_above_short_premium"] == 2000
    assert day.loc[0, "call_above_short_n_pairs"] == 1
    assert day.loc[0, "call_above_short_dclose_sum"] == 0.01
    assert day.loc[0, "call_above_short_dvwap_sum"] == 0.01
    assert day.loc[0, "put_below_long_volume"] == 7
    assert day.loc[0, "put_below_long_n_pairs"] == 0
    names = [f"{bucket}_{measure}" for bucket in bucket_names() for measure in MEASURES]
    assert sum(day.loc[0, f"{bucket}_volume"] for bucket in bucket_names()) == con.execute(
        "SELECT SUM(volume) FROM exposed_bar WHERE underlying = 'NVDA' AND date = ?",
        [SPOT],
    ).fetchone()[0]

    empty = con.execute(
        "SELECT * FROM company_day WHERE ticker = 'NVDA' AND date = ?",
        [NEXT],
    ).fetchdf()
    assert len(empty) == 1
    assert all(empty.loc[0, name] == 0 for name in names)
    session_rows = con.execute(
        """
        SELECT COUNT(*) FROM stock_bar s
        JOIN xnys_session x ON x.date = s.date
        WHERE s.ticker = 'NVDA' AND s.date < ?
        """,
        [HOLDOUT_START],
    ).fetchone()[0]
    assert con.execute(
        "SELECT COUNT(*) FROM company_day WHERE ticker = 'NVDA'"
    ).fetchone()[0] == session_rows


def test_future_rows_do_not_change_an_earlier_company_day():
    con = _con()
    _sessions(con)
    _stock(con, "NVDA", SPOT, 100)
    _stock(con, "NVDA", NEXT, 110)
    _contract(con, "O:NVDA250429C00100000", "NVDA", date(2025, 4, 29), "call", 100)
    _bar(con, "O:NVDA250429C00100000", SPOT, 1, volume=3)
    _bar(con, "O:NVDA250429C00100000", NEXT, 9, volume=8)
    before = con.execute(
        "SELECT * FROM company_day WHERE date = ? ORDER BY ticker", [SPOT]
    ).fetchall()
    con.execute("UPDATE stock_bar SET close = 1 WHERE date = ?", [NEXT])
    con.execute("UPDATE option_bar SET close = 50, volume = 100 WHERE date = ?", [NEXT])
    after = con.execute(
        "SELECT * FROM company_day WHERE date = ? ORDER BY ticker", [SPOT]
    ).fetchall()
    assert before == after


def test_views_stop_at_the_holdout():
    con = _con()
    _session(con, HOLDOUT_START, HOLDOUT_START - timedelta(days=1))
    _stock(con, "NVDA", HOLDOUT_START, 100)
    _contract(con, "O:NVDA260515C00100000", "NVDA", date(2026, 6, 18), "call", 100)
    _bar(con, "O:NVDA260515C00100000", HOLDOUT_START, 1, volume=5)
    for view in ("exposed_bar", "option_pair", "chain_bucket_daily", "company_day"):
        count = con.execute(
            f"SELECT COUNT(*) FROM {view} WHERE date >= ?",
            [HOLDOUT_START],
        ).fetchone()[0]
        assert count == 0
