"""A tiny research database for the Surface page tests."""

from datetime import date, timedelta

from v2 import config, db

DAY = date(2025, 2, 3)
NEXT = date(2025, 2, 4)
EXP30 = DAY + timedelta(days=30)
EXP60 = DAY + timedelta(days=60)
EXP90 = DAY + timedelta(days=90)
EXP120 = DAY + timedelta(days=120)


def research():
    """AAPL has four smiles on DAY. NEXT has a feature and no smile. MSFT has a feature."""
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    _smiles(con)
    _points(con)
    _features(con)
    return con


def _smiles(con) -> None:
    # 30-day k range is narrow, so the wings of the z grid fall outside it.
    _smile(con, EXP30, 30, 0.30, -0.10, 0.30, -0.05, 0.05, None)
    _smile(con, EXP60, 60, 0.31, 0.0, 0.0, -0.20, 0.20, None)
    _smile(con, EXP90, 90, 0.40, 0.0, 0.0, -0.01, 0.01, config.STATUS_TOO_FEW_POINTS)
    _smile(con, EXP120, 120, None, None, None, -0.02, 0.02, config.STATUS_TOO_FEW_POINTS)


def _points(con) -> None:
    _point(con, "c-put", EXP30, "P", 96.0, -0.04, 0.32)
    _point(con, "c-call", EXP30, "C", 104.0, 0.04, 0.28)
    _point(con, "c-60", EXP60, "C", 100.0, 0.0, 0.31)
    _point(con, "c-90", EXP90, "C", 100.0, 0.0, 0.40)
    _point(con, "c-120", EXP120, "P", 98.0, -0.02, 0.41)
    # No root: the chart must not draw this bar.
    _point(con, "c-none", EXP30, "C", 110.0, 0.08, None, config.STATUS_NO_SOLUTION)


def _features(con) -> None:
    _feature(con, "AAPL", DAY, 0.30, 0.02, 0.01, 0.31, None)
    _feature(con, "AAPL", NEXT, None, None, None, None, config.STATUS_NO_BRACKET)
    _feature(con, "MSFT", DAY, 0.25, 0.01, 0.0, 0.25, None)


def _smile(con, expiry, days, a, b, c, k_min, k_max, status) -> None:
    con.execute(
        """
        INSERT INTO smile_fit (
            underlying, date, expiry, days, t_years, a, b, c, k_min, k_max, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ["AAPL", DAY, expiry, days, days / config.YEAR_DAYS, a, b, c, k_min, k_max, status],
    )


def _point(con, contract, expiry, kind, strike, k, iv, status=None) -> None:
    con.execute(
        """
        INSERT INTO option_iv (
            contract, date, underlying, expiry, type, strike, k, iv, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [contract, DAY, "AAPL", expiry, kind, strike, k, iv, status],
    )


def _feature(con, ticker, day, atm30, skew30, term, atm60, status) -> None:
    con.execute(
        """
        INSERT INTO surface_feature (
            underlying, date, atm30, skew30, term, atm60, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [ticker, day, atm30, skew30, term, atm60, status],
    )
