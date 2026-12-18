"""Tiingo daily JSON: session dates and stored rows.

The published date is midnight UTC on the session. The stored date is
that UTC calendar day. New York would turn 2024-06-10T00:00:00Z into
2024-06-09, and the split check needs 2024-06-10.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

_JSON_FIELDS = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "adjOpen",
    "adjHigh",
    "adjLow",
    "adjClose",
    "adjVolume",
    "divCash",
    "splitFactor",
)


def session_date(stamp: str):
    """UTC calendar date of a Tiingo price timestamp."""
    text = stamp[:-1] + "+00:00" if stamp.endswith("Z") else stamp
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        raise RuntimeError(f"Tiingo date is not a time: {stamp}") from None
    if moment.tzinfo is None:
        raise RuntimeError(f"Tiingo date has no timezone: {stamp}")
    return moment.astimezone(timezone.utc).date()


def rows_from(body: object, item: tuple) -> list[tuple]:
    """Rows for one symbol. A date outside the segment is left out.

    The last copy of a (ticker, date) wins. The stored ticker is the
    member symbol, not the query symbol.
    """
    if not isinstance(body, list):
        raise RuntimeError("Tiingo prices are not a list")
    kept = {}
    for bar in body:
        row = _row(item, bar)
        if row is not None:
            kept[(row[0], row[1])] = row
    return list(kept.values())


def _row(item: tuple, bar: object):
    if not isinstance(bar, dict) or "date" not in bar:
        raise RuntimeError("Tiingo price has no date")
    day = session_date(str(bar["date"]))
    if day < item[2] or day > item[3]:
        return None
    numbers = tuple(_num(bar, key) for key in _JSON_FIELDS)
    return (item[0], day, *numbers)


def _num(bar: dict, key: str) -> float:
    value = bar.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeError(f"Tiingo price is missing {key}")
    number = float(value)
    if not math.isfinite(number):
        raise RuntimeError(f"Tiingo price {key} is not a finite number")
    return number
