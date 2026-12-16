"""XNYS sessions and the standard monthly expiry."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

from panel.const import HISTORY_DAYS, WINDOW_FLOOR

NY = ZoneInfo("America/New_York")
_CALENDAR = None


def xnys():
    global _CALENDAR
    if _CALENDAR is None:
        _CALENDAR = xcals.get_calendar("XNYS")
    return _CALENDAR


def xnys_sessions(start: date, end: date) -> list[date]:
    if start > end:
        return []
    index = xnys().sessions_in_range(start.isoformat(), end.isoformat())
    return [ts.date() for ts in index]


def today_ny(now: datetime | None = None) -> date:
    if now is None:
        now = datetime.now(NY)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=NY)
    else:
        now = now.astimezone(NY)
    return now.date()


def window_start_for(run_date: date) -> date:
    return max(WINDOW_FLOOR, run_date - timedelta(days=HISTORY_DAYS))


def last_session_before(day: date) -> date:
    sessions = xnys_sessions(day - timedelta(days=21), day)
    prior = [session for session in sessions if session < day]
    if not prior:
        raise RuntimeError(f"no XNYS session before {day}")
    return prior[-1]


def third_friday(year: int, month: int) -> date:
    first = date(year, month, 1)
    offset = (4 - first.weekday()) % 7
    return first + timedelta(days=offset + 14)


def session_on_or_before(day: date, sessions: list[date]) -> date | None:
    chosen = None
    for session in sessions:
        if session <= day:
            chosen = session
        else:
            break
    return chosen


def session_on_or_after(day: date, sessions: list[date]) -> date | None:
    for session in sessions:
        if session >= day:
            return session
    return None


def monthly_expiries(window_start: date, window_end: date) -> list[date]:
    """Third Friday, or the previous session when that Friday is closed."""
    horizon = window_end + timedelta(days=100)
    sessions = xnys_sessions(window_start - timedelta(days=10), horizon + timedelta(days=7))
    open_days = set(sessions)
    expiries: list[date] = []
    seen: set[date] = set()
    year, month = window_start.year, window_start.month
    while (year, month) <= (horizon.year, horizon.month):
        friday = third_friday(year, month)
        if friday in open_days:
            expiry = friday
        else:
            expiry = session_on_or_before(friday - timedelta(days=1), sessions)
        if expiry is not None and window_start < expiry <= horizon and expiry not in seen:
            seen.add(expiry)
            expiries.append(expiry)
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return expiries


def session_table_rows(window_start: date, window_end: date) -> list[tuple[date, date | None]]:
    """Sessions from 10 days before the window through the window end, with prev_date."""
    start = window_start - timedelta(days=10)
    wide = xnys_sessions(start - timedelta(days=30), window_end)
    previous = {wide[i]: wide[i - 1] for i in range(1, len(wide))}
    return [(session, previous.get(session)) for session in wide if start <= session <= window_end]


def sessions_after(day: date, count: int) -> list[date]:
    if count <= 0:
        return []
    found = xnys_sessions(day + timedelta(days=1), day + timedelta(days=count * 4 + 21))
    return [session for session in found if session > day][:count]
