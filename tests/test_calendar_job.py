"""NYSE sessions: Good Friday is absent, and the links skip the holiday."""

from datetime import date, datetime

import pytest

from v2 import calendar_job, config, db

GOOD_FRIDAY = date(2025, 4, 18)
THURSDAY = date(2025, 4, 17)
MONDAY = date(2025, 4, 21)


def _clock() -> datetime:
    return datetime(2026, 4, 30, 15, 0, 0)


def _run():
    con = db.connect(":memory:")
    calendar_job.run(con, clock=_clock)
    return con


def test_a_closed_start_still_returns_the_next_session() -> None:
    # 2023-12-25 is Christmas. The calendar's first session is the next day.
    dates = calendar_job.sessions_covering(date(2023, 12, 25), date(2023, 12, 29))
    assert dates[0] == date(2023, 12, 26)
    assert date(2023, 12, 25) not in dates


def test_good_friday_2025_is_absent() -> None:
    con = _run()
    count = con.execute(
        "SELECT COUNT(*) FROM session WHERE date = ?",
        [GOOD_FRIDAY],
    ).fetchone()[0]
    weekends = con.execute(
        "SELECT COUNT(*) FROM session WHERE EXTRACT(DOW FROM date) IN (0, 6)"
    ).fetchone()[0]
    assert count == 0
    assert weekends == 0


def test_prev_and_next_skip_good_friday() -> None:
    con = _run()
    rows = con.execute(
        """
        SELECT date, prev_date, next_date
        FROM session
        WHERE date IN (?, ?)
        ORDER BY date
        """,
        [THURSDAY, MONDAY],
    ).fetchall()
    assert rows == [
        (THURSDAY, date(2025, 4, 16), MONDAY),
        (MONDAY, THURSDAY, date(2025, 4, 22)),
    ]


def test_window_is_the_configured_range() -> None:
    con = _run()
    first = con.execute(
        """
        SELECT date, prev_date
        FROM session
        ORDER BY date
        LIMIT 1
        """
    ).fetchone()
    last = con.execute(
        """
        SELECT date, next_date
        FROM session
        ORDER BY date DESC
        LIMIT 1
        """
    ).fetchone()
    assert first == (config.SESSION_START, None)
    assert last == (config.SESSION_END, None)


def test_rerun_keeps_one_row_per_session_and_drops_the_holiday() -> None:
    con = _run()
    count = con.execute("SELECT COUNT(*) FROM session").fetchone()[0]
    con.execute(
        "INSERT INTO session (date, prev_date, next_date) VALUES (?, NULL, NULL)",
        [GOOD_FRIDAY],
    )
    assert calendar_job.run(con, clock=_clock) == count
    again = con.execute("SELECT COUNT(*) FROM session").fetchone()[0]
    distinct = con.execute("SELECT COUNT(DISTINCT date) FROM session").fetchone()[0]
    holiday = con.execute(
        "SELECT COUNT(*) FROM session WHERE date = ?",
        [GOOD_FRIDAY],
    ).fetchone()[0]
    logs = con.execute("SELECT COUNT(*) FROM job_log").fetchone()[0]
    assert again == count
    assert distinct == count
    assert holiday == 0
    assert logs == 2


def test_job_log_records_an_ok_run() -> None:
    con = _run()
    count = con.execute("SELECT COUNT(*) FROM session").fetchone()[0]
    row = con.execute(
        """
        SELECT job, args, started_at, finished_at, rows_written, status, note
        FROM job_log
        """
    ).fetchone()
    assert row == (
        "calendar_job",
        f"start={config.SESSION_START.isoformat()} end={config.SESSION_END.isoformat()}",
        _clock(),
        _clock(),
        count,
        "ok",
        None,
    )
    assert count > 0


def test_a_failed_run_is_logged(monkeypatch) -> None:
    def boom(con, start, end):
        raise RuntimeError("calendar failed")

    monkeypatch.setattr(calendar_job, "write_sessions", boom)
    con = db.connect(":memory:")
    with pytest.raises(RuntimeError, match="calendar failed"):
        calendar_job.run(con, clock=_clock)
    row = con.execute(
        "SELECT status, rows_written, note FROM job_log"
    ).fetchone()
    assert row == ("error", 0, "calendar failed")
