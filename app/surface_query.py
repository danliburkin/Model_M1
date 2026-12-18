"""Read the rows the Surface page draws. The caller opens the database."""

from __future__ import annotations

from datetime import date

_TICKERS = """
SELECT DISTINCT underlying
FROM surface_feature
ORDER BY underlying
"""

_DATES = """
SELECT date
FROM surface_feature
WHERE underlying = ?
ORDER BY date
"""

_FITS = """
SELECT expiry, days, t_years, a, b, c, k_min, k_max, status
FROM smile_fit
WHERE underlying = ? AND date = ?
ORDER BY days, expiry
"""

_POINTS = """
SELECT expiry, type, strike, k, iv
FROM option_iv
WHERE underlying = ? AND date = ? AND iv IS NOT NULL
ORDER BY expiry, k
"""

_FEATURE = """
SELECT atm30, skew30, term, atm60, status
FROM surface_feature
WHERE underlying = ? AND date = ?
"""


def tickers(con) -> list[str]:
    """Tickers that have a feature row, A to Z."""
    return [row[0] for row in con.execute(_TICKERS).fetchall()]


def feature_dates(con, ticker: str) -> list[date]:
    """Sessions that have a feature row for this ticker, oldest first."""
    return [row[0] for row in con.execute(_DATES, [ticker]).fetchall()]


def smile_fits(con, ticker: str, day: date) -> list[dict]:
    """Every stored smile that session, kept and rejected, shortest expiry first."""
    return [_fit(row) for row in con.execute(_FITS, [ticker, day]).fetchall()]


def contract_points(con, ticker: str, day: date) -> list[dict]:
    """Solved contract vols. A bar with no root is left out."""
    return [_point(row) for row in con.execute(_POINTS, [ticker, day]).fetchall()]


def feature_row(con, ticker: str, day: date) -> dict | None:
    """The feature row, or None when that session was not built."""
    row = con.execute(_FEATURE, [ticker, day]).fetchone()
    if row is None:
        return None
    atm30, skew30, term, atm60, status = row
    return {
        "atm30": _float(atm30),
        "skew30": _float(skew30),
        "term": _float(term),
        "atm60": _float(atm60),
        "status": status,
    }


def _fit(row: tuple) -> dict:
    names = ("expiry", "days", "t_years", "a", "b", "c", "k_min", "k_max", "status")
    fit = {}
    for name, value in zip(names, row, strict=True):
        fit[name] = value
    fit["days"] = int(fit["days"])
    for name in ("t_years", "a", "b", "c", "k_min", "k_max"):
        fit[name] = _float(fit[name])
    return fit


def _point(row: tuple) -> dict:
    expiry, kind, strike, k, iv = row
    return {
        "expiry": expiry,
        "type": kind,
        "strike": float(strike),
        "k": float(k),
        "iv": float(iv),
    }


def _float(value):
    if value is None:
        return None
    return float(value)
