"""Reuse bars already exported by the point-in-time dump, for selected contracts only."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path


def load_ticker(exports_pit: Path, ticker: str) -> dict | None:
    path = exports_pit / f"{ticker}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())


def _at(values, index):
    if not values or index >= len(values):
        return None
    return values[index]


def covered_bars(record: dict, span_start: date, span_end: date) -> list[dict] | None:
    """Bars inside the planned span when the export's own span covers it."""
    if record.get("status") != "ok":
        return None
    span = record.get("span") or []
    if len(span) != 2:
        return None
    if date.fromisoformat(span[0]) > span_start or date.fromisoformat(span[1]) < span_end:
        return None
    bars = record.get("bars") or {}
    rows = []
    for index, raw_day in enumerate(bars.get("d") or []):
        day = date.fromisoformat(raw_day)
        if span_start <= day <= span_end:
            rows.append(
                {
                    "date": day,
                    "open": _at(bars.get("o"), index),
                    "high": _at(bars.get("h"), index),
                    "low": _at(bars.get("l"), index),
                    "close": _at(bars.get("c"), index),
                    "volume": _at(bars.get("v"), index),
                    "vwap": _at(bars.get("vw"), index),
                    "trades": _at(bars.get("n"), index),
                }
            )
    return rows
