"""Score sessions, reading dates, and the size window."""

from __future__ import annotations

from datetime import date, timedelta

from v3 import config


def score_ends(report_date: date, when: str | None, sessions: list[date]) -> tuple[date, date] | None:
    """First and last session of the score window, or None if the calendar ends."""
    before = [day for day in sessions if day < report_date]
    after = [day for day in sessions if day > report_date]
    on_day = report_date in set(sessions)
    if not on_day:
        if not before or not after:
            return None
        return before[-1], after[0]
    if when == "Before market open":
        if not before:
            return None
        return before[-1], report_date
    if when == "After market close":
        if not after:
            return None
        return report_date, after[0]
    if not before or not after:
        return None
    return before[-1], after[0]


def last_reading_days(last_close: date, sessions: list[date]) -> list[date]:
    """The session 1 and the session 2 before the last close, newest first."""
    before = [day for day in sessions if day < last_close]
    return list(reversed(before[-2:]))


def earlier_day(last_reading: date, reading_days: set[date]) -> date | None:
    """The earlier reading date under §4.3, or None."""
    target = last_reading - timedelta(days=config.EARLIER_DAYS)
    if target in reading_days:
        return target
    choices = []
    for gap in range(config.EARLIER_MIN, config.EARLIER_MAX + 1):
        day = last_reading - timedelta(days=gap)
        if day in reading_days:
            choices.append(day)
    if not choices:
        return None
    return min(choices, key=lambda day: (abs((last_reading - day).days - config.EARLIER_DAYS), day))


def size_ok(symbol: str, earlier: date, sessions: list[date], prices: set[tuple]) -> bool:
    """True when at least 40 of the 60 sessions up to the earlier reading have a price."""
    up_to = [day for day in sessions if day <= earlier]
    window = up_to[-config.SIZE_SESSIONS :]
    found = sum(1 for day in window if (symbol, day) in prices)
    return found >= config.SIZE_MIN_SESSIONS
