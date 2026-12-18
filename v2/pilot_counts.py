"""Usable share, smile totals and feature statuses for the pilot window."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from v2 import config

_USABLE = """
SELECT underlying, COUNT(*)
FROM coverage
WHERE usable
  AND date BETWEEN ? AND ?
  AND underlying IN ({marks})
GROUP BY underlying
"""

_FITS = """
SELECT
    underlying,
    expiry,
    COUNT(*),
    COALESCE(SUM(n_points), 0),
    SUM(CASE WHEN status IS NULL THEN 1 ELSE 0 END),
    SUM(CASE WHEN status = ? THEN 1 ELSE 0 END),
    SUM(CASE WHEN status = ? THEN 1 ELSE 0 END),
    SUM(CASE
        WHEN status IS NOT NULL AND status <> ? AND status <> ? THEN 1
        ELSE 0
    END),
    SUM(CASE WHEN dividend_in_window THEN 1 ELSE 0 END)
FROM smile_fit
WHERE date BETWEEN ? AND ?
  AND underlying IN ({marks})
GROUP BY underlying, expiry
"""

_MISSED = """
SELECT underlying, expiry, COUNT(*)
FROM option_iv
WHERE status = ?
  AND date BETWEEN ? AND ?
  AND underlying IN ({marks})
GROUP BY underlying, expiry
"""

_STATUS = """
SELECT underlying, COALESCE(status, 'kept'), COUNT(*)
FROM surface_feature
WHERE date BETWEEN ? AND ?
  AND underlying IN ({marks})
GROUP BY underlying, COALESCE(status, 'kept')
"""


@dataclass(frozen=True)
class Usable:
    """Usable sessions of one ticker over the pilot window."""

    ticker: str
    sessions: int
    usable: int


@dataclass(frozen=True)
class Smile:
    """One ticker and expiry, summed over the pilot sessions."""

    ticker: str
    expiry: date
    sessions: int
    points: int
    fits: int
    too_few: int
    bad_fit: int
    other: int
    dividend: int
    no_solution: int


@dataclass(frozen=True)
class StatusRow:
    """Feature status counts. A resolved row is stored as kept."""

    ticker: str
    status: str
    sessions: int


def usable_rows(con, names: tuple[str, ...]) -> list[Usable]:
    """One row per pilot name. A day with no coverage row is not usable."""
    sessions = session_count(con)
    found = {
        ticker: int(count)
        for ticker, count in run(con, _USABLE, names, window())
    }
    return [Usable(name, sessions, found.get(name, 0)) for name in names]


def smile_rows(con, names: tuple[str, ...]) -> list[Smile]:
    """Smiles plus expiries that only have an unsolved vol."""
    fits = _fit_map(con, names)
    missed = _miss_map(con, names)
    rows = []
    for ticker in names:
        for expiry in _expiries(fits, missed, ticker):
            rows.append(_smile(ticker, expiry, fits.get((ticker, expiry)), missed))
    return rows


def status_rows(con, names: tuple[str, ...]) -> list[StatusRow]:
    """Feature statuses. NULL in the table is returned as kept."""
    found: dict[str, list[tuple[str, int]]] = {}
    for ticker, status, count in run(con, _STATUS, names, window()):
        found.setdefault(ticker, []).append((status, int(count)))
    rows = []
    for ticker in names:
        for status, count in sorted(found.get(ticker, [])):
            rows.append(StatusRow(ticker, status, count))
    return rows


def session_count(con) -> int:
    """Sessions in the pilot window. An empty window raises."""
    row = con.execute(
        "SELECT COUNT(*) FROM session WHERE date BETWEEN ? AND ?",
        window(),
    ).fetchone()
    sessions = int(row[0])
    if sessions == 0:
        start = config.PILOT_START.isoformat()
        end = config.PILOT_END.isoformat()
        raise RuntimeError(f"no sessions from {start} through {end}")
    return sessions


def window() -> list:
    return [config.PILOT_START, config.PILOT_END]


def run(con, sql: str, names: tuple[str, ...], params: list):
    """Run a query whose IN list is the pilot names."""
    if not names:
        return []
    marks = ", ".join(["?"] * len(names))
    return con.execute(sql.format(marks=marks), [*params, *names]).fetchall()


def as_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    return value


def _fit_map(con, names: tuple[str, ...]) -> dict:
    too_few = config.STATUS_TOO_FEW_POINTS
    bad = config.STATUS_BAD_FIT
    params = [too_few, bad, too_few, bad, *window()]
    found = {}
    for row in run(con, _FITS, names, params):
        found[(row[0], as_date(row[1]))] = tuple(int(value) for value in row[2:])
    return found


def _miss_map(con, names: tuple[str, ...]) -> dict:
    params = [config.STATUS_NO_SOLUTION, *window()]
    return {
        (ticker, as_date(expiry)): int(count)
        for ticker, expiry, count in run(con, _MISSED, names, params)
    }


def _expiries(fits: dict, missed: dict, ticker: str) -> list[date]:
    keys = set(fits) | set(missed)
    return sorted(expiry for name, expiry in keys if name == ticker)


def _smile(ticker: str, expiry: date, base, missed: dict) -> Smile:
    if base is None:
        numbers = (0, 0, 0, 0, 0, 0, 0)
    else:
        numbers = base
    sessions, points, fits, too_few, bad_fit, other, dividend = numbers
    return Smile(
        ticker, expiry, sessions, points, fits, too_few, bad_fit, other,
        dividend, missed.get((ticker, expiry), 0),
    )
