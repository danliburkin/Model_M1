"""Write cik_map and print member symbols that still have no CIK."""

from __future__ import annotations

import argparse
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import requests
from dotenv import load_dotenv

from v2 import cik_rows, config, db, http


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def tickers_url() -> str:
    return config.SEC_WWW + "/files/company_tickers.json"


def write_map(con: duckdb.DuckDBPyConnection, rows: list[tuple]) -> int:
    """Replace cik_map. A ticker that left the SEC file does not linger.

    DuckDB 1.1.3 still enforces a primary key deleted in the same
    transaction, so DELETE and INSERT each commit on their own.
    """
    con.execute("DELETE FROM cik_map")
    if rows:
        con.executemany(
            """
            INSERT OR REPLACE INTO cik_map (
                ticker, valid_from, valid_to, cik, company, origin
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
    return len(rows)


def unmapped_tickers(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Member symbols with at least one membership day outside every CIK row."""
    found = con.execute(
        """
        SELECT DISTINCT member_day.ticker
        FROM member_day
        WHERE NOT EXISTS (
            SELECT 1
            FROM cik_map
            WHERE cik_map.ticker = member_day.ticker
              AND cik_map.valid_from <= member_day.date
              AND (
                    cik_map.valid_to IS NULL
                    OR member_day.date <= cik_map.valid_to
                  )
        )
        ORDER BY member_day.ticker
        """
    ).fetchall()
    return [row[0] for row in found]


def run(
    con: duckdb.DuckDBPyConnection,
    get,
    user_agent: str,
    manual_path: Path | None = None,
    clock=_utc_now,
    sleep=time.sleep,
) -> list[str]:
    """Load the map, replace cik_map, and print tickers that still have a gap."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    started = clock()
    path = config.CIK_MANUAL if manual_path is None else Path(manual_path)
    args = f"manual={path.name}"
    try:
        missing, count = _load(con, get, user_agent, path, clock, sleep)
    except Exception as error:
        _log(con, args, started, clock(), 0, "error", str(error))
        raise
    _log(con, args, started, clock(), count, "ok", None)
    for ticker in missing:
        print(ticker)
    return missing


def _load(con, get, user_agent: str, path: Path, clock, sleep):
    agent = (user_agent or "").strip()
    if not agent:
        raise RuntimeError("SEC_USER_AGENT is empty")
    members = con.execute("SELECT COUNT(*) FROM member_day").fetchone()[0]
    if members == 0:
        raise RuntimeError("no membership rows; run members first")
    payload = http.get_json(
        tickers_url(),
        None,
        {"User-Agent": agent},
        "sec",
        config.SEC_PACE_S,
        con,
        get=get,
        sleep=sleep,
        clock=clock,
    )
    rows = cik_rows.resolve(cik_rows.parse_sec(payload), cik_rows.read_manual(path))
    written = write_map(con, rows)
    return unmapped_tickers(con), written


def _log(con, args, started, finished, rows_written, status, note) -> None:
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ["ciks", args, started, finished, rows_written, status, note],
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Write cik_map and print member tickers that have no CIK."
    )
    parser.parse_args()
    load_dotenv(config.ROOT / ".env")
    con = db.connect("raw")
    try:
        run(con, requests.get, os.environ.get(config.SEC_USER_AGENT_ENV, ""))
    finally:
        con.close()


if __name__ == "__main__":
    main()
