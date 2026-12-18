"""Read ATM, skew and term from the kept smiles.

Total variance is linear in time between the two expiries around the target.
A target that lands on an expiry uses that expiry alone.
"""

from __future__ import annotations

import math
from datetime import date

from v2 import config

_FITS = """
SELECT underlying, date, days, t_years, a, b, c, k_min, k_max, status
FROM smile_fit
WHERE date BETWEEN ? AND ?
ORDER BY underlying, date, days
"""

FEATURE_INSERT = """
INSERT OR REPLACE INTO surface_feature (
    underlying, date, atm30, skew30, term, atm60, status
) VALUES (?, ?, ?, ?, ?, ?, ?)
"""


def feature_rows(con, start: date, end: date) -> list[tuple]:
    """One surface_feature row per day that has a smile, kept or not."""
    by_day: dict[tuple, list[dict]] = {}
    for raw in con.execute(_FITS, [start, end]).fetchall():
        key, fit = _kept(raw)
        fits = by_day.setdefault(key, [])
        if fit is not None:
            fits.append(fit)
    rows = []
    for (underlying, day), fits in by_day.items():
        feature = features_for_day(fits)
        rows.append((
            underlying, day, feature["atm30"], feature["skew30"],
            feature["term"], feature["atm60"], feature["status"],
        ))
    return rows


def iv_at(fit: dict, z: float) -> float | None:
    """IV at standardized moneyness z, or None outside [k_min, k_max]."""
    if fit["a"] <= 0:
        return None
    k = z * fit["a"] * math.sqrt(fit["t_years"])
    if k < fit["k_min"] or k > fit["k_max"]:
        return None
    return fit["a"] + fit["b"] * k + fit["c"] * k * k


def interpolate_total_variance(t1: float, w1: float, t2: float, w2: float, t: float) -> float:
    """Total variance linear in time. One expiry returns its own variance."""
    if t1 == t2:
        return w1
    return w1 + (w2 - w1) * (t - t1) / (t2 - t1)


def features_for_day(fits: list[dict]) -> dict:
    """ATM30, SKEW30, ATM60 and TERM. A missing piece stays NULL."""
    atm30, why_atm30 = _level(fits, config.DAYS_30, 0.0)
    put30, why_put = _level(fits, config.DAYS_30, -config.SKEW_Z)
    call30, why_call = _level(fits, config.DAYS_30, config.SKEW_Z)
    atm60, why_atm60 = _level(fits, config.DAYS_60, 0.0)
    skew = None
    if put30 is not None and call30 is not None:
        skew = put30 - call30
    term = None
    if atm60 is not None and atm30 is not None:
        term = atm60 - atm30
    status = _feature_status((why_atm30, why_put, why_call, why_atm60))
    return {
        "atm30": atm30,
        "skew30": skew,
        "term": term,
        "atm60": atm60,
        "status": status,
    }


def _kept(raw: tuple) -> tuple[tuple, dict | None]:
    underlying, day, days, t_years, coeff_a, coeff_b, coeff_c, k_min, k_max, status = raw
    key = (underlying, day)
    if status is not None:
        return key, None
    fit = {
        "days": int(days),
        "t_years": float(t_years),
        "a": float(coeff_a),
        "b": float(coeff_b),
        "c": float(coeff_c),
        "k_min": float(k_min),
        "k_max": float(k_max),
    }
    return key, fit


def _level(fits: list[dict], days: int, z: float) -> tuple[float | None, str | None]:
    pair = _bracket(fits, days)
    if pair is None:
        return None, config.STATUS_NO_BRACKET
    near, far = pair
    near_w = _variance(near, z)
    if near_w is None:
        return None, config.STATUS_OUTSIDE_FIT
    if near["days"] == far["days"]:
        total = near_w
    else:
        far_w = _variance(far, z)
        if far_w is None:
            return None, config.STATUS_OUTSIDE_FIT
        total = interpolate_total_variance(
            near["t_years"], near_w, far["t_years"], far_w, days / config.YEAR_DAYS
        )
    if total <= 0:
        return None, config.STATUS_OUTSIDE_FIT
    return math.sqrt(total / (days / config.YEAR_DAYS)), None


def _bracket(fits: list[dict], days: int):
    near = None
    far = None
    for fit in fits:
        if fit["days"] <= days and (near is None or fit["days"] > near["days"]):
            near = fit
        if fit["days"] >= days and (far is None or fit["days"] < far["days"]):
            far = fit
    if near is None or far is None:
        return None
    return near, far


def _variance(fit: dict, z: float) -> float | None:
    vol = iv_at(fit, z)
    if vol is None or vol <= 0:
        return None
    return vol * vol * fit["t_years"]


def _feature_status(reasons: tuple) -> str | None:
    # A missing expiry is reported ahead of a strike that falls outside a fit.
    if config.STATUS_NO_BRACKET in reasons:
        return config.STATUS_NO_BRACKET
    if config.STATUS_OUTSIDE_FIT in reasons:
        return config.STATUS_OUTSIDE_FIT
    return None
