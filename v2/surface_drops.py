"""Count surface filter drops and dividend-window fits, per month.

Each kept contract-day is counted once, at the first skip reason.
dividend_in_window counts smile_fit rows whose flag is true.
"""

from __future__ import annotations

from datetime import date

from v2 import config, surface_points

_BARS = """
SELECT
    contracts.underlying,
    bars.date,
    contracts.type,
    contracts.strike,
    date_diff('day', bars.date, contracts.expiry),
    spot.vwap,
    (
        SELECT curve.bill_3m
        FROM treasury_curve AS curve
        WHERE curve.date <= bars.date
        ORDER BY curve.date DESC
        LIMIT 1
    ),
    div.q,
    bars.vwap,
    bars.trades
FROM option_bar AS bars
JOIN option_contract AS contracts
    ON contracts.contract = bars.contract
LEFT JOIN alpaca_stock_bar AS spot
    ON spot.ticker = contracts.underlying
   AND spot.date = bars.date
   AND spot.adjustment = 'raw'
LEFT JOIN dividend_yield AS div
    ON div.ticker = contracts.underlying
   AND div.date = bars.date
WHERE contracts.kept
  AND bars.date BETWEEN ? AND ?
"""

_DIVIDENDS = """
SELECT underlying, strftime(date, '%Y-%m'), COUNT(*)
FROM smile_fit
WHERE date BETWEEN ? AND ?
  AND dividend_in_window
GROUP BY underlying, strftime(date, '%Y-%m')
"""

INSERT = """
INSERT OR REPLACE INTO surface_month (
    underlying, month, days, market, no_dividend_data, trades, vwap, strike,
    otm, dividend_in_window
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def build(con, start: date, end: date) -> int:
    """Replace the window's month rows and return how many were written."""
    clear(con, start, end)
    rows = month_rows(con, start, end)
    if rows:
        con.executemany(INSERT, rows)
    return len(rows)


def month_rows(con, start: date, end: date) -> list[tuple]:
    """One tuple per underlying and month that has a kept bar or a dividend fit."""
    found = _empty_months(con, start, end)
    _count_drops(con, start, end, found)
    _count_dividends(con, start, end, found)
    return [_as_row(key, found[key]) for key in sorted(found)]


def clear(con, start: date, end: date) -> None:
    con.execute(
        """
        DELETE FROM surface_month
        WHERE month >= strftime(?, '%Y-%m')
          AND month <= strftime(?, '%Y-%m')
        """,
        [start, end],
    )


def _empty_months(con, start: date, end: date) -> dict:
    found = {}
    for underlying, day in con.execute(
        """
        SELECT DISTINCT contracts.underlying, bars.date
        FROM option_bar AS bars
        JOIN option_contract AS contracts
            ON contracts.contract = bars.contract
        WHERE contracts.kept
          AND bars.date BETWEEN ? AND ?
        """,
        [start, end],
    ).fetchall():
        found[_key(underlying, day)] = _zeros()
    return found


def _count_drops(con, start: date, end: date, found: dict) -> None:
    for raw in con.execute(_BARS, [start, end]).fetchall():
        underlying, day, *fields = raw
        reason = _skip(fields)
        if reason is None:
            continue
        found[_key(underlying, day)][reason] += 1


def _count_dividends(con, start: date, end: date, found: dict) -> None:
    for underlying, month, count in con.execute(_DIVIDENDS, [start, end]).fetchall():
        key = (underlying, month)
        bucket = found.setdefault(key, _zeros())
        bucket["dividend_in_window"] = int(count)


def _skip(fields) -> str | None:
    kind, strike, days, spot, bill, q, price, trades = fields
    return surface_points.bar_skip(
        kind,
        _num(strike),
        None if days is None else int(days),
        _num(spot),
        _num(bill),
        _num(q),
        _num(price),
        None if trades is None else int(trades),
    )


def _as_row(key: tuple, counts: dict) -> tuple:
    underlying, month = key
    values = [counts[reason] for reason in config.BAR_SKIP_REASONS]
    return (underlying, month, *values, counts["dividend_in_window"])


def _key(underlying, day) -> tuple[str, str]:
    if hasattr(day, "strftime"):
        month = day.strftime("%Y-%m")
    else:
        month = str(day)[:7]
    return underlying, month


def _zeros() -> dict[str, int]:
    counts = {reason: 0 for reason in config.BAR_SKIP_REASONS}
    counts["dividend_in_window"] = 0
    return counts


def _num(value):
    if value is None:
        return None
    return float(value)
