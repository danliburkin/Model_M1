"""Pull Tiingo daily prices into tiingo_daily.

One request covers 2011-01-01 through 2026-04-30. A tiingo alias
splits that window into one request per query symbol. Requests wait
TIINGO_PACE_S. A segment whose latest job_log row is ok with rows is
not requested again. Empty and error units are.
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import requests
from dotenv import load_dotenv

from v2 import alias_rows, config, db, job_units, keys, progress, tiingo_plan, tiingo_store


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_args(argv: list[str] | None = None) -> list[str] | None:
    """Tickers, or None when --universe s2 is set."""
    args = _parser().parse_args(argv)
    if args.tickers is None:
        return None
    symbols = [part.strip().upper() for part in args.tickers.split(",") if part.strip()]
    if not symbols:
        raise RuntimeError("no tickers were given")
    return symbols


def run(
    con: duckdb.DuckDBPyConnection,
    get,
    key: str,
    tickers: list[str] | None,
    alias_path: Path | None = None,
    clock=_utc_now,
    sleep=time.sleep,
) -> int:
    """Load aliases, pull missing segments, and return the number of rows written."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    _check_key(key)
    path = config.TICKER_ALIAS if alias_path is None else Path(alias_path)
    loaded = alias_rows.read_aliases(path)
    alias_rows.write_aliases(con, loaded)
    symbols = tiingo_plan.universe_symbols(con, tickers)
    planned = tiingo_plan.work_items(loaded, symbols)
    pending = _pending(con, planned)
    headers = _headers(key)
    state = progress.begin(tiingo_plan.JOB, len(planned), len(planned) - len(pending), clock)
    total = 0
    failed = 0
    missing = []
    for item in pending:
        try:
            total += tiingo_store.pull_one(con, get, headers, item, clock, sleep, state)
        except RuntimeError:
            failed += 1
        if _not_found(con, item):
            missing.append(item[0])
    for ticker in sorted(set(missing)):
        progress.say(ticker)
    progress.end(state, clock)
    job_units.finish(failed, tiingo_plan.JOB)
    return total


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pull Tiingo daily prices into tiingo_daily."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--tickers", help="Comma-separated symbols, for example AAPL,MSFT")
    group.add_argument(
        "--universe",
        choices=("s2",),
        help="Members on any session from 2012-01-03 through 2026-04-30, plus QQQ and SPY",
    )
    return parser


def _check_key(key: str) -> None:
    if not (key or "").strip():
        raise RuntimeError("Tiingo key is empty")


def _headers(key: str) -> dict:
    return {config.TIINGO_AUTH_HEADER: f"{config.TIINGO_TOKEN_SCHEME} {key}"}


def _pending(con, items: list[tuple]) -> list[tuple]:
    return [item for item in items if not _done(con, item)]


def _not_found(con, item: tuple) -> bool:
    row = con.execute(
        """
        SELECT status, note FROM job_log
        WHERE job = ? AND args = ?
        ORDER BY rowid DESC
        LIMIT 1
        """,
        [tiingo_plan.JOB, tiingo_plan.segment_args(item)],
    ).fetchone()
    return (
        row is not None
        and row[0] == config.JOB_EMPTY
        and row[1] == config.TIINGO_404_NOTE
    )


def _done(con, item: tuple) -> bool:
    return job_units.done(con, tiingo_plan.JOB, tiingo_plan.segment_args(item))


def main() -> None:
    tickers = parse_args()
    load_dotenv(config.ROOT / ".env")
    con = db.connect("raw")
    try:
        run(
            con,
            requests.get,
            keys.read(config.TIINGO_KEY_ENV),
            tickers,
            config.TICKER_ALIAS,
        )
    finally:
        con.close()


if __name__ == "__main__":
    main()
