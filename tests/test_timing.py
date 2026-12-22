"""B§10.6: rows dated t or earlier do not change when later rows are removed.

smile_fit.dividend_in_window is left out: P§3.1 sets it from an ex-date
after t, and it is only reported (owner choice A, 2026-12-22).
"""

import math
from datetime import date, timedelta

import duckdb

from v2 import bs, config, db, surface

DAY = date(2024, 6, 10)
TICKER = "AAA"
SPOT = 100.0
SIGMA = 0.25
# Sessions on both sides of DAY. Coverage numbers sessions from OPTION_START.
SESSIONS = (
    date(2024, 6, 3),
    date(2024, 6, 4),
    date(2024, 6, 5),
    date(2024, 6, 6),
    date(2024, 6, 7),
    DAY,
    date(2024, 6, 11),
    date(2024, 6, 12),
    date(2024, 6, 13),
    date(2024, 6, 14),
)
# Observation tables. option_contract has no observation date; expiry may be later.
DATED = (
    ("session", "date"),
    ("member_day", "date"),
    ("alpaca_stock_bar", "date"),
    ("tiingo_daily", "date"),
    ("option_bar", "date"),
    ("treasury_curve", "date"),
    ("event", "day0"),
)


def test_rows_on_or_before_t_ignore_later_rows() -> None:
    full = _fixture()
    cut = _fixture()
    try:
        surface.run(full, SESSIONS[0], SESSIONS[-1])
        _drop_after(cut, DAY)
        surface.run(cut, SESSIONS[0], DAY)
        before = _rows_through(full, DAY)
        after = _rows_through(cut, DAY)
        assert before["option_iv"]
        assert before["smile_fit"]
        assert before["surface_feature"]
        assert before["coverage"]
        assert before["panel_day"]
        assert after == before
    finally:
        full.close()
        cut.close()


def _fixture():
    con = duckdb.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    _views(con)
    _sessions(con)
    rate = config.RATE_FACTOR * math.log(1 + 5.0 / config.RATE_DIVISOR)
    for day in SESSIONS:
        spot = SPOT if day <= DAY else 130.0
        _session_inputs(con, day, spot)
        _priced_chain(con, day, spot, rate, 0.0)
    # A later bill, split, dividend and event must not change DAY.
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES (?, ?), (?, ?)",
        [date(2024, 6, 1), 5.0, date(2024, 6, 12), 9.0],
    )
    con.execute(
        """
        UPDATE tiingo_daily
        SET div_cash = 1.0
        WHERE ticker = ? AND date = ?
        """,
        [TICKER, date(2024, 6, 5)],
    )
    con.execute(
        """
        UPDATE tiingo_daily
        SET div_cash = 0.5, split_factor = 2
        WHERE ticker = ? AND date = ?
        """,
        [TICKER, date(2024, 6, 12)],
    )
    con.execute(
        """
        INSERT INTO event (accession, ticker, day0, keep)
        VALUES ('E-DAY', ?, ?, TRUE), ('E-LATER', ?, ?, TRUE)
        """,
        [TICKER, DAY, TICKER, date(2024, 6, 12)],
    )
    return con


def _views(con) -> None:
    script = config.VIEWS_SQL.read_text(encoding="utf-8")
    script = script.replace("__YEAR_DAYS__", str(config.YEAR_DAYS))
    script = script.replace("__OPTION_START__", config.OPTION_START.isoformat())
    script = script.replace("__OPTION_END__", config.OPTION_END.isoformat())
    con.execute(script)


def _sessions(con) -> None:
    previous = None
    for index, day in enumerate(SESSIONS):
        nxt = SESSIONS[index + 1] if index + 1 < len(SESSIONS) else None
        con.execute(
            "INSERT INTO session (date, prev_date, next_date) VALUES (?, ?, ?)",
            [day, previous, nxt],
        )
        previous = day


def _session_inputs(con, day: date, spot: float) -> None:
    con.execute(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [day, TICKER],
    )
    con.execute(
        """
        INSERT INTO alpaca_stock_bar (ticker, date, adjustment, close, vwap)
        VALUES (?, ?, 'raw', ?, ?), (?, ?, 'all', ?, ?)
        """,
        [TICKER, day, spot, spot, TICKER, day, spot, spot],
    )
    con.execute(
        """
        INSERT INTO tiingo_daily (ticker, date, div_cash, split_factor)
        VALUES (?, ?, 0, 1)
        """,
        [TICKER, day],
    )


def _priced_chain(con, day: date, spot: float, rate: float, q: float) -> None:
    prefix = day.isoformat()
    for days in (30, 60):
        expiry = day + timedelta(days=days)
        t_years = days / config.YEAR_DAYS
        forward = bs.forward(spot, t_years, rate, q)
        for index, moneyness in enumerate((-0.09, -0.04, 0.04, 0.09)):
            kind = "P" if moneyness < 0 else "C"
            strike = forward * math.exp(moneyness)
            price = bs.bs_price(spot, strike, t_years, rate, q, SIGMA, kind)
            name = f"{prefix}-{days}-{index}"
            _bar(con, name, expiry, kind, strike, day, price)


def _bar(con, name, expiry, kind, strike, day, price) -> None:
    con.execute(
        """
        INSERT INTO option_contract (contract, underlying, expiry, type, strike, kept)
        VALUES (?, ?, ?, ?, ?, TRUE)
        """,
        [name, TICKER, expiry, kind, strike],
    )
    con.execute(
        """
        INSERT INTO option_bar (contract, date, vwap, volume, trades)
        VALUES (?, ?, ?, 12.0, 20)
        """,
        [name, day, price],
    )


def _drop_after(con, day: date) -> None:
    for table, column in DATED:
        con.execute(f'DELETE FROM "{table}" WHERE "{column}" > ?', [day])
    con.execute(
        "DELETE FROM option_contract WHERE contract NOT IN (SELECT contract FROM option_bar)"
    )
    con.execute(
        "UPDATE session SET next_date = NULL WHERE next_date > ?",
        [day],
    )


def _rows_through(con, day: date) -> dict:
    return {
        "option_iv": con.execute(
            "SELECT * FROM option_iv WHERE date <= ? ORDER BY contract, date",
            [day],
        ).fetchall(),
        "smile_fit": con.execute(
            """
            SELECT
                underlying, date, expiry, days, t_years, a, b, c,
                n_points, n_left, n_right, k_min, k_max, dispersion, status
            FROM smile_fit WHERE date <= ?
            ORDER BY underlying, date, expiry
            """,
            [day],
        ).fetchall(),
        "surface_feature": con.execute(
            """
            SELECT * FROM surface_feature WHERE date <= ?
            ORDER BY underlying, date
            """,
            [day],
        ).fetchall(),
        "coverage": con.execute(
            "SELECT * FROM coverage WHERE date <= ? ORDER BY underlying, date",
            [day],
        ).fetchall(),
        "panel_day": con.execute(
            "SELECT * FROM panel_day WHERE date <= ? ORDER BY ticker, date",
            [day],
        ).fetchall(),
    }
