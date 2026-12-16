"""Bar timestamps and the fields stored from each provider. No price adjustment."""

from __future__ import annotations

from datetime import date, datetime, timezone

from panel.calendar import NY


def bar_date(value) -> date:
    """Calendar date of a bar timestamp in America/New_York."""
    if isinstance(value, (int, float)):
        moment = datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    else:
        text = str(value).replace("Z", "+00:00")
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(NY).date()


def massive_fields(bar: dict) -> dict:
    return {
        "date": bar_date(bar["t"]),
        "open": bar.get("o"),
        "high": bar.get("h"),
        "low": bar.get("l"),
        "close": bar.get("c"),
        "volume": bar.get("v"),
        "vwap": bar.get("vw"),
        "trades": bar.get("n"),
    }


def alpaca_fields(bar: dict) -> dict:
    return massive_fields(bar)


def in_span(day: date, start: date, end: date) -> bool:
    return start <= day <= end
