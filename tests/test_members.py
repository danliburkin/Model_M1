"""Point-in-time membership: package examples, and 100 to 109 names a day."""

from datetime import date, datetime

import pytest
from nasdaq_100_ticker_history import tickers_as_of

from v2 import calendar_job, config, db, members

SAMPLE = date(2020, 6, 1)


def _clock() -> datetime:
    return datetime(2026, 4, 30, 15, 0, 0)


def _tickers(con, day: date) -> set[str]:
    rows = con.execute(
        "SELECT ticker FROM member_day WHERE date = ? ORDER BY ticker",
        [day],
    ).fetchall()
    return {row[0] for row in rows}


def test_readme_examples() -> None:
    assert "AMZN" in tickers_as_of(2020, 6, 1)
    by_year = tuple(
        "OKTA" in tickers_as_of(year, 1, 1) for year in (2020, 2021, 2022, 2023)
    )
    assert by_year == (False, True, True, False)


def test_daily_counts_and_stored_members() -> None:
    con = db.connect(":memory:")
    calendar_job.run(con, clock=_clock)
    count = members.run(con, clock=_clock)
    low, high = con.execute(
        """
        SELECT MIN(n), MAX(n)
        FROM (SELECT COUNT(*) AS n FROM member_day GROUP BY date)
        """
    ).fetchone()
    span = con.execute(
        "SELECT MIN(date), MAX(date), COUNT(DISTINCT date) FROM member_day"
    ).fetchone()
    sessions = con.execute(
        """
        SELECT COUNT(*) FROM session
        WHERE date BETWEEN ? AND ?
        """,
        [config.MEMBER_START, config.MEMBER_END],
    ).fetchone()[0]
    weekends = con.execute(
        """
        SELECT COUNT(*) FROM member_day
        WHERE EXTRACT(DOW FROM date) IN (0, 6)
        """
    ).fetchone()[0]
    stored = _tickers(con, SAMPLE)
    assert config.MEMBER_COUNT_MIN <= low <= high <= config.MEMBER_COUNT_MAX
    assert span == (config.MEMBER_START, config.MEMBER_END, sessions)
    assert weekends == 0
    assert stored == set(tickers_as_of(2020, 6, 1))
    assert "AMZN" in stored
    assert "OKTA" not in stored
    assert count == con.execute("SELECT COUNT(*) FROM member_day").fetchone()[0]
    row = con.execute(
        """
        SELECT job, args, started_at, finished_at, rows_written, status, note
        FROM job_log
        WHERE job = 'members'
        """
    ).fetchone()
    assert row == (
        "members",
        f"start={config.MEMBER_START.isoformat()} end={config.MEMBER_END.isoformat()}",
        _clock(),
        _clock(),
        count,
        "ok",
        None,
    )

    con.execute(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?), (?, ?)",
        [SAMPLE, "NOT_A_MEMBER", date(2010, 6, 1), "AAPL"],
    )
    assert members.run(con, clock=_clock) == count
    assert _tickers(con, SAMPLE) == stored
    outside = con.execute(
        "SELECT COUNT(*) FROM member_day WHERE date < ?",
        [config.MEMBER_START],
    ).fetchone()[0]
    logs = con.execute(
        "SELECT COUNT(*) FROM job_log WHERE job = 'members'"
    ).fetchone()[0]
    assert outside == 0
    assert logs == 2


def test_missing_sessions_are_logged() -> None:
    con = db.connect(":memory:")
    with pytest.raises(RuntimeError, match="calendar_job"):
        members.run(con, clock=_clock)
    row = con.execute(
        "SELECT status, rows_written, note FROM job_log WHERE job = 'members'"
    ).fetchone()
    assert row[0] == "error"
    assert row[1] == 0
    assert "calendar_job" in row[2]
    left = con.execute("SELECT COUNT(*) FROM member_day").fetchone()[0]
    assert left == 0
