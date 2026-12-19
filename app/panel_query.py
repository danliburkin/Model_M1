"""Read the rows the Panel map and Company pages draw. The caller opens the database."""

from __future__ import annotations

from datetime import date

from v2 import config

_PANEL_DATES = """
SELECT MIN(date), MAX(date)
FROM panel_day
"""

_PANEL_ROWS = """
SELECT ticker, date, atm30, skew30, term, usable, eligible
FROM panel_day
WHERE date >= ? AND date <= ?
ORDER BY ticker, date
"""

_COMPANY_TICKERS = """
SELECT ticker FROM panel_day
UNION
SELECT underlying FROM surface_feature
ORDER BY 1
"""

_COMPANY_SERIES = """
WITH days AS (
    SELECT date FROM panel_day WHERE ticker = ?
    UNION
    SELECT date FROM surface_feature WHERE underlying = ?
)
SELECT days.date, surface_feature.atm30, surface_feature.skew30, surface_feature.term
FROM days
LEFT JOIN surface_feature
    ON surface_feature.underlying = ?
   AND surface_feature.date = days.date
ORDER BY days.date
"""

_DAY0 = """
SELECT DISTINCT day0
FROM event
WHERE ticker = ? AND keep = TRUE AND day0 IS NOT NULL
ORDER BY day0
"""


def panel_span(con) -> tuple[date, date] | None:
    """First and last panel_day dates, or None when the panel is empty."""
    start, end = con.execute(_PANEL_DATES).fetchone()
    if start is None or end is None:
        return None
    return start, end


def panel_rows(con, start: date, end: date) -> list[dict]:
    """Member sessions in the date range, with the map fields. Nulls stay null."""
    rows = []
    for row in con.execute(_PANEL_ROWS, [start, end]).fetchall():
        rows.append(_panel_row(row))
    return rows


def company_tickers(con) -> list[str]:
    """Members and any name that has a feature row, A to Z. QQQ and SPY are included."""
    return [row[0] for row in con.execute(_COMPANY_TICKERS).fetchall()]


def company_series(con, ticker: str) -> list[dict]:
    """One row per session for this name. A missing feature stays null."""
    rows = []
    for row in con.execute(_COMPANY_SERIES, [ticker, ticker, ticker]).fetchall():
        rows.append(_feature_row(row))
    return rows


def day0_dates(con, ticker: str) -> list[date]:
    """Kept earnings day-0 dates for this ticker. Dropped events are left out."""
    return [row[0] for row in con.execute(_DAY0, [ticker]).fetchall()]


def map_fields() -> tuple[str, ...]:
    """The feature and flag names the panel map can draw."""
    return config.PANEL_MAP_FIELDS


def _panel_row(row: tuple) -> dict:
    ticker, day, atm30, skew30, term, usable, eligible = row
    return {
        "ticker": ticker,
        "date": day,
        "atm30": _float(atm30),
        "skew30": _float(skew30),
        "term": _float(term),
        "usable": usable,
        "eligible": eligible,
    }


def _feature_row(row: tuple) -> dict:
    day, atm30, skew30, term = row
    return {
        "date": day,
        "atm30": _float(atm30),
        "skew30": _float(skew30),
        "term": _float(term),
    }


def _float(value):
    if value is None:
        return None
    return float(value)
