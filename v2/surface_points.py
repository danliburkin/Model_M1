"""One implied vol per kept option bar.

A bar outside 7 to 120 days, or with no spot, bill or dividend, or that
fails the trade, price or strike filter, or that is not out of the money,
is left out. No root is stored with status no_solution.
"""

from __future__ import annotations

import math
from datetime import date

from v2 import bs, config

# Latest 3-month bill on or before the session. q is the trailing yield.
_CANDIDATES = """
SELECT
    bars.contract,
    bars.date,
    contracts.underlying,
    contracts.expiry,
    contracts.type,
    contracts.strike,
    date_diff('day', bars.date, contracts.expiry) AS days,
    spot.vwap AS spot_vwap,
    (
        SELECT curve.bill_3m
        FROM treasury_curve AS curve
        WHERE curve.date <= bars.date
        ORDER BY curve.date DESC
        LIMIT 1
    ) AS bill_3m,
    div.q,
    bars.vwap AS price,
    bars.volume,
    bars.trades
FROM option_bar AS bars
JOIN option_contract AS contracts
    ON contracts.contract = bars.contract
JOIN alpaca_stock_bar AS spot
    ON spot.ticker = contracts.underlying
   AND spot.date = bars.date
   AND spot.adjustment = 'raw'
JOIN dividend_yield AS div
    ON div.ticker = contracts.underlying
   AND div.date = bars.date
WHERE contracts.kept
  AND bars.date BETWEEN ? AND ?
  AND date_diff('day', bars.date, contracts.expiry) BETWEEN ? AND ?
"""

IV_INSERT = """
INSERT OR REPLACE INTO option_iv (
    contract, date, underlying, expiry, type, strike, days, t_years,
    spot_vwap, r, q, forward, k, price, volume, iv, status
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def iv_rows(con, start: date, end: date) -> list[tuple]:
    """option_iv rows for kept bars in the window that pass the filters."""
    found = []
    bounds = [start, end, config.MIN_DAYS, config.MAX_DAYS]
    for raw in con.execute(_CANDIDATES, bounds).fetchall():
        row = iv_row(raw)
        if row is not None:
            found.append(row)
    return found


def filter_reason(trades, price, strike, spot) -> str | None:
    """First failing filter, or None when the bar is eligible for a vol."""
    if trades is None or trades < config.MIN_TRADES:
        return config.FILTER_TRADES
    if price is None or not math.isfinite(price) or price < config.MIN_VWAP:
        return config.FILTER_VWAP
    if strike is None or not math.isfinite(strike):
        return config.FILTER_STRIKE
    ratio = strike / spot
    if ratio < config.MIN_STRIKE_RATIO or ratio > config.MAX_STRIKE_RATIO:
        return config.FILTER_STRIKE
    return None


def is_otm(kind: str, strike: float, forward: float) -> bool:
    """Puts below the forward, calls above. A strike on the forward is not."""
    if kind == "P":
        return strike < forward
    if kind == "C":
        return strike > forward
    raise ValueError("kind must be C or P")


def continuous_rate(bill_percent: float) -> float:
    """r = 2·ln(1 + y/200), y the par yield in percent."""
    return config.RATE_FACTOR * math.log(1 + bill_percent / config.RATE_DIVISOR)


def bar_skip(kind, strike, days, spot, bill, q, price, trades) -> str | None:
    """Why a kept bar is left out of option_iv. None means a vol is attempted.

    Order: days, missing spot or bill, NULL q, trades, VWAP, strike, not OTM.
    """
    if days is None or days < config.MIN_DAYS or days > config.MAX_DAYS:
        return config.FILTER_DAYS
    if not _spot_and_bill_ok(spot, bill):
        return config.FILTER_MARKET
    if q is None or not math.isfinite(q):
        return config.FILTER_NO_DIVIDEND_DATA
    reason = filter_reason(trades, price, strike, float(spot))
    if reason is not None:
        return reason
    grown = bs.forward(
        float(spot),
        days / config.YEAR_DAYS,
        continuous_rate(float(bill)),
        float(q),
    )
    if not is_otm(kind, float(strike), grown):
        return config.FILTER_OTM
    return None


def iv_row(raw: tuple) -> tuple | None:
    """One option_iv row, or None when the bar is filtered or not OTM."""
    fields = _fields(raw)
    if fields is None or _left_out(fields):
        return None
    t_years = fields["days"] / config.YEAR_DAYS
    rate = continuous_rate(fields["bill"])
    grown = bs.forward(fields["spot"], t_years, rate, fields["q"])
    moneyness = math.log(fields["strike"] / grown)
    iv = bs.implied_vol(
        fields["price"],
        fields["spot"],
        fields["strike"],
        t_years,
        rate,
        fields["q"],
        fields["kind"],
    )
    status = None if iv is not None else config.STATUS_NO_SOLUTION
    return (
        fields["contract"], fields["day"], fields["underlying"], fields["expiry"],
        fields["kind"], fields["strike"], fields["days"], t_years, fields["spot"],
        rate, fields["q"], grown, moneyness, fields["price"], fields["volume"], iv, status,
    )


def _left_out(fields: dict) -> bool:
    return bar_skip(
        fields["kind"], fields["strike"], fields["days"], fields["spot"],
        fields["bill"], fields["q"], fields["price"], fields["trades"],
    ) is not None


def _fields(raw: tuple) -> dict | None:
    (
        contract, day, underlying, expiry, kind, strike, days,
        spot, bill, q, price, volume, trades,
    ) = raw
    if not _market_ok(spot, bill, q):
        return None
    return {
        "contract": contract,
        "day": day,
        "underlying": underlying,
        "expiry": expiry,
        "kind": kind,
        "strike": _as_float(strike),
        "days": int(days),
        "spot": float(spot),
        "bill": float(bill),
        "q": float(q),
        "price": _as_float(price),
        "volume": volume,
        "trades": trades,
    }


def _as_float(value) -> float | None:
    if value is None:
        return None
    return float(value)


def _spot_and_bill_ok(spot, bill) -> bool:
    if spot is None or bill is None:
        return False
    if not math.isfinite(spot) or spot <= 0:
        return False
    return math.isfinite(bill) and bill > -config.RATE_DIVISOR


def _market_ok(spot, bill, q) -> bool:
    if not _spot_and_bill_ok(spot, bill) or q is None:
        return False
    return math.isfinite(q)
