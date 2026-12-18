"""A tiny research database for the pilot check tests."""

from datetime import date

from v2 import config, db

JAN30 = date(2025, 1, 30)
JAN31 = date(2025, 1, 31)
FEB3 = date(2025, 2, 3)
FEB4 = date(2025, 2, 4)
FEB5 = date(2025, 2, 5)
MARCH = date(2025, 3, 21)
APRIL = date(2025, 4, 17)
MAY = date(2025, 5, 16)
NEAR = date(2025, 2, 6)


def research():
    """Three members, and one ticker with smiles, drops and coverage."""
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    con.execute("CREATE TABLE dividend_yield (ticker VARCHAR, date DATE, q DOUBLE)")
    _calendar(con)
    _ranks(con)
    _surface(con)
    _bars(con)
    return con


def _calendar(con) -> None:
    for day in (JAN30, JAN31, FEB3, FEB4, FEB5):
        con.execute("INSERT INTO session (date) VALUES (?)", [day])


def _ranks(con) -> None:
    # AAA 10, CCC 20, BBB 30. Index 1 is CCC. February volume must not count.
    _member(con, "AAA")
    _member(con, "BBB")
    _member(con, "CCC")
    _stock(con, "AAA", JAN31, 2, 5)
    _stock(con, "BBB", JAN31, 6, 5)
    _stock(con, "CCC", JAN30, 4, 5)
    _stock(con, "CCC", FEB3, 100, 1_000_000)
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES (?, 0)",
        [FEB3],
    )
    con.execute(
        "INSERT INTO dividend_yield (ticker, date, q) VALUES ('CCC', ?, 0)",
        [FEB3],
    )


def _surface(con) -> None:
    con.executemany(
        """
        INSERT INTO coverage (underlying, date, usable, usable_count_60, eligible)
        VALUES (?, ?, ?, 0, false)
        """,
        [("CCC", FEB3, True), ("CCC", FEB4, True), ("CCC", FEB5, False)],
    )
    con.executemany(
        """
        INSERT INTO surface_feature (
            underlying, date, atm30, skew30, term, atm60, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("CCC", FEB3, 0.2, 0.01, 0.01, 0.21, None),
            ("CCC", FEB4, 0.2, 0.01, 0.01, 0.21, None),
            ("CCC", FEB5, None, None, None, None, "no_bracket"),
        ],
    )
    con.executemany(
        """
        INSERT INTO smile_fit (
            underlying, date, expiry, n_points, dividend_in_window, status
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            ("CCC", FEB3, MARCH, 8, True, None),
            ("CCC", FEB4, MARCH, 5, False, "too_few_points"),
            ("CCC", FEB3, APRIL, 4, False, "bad_fit"),
        ],
    )
    con.executemany(
        """
        INSERT INTO option_iv (contract, date, underlying, expiry, type, status)
        VALUES (?, ?, 'CCC', ?, 'C', 'no_solution')
        """,
        [("nosol-mar", FEB3, MARCH), ("nosol-may", FEB3, MAY)],
    )


def _bars(con) -> None:
    # Each failing bar also fails a later check, so the first reason is the one counted.
    _kept(con, "trades", MARCH, 110, FEB3, 1.0, 9)
    _kept(con, "vwap", MARCH, 110, FEB3, 0.05, 10)
    _kept(con, "strike", MARCH, 140, FEB3, 1.0, 10)
    _kept(con, "otm", MARCH, 90, FEB3, 1.0, 10)
    _kept(con, "pass", MARCH, 110, FEB3, 1.0, 10)
    _kept(con, "days", NEAR, 110, FEB3, 1.0, 1)
    _kept(con, "market", MARCH, 110, FEB5, 1.0, 1)
    _contract(con, "dropped", MARCH, 110, False, "size")
    _bar(con, "dropped", FEB3, 1.0, 1)
    _contract(con, "edge-in", date(2025, 2, 10), 100, False, "root_symbol")
    _contract(con, "edge-out", date(2025, 2, 9), 100, False, "strike")
    _contract(con, "far-in", date(2025, 6, 28), 100, False, "symbol")
    _contract(con, "far-out", date(2025, 6, 29), 100, False, "symbol")
    _contract(con, "other", MARCH, 100, False, "symbol", "ZZZ")


def _member(con, ticker: str) -> None:
    con.execute(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [config.PILOT_RANK_DATE, ticker],
    )


def _stock(con, ticker: str, day, vwap: float, volume: float) -> None:
    con.execute(
        """
        INSERT INTO alpaca_stock_bar (ticker, date, adjustment, vwap, volume)
        VALUES (?, ?, 'raw', ?, ?)
        """,
        [ticker, day, vwap, volume],
    )


def _kept(con, name, expiry, strike, day, price, trades) -> None:
    _contract(con, name, expiry, strike, True, None)
    _bar(con, name, day, price, trades)


def _contract(con, name, expiry, strike, kept, reason, underlying="CCC") -> None:
    con.execute(
        """
        INSERT INTO option_contract (
            contract, underlying, expiry, type, strike, kept, drop_reason
        ) VALUES (?, ?, ?, 'C', ?, ?, ?)
        """,
        [name, underlying, expiry, strike, kept, reason],
    )


def _bar(con, name, day, price, trades) -> None:
    con.execute(
        "INSERT INTO option_bar (contract, date, vwap, trades) VALUES (?, ?, ?, ?)",
        [name, day, price, trades],
    )
