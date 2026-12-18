"""Write point-in-time Nasdaq-100 membership into member_day."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone

import duckdb
import pandas as pd
from nasdaq_100_ticker_history import tickers_as_of

from v2 import config, db


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def tickers_on(day: date) -> list[str]:
    """Symbols in the index on this date, alphabetical.

    The symbol is the one that traded that day: PCLN in 2014, BKNG later.
    """
    return sorted(tickers_as_of(day.year, day.month, day.day))


def membership_dates(con: duckdb.DuckDBPyConnection) -> list[date]:
    """Sessions from MEMBER_START through MEMBER_END."""
    rows = con.execute(
        """
        SELECT date
        FROM session
        WHERE date BETWEEN ? AND ?
        ORDER BY date
        """,
        [config.MEMBER_START, config.MEMBER_END],
    ).fetchall()
    return [row[0] for row in rows]


def write_members(con: duckdb.DuckDBPyConnection, dates: list[date]) -> int:
    """One row per session and member. A rerun replaces the whole table."""
    if not dates:
        raise RuntimeError(
            "no sessions in the membership window; run calendar_job first"
        )
    rows = [(day, ticker) for day in dates for ticker in tickers_on(day)]
    if not rows:
        raise RuntimeError("the membership package returned no tickers")
    _stage(con, rows)
    _replace(con)
    return len(rows)


def run(con: duckdb.DuckDBPyConnection, clock=_utc_now) -> int:
    """Apply the raw schema, write member_day, and log the run."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    started = clock()
    args = _args(config.MEMBER_START, config.MEMBER_END)
    try:
        count = write_members(con, membership_dates(con))
    except Exception as error:
        _log(con, args, started, clock(), 0, "error", str(error))
        raise
    _log(con, args, started, clock(), count, "ok", None)
    return count


def _stage(con: duckdb.DuckDBPyConnection, rows: list[tuple[date, str]]) -> None:
    # One INSERT. executemany of these rows takes about a minute on DuckDB 1.1.3.
    # A frame column of dtype str is rejected; datetime64 and StringDtype load.
    frame = pd.DataFrame(rows, columns=["date", "ticker"])
    frame["date"] = pd.to_datetime(frame["date"])
    frame["ticker"] = frame["ticker"].astype("string")
    con.register("_member_frame", frame)


def _replace(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("DELETE FROM member_day")
    con.execute(
        """
        INSERT OR REPLACE INTO member_day (date, ticker)
        SELECT date, ticker FROM _member_frame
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
        ["members", args, started, finished, rows_written, status, note],
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Write Nasdaq-100 membership into member_day."
    )
    parser.parse_args()
    con = db.connect("raw")
    try:
        run(con)
    finally:
        con.close()


if __name__ == "__main__":
    main()
