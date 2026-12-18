"""Volume-weighted quadratic smile for one expiry.

The fit is used only when ATM vol is positive and each side of the forward
has two strikes inside |z| ≤ 1.5. Other fits are stored and then ignored.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from v2 import config

_POINTS = """
SELECT underlying, date, expiry, days, t_years, k, iv, COALESCE(volume, 0)
FROM option_iv
WHERE date BETWEEN ? AND ?
  AND iv IS NOT NULL
ORDER BY underlying, date, expiry, k
"""

FIT_INSERT = """
INSERT OR REPLACE INTO smile_fit (
    underlying, date, expiry, days, t_years, a, b, c, n_points, n_left, n_right,
    k_min, k_max, dispersion, dividend_in_window, status
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def fit_rows(con, start: date, end: date, ex_dates: dict) -> list[tuple]:
    """One smile_fit row per expiry that has at least one solved vol."""
    grouped: dict[tuple, list[dict]] = {}
    for raw in con.execute(_POINTS, [start, end]).fetchall():
        key, point = _point(raw)
        grouped.setdefault(key, []).append(point)
    rows = []
    for key, points in grouped.items():
        rows.append(_fit_tuple(key, points, ex_dates))
    return rows


def ex_dates(con) -> dict[str, list[date]]:
    """Ex-dividend dates with a non-zero cash dividend, per ticker."""
    found: dict[str, list[date]] = {}
    query = """
        SELECT ticker, date
        FROM tiingo_daily
        WHERE div_cash IS NOT NULL AND div_cash <> 0
        ORDER BY ticker, date
    """
    for ticker, ex_date in con.execute(query).fetchall():
        found.setdefault(ticker, []).append(ex_date)
    return found


def dividend_in_window(ex_dates: list[date], day: date, expiry: date) -> bool:
    """True when an ex-date falls in (day, expiry]."""
    for ex_date in ex_dates:
        if day < ex_date <= expiry:
            return True
    return False


def fit_smile(k, iv, weights) -> tuple[float, float, float]:
    """Volume-weighted least squares: iv = a + b·k + c·k²."""
    design = []
    target = []
    for strike_k, vol, weight in zip(k, iv, weights, strict=True):
        # Scaling each row by √weight is weighted least squares.
        scale = math.sqrt(weight)
        design.append((scale, scale * strike_k, scale * strike_k * strike_k))
        target.append(scale * vol)
    fitted = np.linalg.lstsq(design, target, rcond=None)
    coeff_a, coeff_b, coeff_c = fitted[0]
    return float(coeff_a), float(coeff_b), float(coeff_c)


def fit_points(points: list[dict], t_years: float) -> dict:
    """Fit one expiry. A NULL status means the smile is used for features."""
    ks = [point["k"] for point in points]
    result = _blank(points, ks)
    weights = [point["volume"] for point in points]
    if len(points) < 3 or not _weights_ok(weights):
        return result
    ivs = [point["iv"] for point in points]
    coeff_a, coeff_b, coeff_c = fit_smile(ks, ivs, weights)
    result["a"] = coeff_a
    result["b"] = coeff_b
    result["c"] = coeff_c
    result["dispersion"] = _dispersion(ks, ivs, weights, coeff_a, coeff_b, coeff_c)
    if coeff_a <= 0:
        result["status"] = config.STATUS_BAD_FIT
        return result
    left, right = _sides(ks, coeff_a, t_years)
    result["n_left"] = left
    result["n_right"] = right
    if left < config.MIN_SIDE_STRIKES or right < config.MIN_SIDE_STRIKES:
        result["status"] = config.STATUS_TOO_FEW_POINTS
        return result
    result["status"] = None
    return result


def _point(raw: tuple) -> tuple[tuple, dict]:
    underlying, day, expiry, days, t_years, k, iv, volume = raw
    key = (underlying, day, expiry, int(days), float(t_years))
    point = {"k": float(k), "iv": float(iv), "volume": float(volume)}
    return key, point


def _fit_tuple(key: tuple, points: list[dict], dividends: dict) -> tuple:
    underlying, day, expiry, days, t_years = key
    fitted = fit_points(points, t_years)
    flag = dividend_in_window(dividends.get(underlying, []), day, expiry)
    return (
        underlying, day, expiry, days, t_years,
        fitted["a"], fitted["b"], fitted["c"], fitted["n_points"],
        fitted["n_left"], fitted["n_right"], fitted["k_min"], fitted["k_max"],
        fitted["dispersion"], flag, fitted["status"],
    )


def _blank(points: list[dict], ks: list[float]) -> dict:
    return {
        "a": None,
        "b": None,
        "c": None,
        "n_points": len(points),
        "n_left": None,
        "n_right": None,
        "k_min": min(ks) if ks else None,
        "k_max": max(ks) if ks else None,
        "dispersion": None,
        "status": config.STATUS_TOO_FEW_POINTS,
    }


def _weights_ok(weights: list[float]) -> bool:
    total = 0.0
    for weight in weights:
        if not math.isfinite(weight) or weight < 0:
            return False
        total += weight
    return total > 0


def _dispersion(ks, ivs, weights, coeff_a, coeff_b, coeff_c) -> float:
    numerator = 0.0
    denominator = 0.0
    for strike_k, vol, weight in zip(ks, ivs, weights):
        residual = vol - (coeff_a + coeff_b * strike_k + coeff_c * strike_k * strike_k)
        numerator += weight * residual * residual
        denominator += weight
    return math.sqrt(numerator / denominator)


def _sides(ks, coeff_a, t_years) -> tuple[int, int]:
    # z = k / (σ_ATM · √T). Left is −1.5 ≤ z < 0. Right is 0 < z ≤ 1.5.
    width = coeff_a * math.sqrt(t_years)
    left = 0
    right = 0
    for strike_k in ks:
        z = strike_k / width
        if -config.SMILE_ABS_Z <= z < 0.0:
            left += 1
        elif 0.0 < z <= config.SMILE_ABS_Z:
            right += 1
    return left, right
