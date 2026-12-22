"""Pull Treasury par yields into treasury_curve.

One CSV per year, from TREASURY_URL. The 3 Mo column is stored as
published, in percent. A year whose latest job_log row is ok with rows
is not requested again. A date after 2026-04-30 is dropped before `3 Mo` is read.
"""

from __future__ import annotations

import argparse
import time
from datetime import date, datetime, timezone

import requests

from v2 import config, db, http, job_units, progress, rate_rows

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
    pending = [year for year in years if not _done(con, year)]
    state = progress.begin(JOB, len(years), len(years) - len(pending), clock)
    total = 0
    failed = 0
    for year in pending:
        try:
            total += _pull_year(con, get, year, clock, sleep, state)
        except RuntimeError:
            failed += 1
    progress.end(state, clock)
    job_units.finish(failed, JOB)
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
    return job_units.done(con, JOB, _args(year))


def _pull_year(con, get, year: int, clock, sleep, state) -> int:
    started = clock()
    try:
        text = _fetch(con, get, year, clock, sleep)
        received, holdout = rate_rows.csv_counts(text, year)
        rows = rate_rows.rows_from(text, year)
        count, deleted = _replace_year(con, year, rows)
    except Exception as error:
        finished = clock()
        note = str(error)
        _log(con, year, started, finished, 0, config.JOB_ERROR, note)
        progress.pulled(
            state, finished, started, _args(year), config.JOB_ERROR,
            [("rows", 0)], [("treasury_curve", 0)], [("treasury_curve", 0)], 0, note,
        )
        raise
    status = job_units.row_status(count)
    finished = clock()
    _log(con, year, started, finished, count, status, None)
    progress.pulled(
        state, finished, started, _args(year), status,
        [("rows", received)], [("treasury_curve", count)],
        [("treasury_curve", deleted)], holdout, None,
    )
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


def _replace_year(con, year: int, rows: list[tuple]) -> tuple[int, int]:
    """Upsert this year's dates, then drop dates the CSV no longer has."""
    db.upsert_keep(con, "treasury_curve", ("date", "bill_3m"), ("date",), rows)
    start = date(year, 1, 1)
    end = date(year, 12, 31)
    if not rows:
        deleted = int(
            con.execute(
                "SELECT COUNT(*) FROM treasury_curve WHERE date BETWEEN ? AND ?",
                [start, end],
            ).fetchone()[0]
        )
        con.execute(
            "DELETE FROM treasury_curve WHERE date BETWEEN ? AND ?",
            [start, end],
        )
        return 0, deleted
    dates = [row[0] for row in rows]
    marks = ", ".join(["?"] * len(dates))
    params = [start, end, *dates]
    deleted = int(
        con.execute(
            f"""
            SELECT COUNT(*) FROM treasury_curve
            WHERE date BETWEEN ? AND ? AND date NOT IN ({marks})
            """,
            params,
        ).fetchone()[0]
    )
    con.execute(
        f"""
        DELETE FROM treasury_curve
        WHERE date BETWEEN ? AND ? AND date NOT IN ({marks})
        """,
        params,
    )
    return len(rows), deleted


def _args(year: int) -> str:
    return f"year={year}"


def _log(con, year: int, started, finished, rows_written: int, status: str, note) -> None:
    job_units.log(con, JOB, _args(year), started, finished, rows_written, status, note)


def main() -> None:
    years = parse_args()
    con = db.connect("raw")
    try:
        run(con, requests.get, years)
    finally:
        con.close()


if __name__ == "__main__":
    main()
