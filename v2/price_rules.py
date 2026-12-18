"""PASS, FAIL and EXPLAIN for the four price-source checks.

A raw series jumps when the close before the split, divided by the close
on the split, is within SPLIT_MOVE_BAND of the factor. An adjusted series
is continuous when that ratio is within the same band of 1.
"""

from __future__ import annotations

import statistics
from datetime import date

from v2 import config


def volume_verdict(ratios: list[float]) -> tuple[str, float | None]:
    """PASS inside 0.7–1.3, FAIL below 0.15, EXPLAIN for any other result."""
    median = statistics.median(ratios) if ratios else None
    if len(ratios) != config.VOLUME_CHECK_SESSIONS:
        return "EXPLAIN", median
    if median < config.VOLUME_RATIO_FAIL_BELOW:
        return "FAIL", median
    if config.VOLUME_RATIO_MIN <= median <= config.VOLUME_RATIO_MAX:
        return "PASS", median
    return "EXPLAIN", median


def split_verdict(
    alpaca_raw: float | None,
    alpaca_all: float | None,
    tiingo_close: float | None,
    tiingo_adj: float | None,
    split_factor: float | None,
) -> str:
    """PASS when both raw series jump, both adjusted series do not, and the factor is 10."""
    factor = float(config.SPLIT_CHECK_FACTOR)
    implied = implied_factor(alpaca_raw, alpaca_all)
    if (
        _near(alpaca_raw, factor)
        and _near(alpaca_all, 1.0)
        and _near(tiingo_close, factor)
        and _near(tiingo_adj, 1.0)
        and _exact_factor(split_factor)
        and _near(implied, factor)
    ):
        return "PASS"
    return "FAIL"


def delisted_verdict(dates: list[date]) -> str:
    """PASS when a row falls on CELG's last session and the response is a history."""
    if len(dates) < config.DELISTED_MIN_ROWS:
        return "FAIL"
    if config.DELISTED_LAST_SESSION not in dates:
        return "FAIL"
    return "PASS"


def stray_dates(dates: list[date]) -> list[date]:
    """Dates after CELG's last session. They are listed and do not fail the check."""
    last = config.DELISTED_LAST_SESSION
    return sorted({day for day in dates if day > last})


def close_ratio(before: float | None, after: float | None) -> float | None:
    """Close on the session before the split, divided by the close on the split."""
    return _div(before, after)


def implied_factor(raw_ratio: float | None, adjusted_ratio: float | None) -> float | None:
    """Raw jump divided by the adjusted move. About 10 when the split is the only gap."""
    return _div(raw_ratio, adjusted_ratio)


def _div(left: float | None, right: float | None) -> float | None:
    if left is None or right is None or left <= 0 or right <= 0:
        return None
    return left / right


def _near(value: float | None, target: float) -> bool:
    if value is None or target == 0:
        return False
    return abs(value / target - 1) <= config.SPLIT_MOVE_BAND


def _exact_factor(value: float | None) -> bool:
    if value is None:
        return False
    return abs(value - config.SPLIT_CHECK_FACTOR) <= 1e-6
