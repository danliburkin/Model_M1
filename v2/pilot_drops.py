"""Contract-days removed by a filter, and contracts the pilot pull dropped."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from v2 import config, pilot_counts, surface_points

_BARS = """
SELECT
    contracts.underlying,
    contracts.expiry,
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
  AND contracts.underlying IN ({marks})
"""

_CONTRACTS = """
SELECT underlying, expiry, drop_reason, COUNT(*)
FROM option_contract
WHERE kept = false
  AND expiry BETWEEN ? AND ?
  AND underlying IN ({marks})
GROUP BY underlying, expiry, drop_reason
"""


@dataclass(frozen=True)
class Drops:
    """Contract-days removed, by the first failing check."""

    ticker: str
    expiry: date
    counts: dict


@dataclass(frozen=True)
class ContractDrop:
    """A contract the pilot pull would list, with kept false."""

    ticker: str
    expiry: date
    reason: str
    contracts: int


def listed_expiries() -> tuple[date, date]:
    """Expiries the pilot option pull lists: start + 7 days through end + 120."""
    first = config.PILOT_START + timedelta(days=config.OPTION_LIST_LAG_DAYS)
    last = config.PILOT_END + timedelta(days=config.OPTION_LIST_LEAD_DAYS)
    return first, last


def drop_rows(con, names: tuple[str, ...]) -> list[Drops]:
    """Kept bars in the window, counted once at the first skip reason."""
    found: dict[tuple, dict[str, int]] = {}
    bounds = pilot_counts.window()
    for underlying, expiry, *fields in pilot_counts.run(con, _BARS, names, bounds):
        reason = _skip(fields)
        if reason is None:
            continue
        key = (underlying, pilot_counts.as_date(expiry))
        bucket = found.setdefault(key, {})
        bucket[reason] = bucket.get(reason, 0) + 1
    return _drop_list(found, names)


def contract_drops(con, names: tuple[str, ...]) -> list[ContractDrop]:
    """Not-kept contracts whose expiry falls in the pilot list."""
    first, last = listed_expiries()
    rows = [
        ContractDrop(ticker, pilot_counts.as_date(expiry), reason or "", int(count))
        for ticker, expiry, reason, count in pilot_counts.run(
            con, _CONTRACTS, names, [first, last]
        )
    ]
    order = {name: index for index, name in enumerate(names)}
    rows.sort(key=lambda row: (order[row.ticker], row.expiry, row.reason))
    return rows


def _drop_list(found: dict, names: tuple[str, ...]) -> list[Drops]:
    rows = []
    for ticker in names:
        expiries = sorted(expiry for name, expiry in found if name == ticker)
        for expiry in expiries:
            rows.append(Drops(ticker, expiry, dict(found[(ticker, expiry)])))
    return rows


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


def _num(value):
    if value is None:
        return None
    return float(value)
