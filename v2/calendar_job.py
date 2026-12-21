"""Write NYSE sessions into the session table."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone

import duckdb
from exchange_calendars import get_calendar

from v2 import config, db


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def session_dates(start: date, end: date) -> list[date]:
    """XNYS session dates from start through end, inclusive.

    The calendar is built on this window. The library default is today
    minus 20 years through today plus 1 year, which would later drop 2010.
    """
    calendar = get_calendar(config.CALENDAR_NAME, start=start, end=end)
    labels = calendar.sessions_in_range(start, end)
    return [label.date() for label in labels]


def sessions_covering(start: date, end: date) -> list[date]:
    """Sessions in the window. start and end may be closed days.

    The calendar's first session is the first open day on or after start,
    so a holiday cannot be passed to sessions_in_range.
    """
    calendar = get_calendar(config.CALENDAR_NAME, start=start, end=end)
    return [label.date() for label in calendar.sessions]


def write_sessions(con: duckdb.DuckDBPyConnection, start: date, end: date) -> int:
    """Store one row per session. A rerun replaces the same dates.

    prev_date and next_date are the neighboring sessions inside this
    window. The first row has no prev_date and the last has no next_date.
    A date that is not a session is removed.
    """
    dates = session_dates(start, end)
    if not dates:
        raise RuntimeError("the NYSE calendar returned no sessions")
    _stage(con, dates)
    _replace(con)
    return len(dates)


def run(con: duckdb.DuckDBPyConnection, clock=_utc_now) -> int:
    """Apply the raw schema, write the configured sessions, and log the run."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    started = clock()
    args = _args(config.SESSION_START, config.SESSION_END)
    try:
        count = write_sessions(con, config.SESSION_START, config.SESSION_END)
    except Exception as error:
        _log(con, args, started, clock(), 0, "error", str(error))
        raise
    _log(con, args, started, clock(), count, "ok", None)
    return count


def _stage(con: duckdb.DuckDBPyConnection, dates: list[date]) -> None:
    db.run_sql_file(con, config.SESSION_STAGE_SQL)
    con.execute("DELETE FROM _session_date")
    con.executemany("INSERT INTO _session_date VALUES (?)", [(day,) for day in dates])


def _replace(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        DELETE FROM session
        WHERE date NOT IN (SELECT date FROM _session_date)
        """
    )
    con.execute(
        """
        INSERT INTO session (date, prev_date, next_date)
        SELECT
            date,
            LAG(date) OVER (ORDER BY date),
            LEAD(date) OVER (ORDER BY date)
        FROM _session_date
        ON CONFLICT (date) DO UPDATE SET
            prev_date = excluded.prev_date,
            next_date = excluded.next_date
        """
    )


def _args(start: date, end: date) -> str:
    return f"start={start.isoformat()} end={end.isoformat()}"


def _log(
    con: duckdb.DuckDBPyConnection,
    args: str,
    started: datetime,
    finished: datetime,
    rows_written: int,
    status: str,
    note: str | None,
) -> None:
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ["calendar_job", args, started, finished, rows_written, status, note],
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Write NYSE sessions into the session table."
    )
    parser.parse_args()
    con = db.connect("raw")
    try:
        run(con)
    finally:
        con.close()


if __name__ == "__main__":
    main()
