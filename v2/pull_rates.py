"""Pull Treasury par yields into treasury_curve.

One CSV per year, from TREASURY_URL. The 3 Mo column is stored as
published, in percent. A year with an ok job_log row is not requested
again. A date on or after 2026-05-01 stays in this raw table; the
export copies only earlier rows.
"""

from __future__ import annotations

import argparse
import time
from datetime import date, datetime, timezone

import requests

from v2 import config, db, http, rate_rows

JOB = "pull_rates"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_args(argv: list[str] | None = None) -> list[int]:
    """Years on the command line, for example --years 2024 2025."""
    args = _parser().parse_args(argv)
    years = list(args.years)
    _check_years(years)
    return years


def run(con, get, years: list[int], clock=_utc_now, sleep=time.sleep) -> int:
    """Apply the schema, pull each year that is not already ok, and return rows written."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    _check_years(years)
    total = 0
    for year in years:
        if _done(con, year):
            continue
        total += _pull_year(con, get, year, clock, sleep)
    return total


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pull Treasury 3-month par yields into treasury_curve."
    )
    parser.add_argument(
        "--years",
        nargs="+",
        type=int,
        required=True,
        help="Calendar years, for example 2023 2024 2025 2026",
    )
    return parser


def _check_years(years: list[int]) -> None:
    if not years:
        raise RuntimeError("no years were given")
    seen = set()
    for year in years:
        if year in seen:
            raise RuntimeError(f"year {year} is listed twice")
        seen.add(year)
        if year < config.TREASURY_FIRST_YEAR or year > config.TREASURY_LAST_YEAR:
            raise RuntimeError(
                f"year {year} is outside "
                f"{config.TREASURY_FIRST_YEAR}-{config.TREASURY_LAST_YEAR}"
            )


def _done(con, year: int) -> bool:
    found = con.execute(
        """
        SELECT 1 FROM job_log
        WHERE job = ? AND status = 'ok' AND args = ?
        LIMIT 1
        """,
        [JOB, _args(year)],
    ).fetchone()
    return found is not None


def _pull_year(con, get, year: int, clock, sleep) -> int:
    started = clock()
    try:
        text = _fetch(con, get, year, clock, sleep)
        rows = rate_rows.rows_from(text, year)
        count = _replace_year(con, year, rows)
    except Exception as error:
        _log(con, year, started, clock(), 0, "error", str(error))
        raise
    _log(con, year, started, clock(), count, "ok", None)
    return count


def _fetch(con, get, year: int, clock, sleep) -> str:
    return http.get_text(
        _url(year),
        None,
        None,
        config.TREASURY_SOURCE,
        config.TREASURY_PACE_S,
        con,
        get=get,
        sleep=sleep,
        clock=clock,
    )


def _url(year: int) -> str:
    return config.TREASURY_URL.format(year=year)


def _replace_year(con, year: int, rows: list[tuple]) -> int:
    """Delete this year's dates, then insert the new rows."""
    start = date(year, 1, 1)
    end = date(year, 12, 31)
    con.execute(
        "DELETE FROM treasury_curve WHERE date BETWEEN ? AND ?",
        [start, end],
    )
    if rows:
        con.executemany(
            "INSERT OR REPLACE INTO treasury_curve (date, bill_3m) VALUES (?, ?)",
            rows,
        )
    return len(rows)


def _args(year: int) -> str:
    return f"year={year}"


def _log(con, year: int, started, finished, rows_written: int, status: str, note) -> None:
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [JOB, _args(year), started, finished, rows_written, status, note],
    )


def main() -> None:
    years = parse_args()
    con = db.connect("raw")
    try:
        run(con, requests.get, years)
    finally:
        con.close()


if __name__ == "__main__":
    main()
