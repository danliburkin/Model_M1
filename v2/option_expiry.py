"""Standard monthly option expiries.

The expiry is the third Friday, or the previous NYSE session when that
Friday is closed. April 2025's third Friday is Good Friday, so that
month's expiry is 2025-04-17. The session table stops on 2026-04-30,
while the last expiry is 2026-08-21, so the dates come from the same
XNYS calendar the calendar job uses and are not written into session.
"""

from __future__ import annotations

from datetime import date, timedelta

from v2 import calendar_job, config

JOB = "pull_options"


def check_window(start: date, end: date) -> None:
    if start > end:
        raise RuntimeError("start is after end")
    if start >= config.HOLDOUT_START or end >= config.HOLDOUT_START:
        raise RuntimeError("the option window includes the holdout")


def expiries(start: date, end: date) -> list[date]:
    """Monthlies from start + 7 days through end + 120 days, inside the configured range."""
    low = max(config.EXPIRY_FIRST, start + timedelta(days=config.OPTION_LIST_LAG_DAYS))
    high = min(config.EXPIRY_LAST, end + timedelta(days=config.OPTION_LIST_LEAD_DAYS))
    if low > high:
        return []
    open_days = _open_days(low, high)
    found = []
    year, month = low.year, low.month
    while (year, month) <= (high.year, high.month):
        day = _month_expiry(year, month, open_days)
        if low <= day <= high:
            found.append(day)
        year, month = _next_month(year, month)
    return found


def third_friday(year: int, month: int) -> date:
    """The third Friday of a month, before the holiday adjustment."""
    first = date(year, month, 1)
    days_until_friday = (4 - first.weekday()) % 7
    return first + timedelta(days=days_until_friday + 14)


def bar_window(expiry: date, start: date, end: date) -> tuple[date, date]:
    """Dates requested for one expiry, clipped to the command and the option window."""
    lookback = expiry - timedelta(days=config.OPTION_BAR_LOOKBACK_DAYS)
    bar_start = max(start, config.OPTION_START, lookback)
    day_before = expiry - timedelta(days=1)
    bar_end = min(end, config.OPTION_END, day_before)
    return bar_start, bar_end


def pair_args(underlying: str, expiry: date, start: date, end: date) -> str:
    """Identity of one finished pair and window. A matching ok row is not pulled again."""
    return (
        f"underlying={underlying} expiry={expiry.isoformat()} "
        f"start={start.isoformat()} end={end.isoformat()}"
    )


def _open_days(low: date, high: date) -> set[date]:
    first = date(low.year, low.month, 1) - timedelta(days=7)
    return set(calendar_job.sessions_covering(first, high))


def _month_expiry(year: int, month: int, open_days: set[date]) -> date:
    friday = third_friday(year, month)
    if friday in open_days:
        return friday
    earlier = sorted(day for day in open_days if day < friday)
    if not earlier:
        raise RuntimeError(f"no NYSE session before {friday.isoformat()}")
    return earlier[-1]


def _next_month(year: int, month: int) -> tuple[int, int]:
    if month == 12:
        return year + 1, 1
    return year, month + 1
