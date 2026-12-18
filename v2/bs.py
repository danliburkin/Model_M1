"""European Black–Scholes with a continuous dividend yield.

A call is kind C and a put is kind P. The forward grows the spot at r − q.
"""

from __future__ import annotations

import math

from scipy.optimize import brentq

from v2.config import IV_MAX, IV_MIN, IV_XTOL, OPTION_TYPES


def forward(spot: float, t_years: float, r: float, q: float) -> float:
    """F = S · e^((r − q) T)."""
    return spot * math.exp((r - q) * t_years)


def bs_price(
    spot: float,
    strike: float,
    t_years: float,
    r: float,
    q: float,
    sigma: float,
    kind: str,
) -> float:
    """Price of one European call or put."""
    _require_kind(kind)
    vol_time = sigma * math.sqrt(t_years)
    d1 = _d1(spot, strike, t_years, r, q, vol_time)
    d2 = d1 - vol_time
    stock = spot * math.exp(-q * t_years)
    cash = strike * math.exp(-r * t_years)
    if kind == "C":
        return stock * _normal_cdf(d1) - cash * _normal_cdf(d2)
    return cash * _normal_cdf(-d2) - stock * _normal_cdf(-d1)


def implied_vol(
    price: float,
    spot: float,
    strike: float,
    t_years: float,
    r: float,
    q: float,
    kind: str,
) -> float | None:
    """Volatility in [0.01, 5] that matches price, or None when none does."""
    _require_kind(kind)

    def gap(sigma: float) -> float:
        return bs_price(spot, strike, t_years, r, q, sigma, kind) - price

    at_low = gap(IV_MIN)
    at_high = gap(IV_MAX)
    if at_low == 0.0:
        return float(IV_MIN)
    if at_high == 0.0:
        return float(IV_MAX)
    if not _brackets(at_low, at_high):
        return None
    return float(brentq(gap, IV_MIN, IV_MAX, xtol=IV_XTOL))


def _d1(
    spot: float,
    strike: float,
    t_years: float,
    r: float,
    q: float,
    vol_time: float,
) -> float:
    # σ√T is passed in. Half its square is the σ²/2 term in d1.
    carry = (r - q) * t_years + 0.5 * vol_time * vol_time
    return (math.log(spot / strike) + carry) / vol_time


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _require_kind(kind: str) -> None:
    if kind not in OPTION_TYPES:
        raise ValueError("kind must be C or P")


def _brackets(at_low: float, at_high: float) -> bool:
    if not math.isfinite(at_low) or not math.isfinite(at_high):
        return False
    return at_low * at_high < 0.0
