"""Alpaca stock-bar JSON: New York session dates and stored rows.

A daily bar is timestamped at New York midnight. That is 05:00 UTC in
winter and 04:00 UTC in summer, so the session date is the New York
date of t, not the UTC date.
"""

from __future__ import annotations

import math
from datetime import datetime
from zoneinfo import ZoneInfo

from v2 import config

_NEW_YORK = ZoneInfo("America/New_York")


def ny_date(stamp: str):
    """Calendar date of an Alpaca bar timestamp in New York."""
    text = stamp[:-1] + "+00:00" if stamp.endswith("Z") else stamp
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        raise RuntimeError(f"Alpaca bar timestamp is not a time: {stamp}") from None
    if moment.tzinfo is None:
        raise RuntimeError(f"Alpaca bar timestamp has no timezone: {stamp}")
    return moment.astimezone(_NEW_YORK).date()


def next_token(page: object) -> str | None:
    """The response token to send as page_token on the next request."""
    if not isinstance(page, dict):
        raise RuntimeError("Alpaca bars response is not an object")
    token = page.get("next_page_token")
    if token is None or token == "":
        return None
    if not isinstance(token, str):
        raise RuntimeError("Alpaca next_page_token is not text")
    return token


def query_symbols(batch: list[tuple]) -> list[str]:
    """Symbols to send, once each, in alphabetical order."""
    return sorted({item[1] for item in batch})


def batches(items: list[tuple], size: int) -> list[list[tuple]]:
    """Groups that share an adjustment and a date window, at most `size` long."""
    if size < 1:
        raise RuntimeError("batch size must be at least 1")
    groups = {}
    for item in items:
        groups.setdefault((item[2], item[3], item[4]), []).append(item)
    result = []
    for key in sorted(groups, key=_batch_key):
        ordered = sorted(groups[key], key=lambda item: (item[1], item[0]))
        for start_at in range(0, len(ordered), size):
            result.append(ordered[start_at:start_at + size])
    return result


def rows_from(pages: list, batch: list[tuple]) -> list[tuple]:
    """Bar rows for this batch. A date outside the segment is left out.

    The last copy of a (ticker, date, adjustment) wins. The stored ticker
    is the member symbol, not the query symbol.
    """
    by_query = {}
    for item in batch:
        by_query.setdefault(item[1], []).append(item)
    kept = {}
    for page in pages:
        for query, series in bar_series(page).items():
            for item in by_query.get(query, []):
                for bar in series:
                    row = _row(item, bar)
                    if row is not None:
                        kept[(row[0], row[1], row[2])] = row
    return list(kept.values())


def _batch_key(key: tuple):
    adjustment, start, end = key
    return (config.ADJUSTMENTS.index(adjustment), start, end)


def bar_series(page: object) -> dict:
    if not isinstance(page, dict):
        raise RuntimeError("Alpaca bars response is not an object")
    bars = page.get("bars")
    if bars is None:
        return {}
    if not isinstance(bars, dict):
        raise RuntimeError("Alpaca bars is not an object")
    found = {}
    for query, series in bars.items():
        if not isinstance(series, list):
            raise RuntimeError("Alpaca bars for a symbol are not a list")
        found[str(query).strip().upper()] = series
    return found


def _row(item: tuple, bar: object):
    if not isinstance(bar, dict) or "t" not in bar:
        raise RuntimeError("Alpaca bar has no timestamp")
    day = ny_date(str(bar["t"]))
    if day < item[3] or day > item[4]:
        return None
    return (
        item[0],
        day,
        item[2],
        bar_number(bar, "o"),
        bar_number(bar, "h"),
        bar_number(bar, "l"),
        bar_number(bar, "c"),
        bar_number(bar, "v"),
        bar_number(bar, "vw"),
        bar_trades(bar),
    )


def bar_number(bar: dict, key: str) -> float:
    value = bar.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeError(f"Alpaca bar is missing {key}")
    number = float(value)
    if not math.isfinite(number):
        raise RuntimeError(f"Alpaca bar {key} is not a finite number")
    return number


def bar_trades(bar: dict) -> int:
    number = bar_number(bar, "n")
    if number != int(number):
        raise RuntimeError("Alpaca bar n is not a whole number")
    return int(number)
