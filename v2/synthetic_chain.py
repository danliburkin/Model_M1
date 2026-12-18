"""One day's strikes priced from a known smile.

The 60-day level is the quoted smile plus the term gap. A noisy price is
the model price times a factor drawn uniformly from 1−ε to 1+ε.
The forward strike is left out.
"""

from __future__ import annotations

import math

from v2 import bs, config, surface


def points(coeff: tuple[float, float, float], days: int, noise: float, rng) -> list[dict]:
    """Kept strikes: k, inverted vol and volume."""
    t_years = days / config.YEAR_DAYS
    forward = bs.forward(
        config.SYNTHETIC_SPOT, t_years, config.SYNTHETIC_RATE, config.SYNTHETIC_Q
    )
    found = []
    for strike in _strikes():
        point = _point(coeff, days, t_years, forward, strike, noise, rng)
        if point is not None:
            found.append(point)
    return found


def _point(coeff, days, t_years, forward, strike, noise, rng) -> dict | None:
    kind = _kind(strike, forward)
    if kind is None or not surface.is_otm(kind, strike, forward):
        return None
    k = math.log(strike / forward)
    clean = bs.bs_price(
        config.SYNTHETIC_SPOT, strike, t_years,
        config.SYNTHETIC_RATE, config.SYNTHETIC_Q, _smile_iv(coeff, k, days), kind,
    )
    price = _noisy(clean, noise, rng)
    spot = config.SYNTHETIC_SPOT
    if surface.filter_reason(config.MIN_TRADES, price, strike, spot):
        return None
    solved = bs.implied_vol(
        price, spot, strike, t_years, config.SYNTHETIC_RATE, config.SYNTHETIC_Q, kind,
    )
    if solved is None:
        return None
    return {"k": k, "iv": solved, "volume": config.SYNTHETIC_VOLUME}


def _smile_iv(coeff, k: float, days: int) -> float:
    # ATM60 − ATM30 is +0.01, so only the 60-day level sits above the quoted smile.
    level, slope, curve = coeff
    if days == config.DAYS_60:
        level = level + config.SYNTHETIC_TERM
    return level + slope * k + curve * k * k


def _noisy(price: float, noise: float, rng) -> float:
    if noise == 0.0:
        return price
    return price * (1.0 + float(rng.uniform(-noise, noise)))


def _strikes() -> list[float]:
    step = config.SYNTHETIC_STRIKE_STEP
    count = int(round((config.SYNTHETIC_STRIKE_MAX - config.SYNTHETIC_STRIKE_MIN) / step))
    return [config.SYNTHETIC_STRIKE_MIN + index * step for index in range(count + 1)]


def _kind(strike: float, forward: float) -> str | None:
    if strike < forward:
        return "P"
    if strike > forward:
        return "C"
    return None
