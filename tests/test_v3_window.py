"""Reading dates and score windows on invented calendars."""

from datetime import date, timedelta

from v3.window import earlier_day, last_reading_days, score_ends

# 2024-06-03 Monday through 2024-06-07 Friday, and the next Monday.
SESSIONS = [
    date(2024, 6, 3),
    date(2024, 6, 4),
    date(2024, 6, 5),
    date(2024, 6, 6),
    date(2024, 6, 7),
    date(2024, 6, 10),
]


def test_wednesday_after_close_uses_monday_reading():
    ends = score_ends(date(2024, 6, 5), "After market close", SESSIONS)
    assert ends == (date(2024, 6, 5), date(2024, 6, 6))
    candidates = last_reading_days(ends[0], SESSIONS)
    assert candidates == [date(2024, 6, 4), date(2024, 6, 3)]
    reading_days = {date(2024, 6, 3), date(2024, 6, 5)}
    last = next(day for day in candidates if day in reading_days)
    assert last == date(2024, 6, 3)


def test_earlier_reading_prefers_nine_days_when_equally_near():
    last = date(2024, 6, 20)
    days = {last - timedelta(days=5), last - timedelta(days=9)}
    assert earlier_day(last, days) == last - timedelta(days=9)


def test_saturday_report_uses_friday_and_monday():
    sessions = [date(2024, 6, 7), date(2024, 6, 10)]
    assert score_ends(date(2024, 6, 8), None, sessions) == (date(2024, 6, 7), date(2024, 6, 10))


def test_after_close_on_last_day_has_no_end_session():
    sessions = [date(2026, 4, 29), date(2026, 4, 30)]
    assert score_ends(date(2026, 4, 30), "After market close", sessions) is None
