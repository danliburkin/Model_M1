"""Pull Alpaca daily bars into alpaca_stock_bar.

Up to 100 symbols share a request. The next page sends page_token set to
the previous next_page_token. adjustment=raw and adjustment=all are
separate requests. The stored ticker is the member symbol; ticker_alias
source alpaca supplies the query symbol. A segment with an ok job_log
row that wrote at least one bar is not requested again.
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb
import requests
from dotenv import load_dotenv

from v2 import alias_rows, config, db, stock_batch, stock_plan, stock_rows


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_args(argv: list[str] | None = None) -> tuple[date, date, list[str] | None]:
    """(--start, --end, tickers). tickers is None when --universe s1 is set."""
    args = _parser().parse_args(argv)
    start = date.fromisoformat(args.start)
    end = date.fromisoformat(args.end)
    if args.tickers is None:
        return start, end, None
    symbols = [part.strip().upper() for part in args.tickers.split(",") if part.strip()]
    if not symbols:
        raise RuntimeError("no tickers were given")
    return start, end, symbols


def run(
    con: duckdb.DuckDBPyConnection,
    get,
    key: str,
    secret: str,
    start: date,
    end: date,
    tickers: list[str] | None,
    alias_path: Path | None = None,
    clock=_utc_now,
    sleep=time.sleep,
    batch_size: int | None = None,
) -> int:
    """Load aliases, pull missing segments, and return the number of bars written."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    stock_plan.check_window(start, end)
    _check_keys(key, secret)
    path = config.TICKER_ALIAS if alias_path is None else Path(alias_path)
    loaded = alias_rows.read_aliases(path)
    alias_rows.write_aliases(con, loaded)
    symbols = stock_plan.universe_symbols(con, start, end, tickers)
    pending = _pending(con, stock_plan.work_items(loaded, symbols, start, end))
    size = config.BAR_BATCH if batch_size is None else batch_size
    headers = _headers(key, secret)
    total = 0
    for batch in stock_rows.batches(pending, size):
        total += stock_batch.pull_batch(con, get, headers, batch, clock, sleep)
    return total


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pull Alpaca daily bars into alpaca_stock_bar."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--tickers", help="Comma-separated symbols, for example AAPL,MSFT")
    group.add_argument(
        "--universe",
        choices=("s1",),
        help="Members on any session in the window, plus QQQ and SPY",
    )
    parser.add_argument("--start", default=config.STOCK_PULL_START.isoformat())
    parser.add_argument("--end", default=config.LAST_INCLUDED_DATE.isoformat())
    return parser


def _check_keys(key: str, secret: str) -> None:
    if not (key or "").strip() or not (secret or "").strip():
        raise RuntimeError("Alpaca key or secret is empty")


def _headers(key: str, secret: str) -> dict:
    return {
        config.ALPACA_KEY_HEADER: key,
        config.ALPACA_SECRET_HEADER: secret,
    }


def _pending(con, items: list[tuple]) -> list[tuple]:
    return [item for item in items if not _done(con, item)]


def _done(con, item: tuple) -> bool:
    found = con.execute(
        """
        SELECT 1 FROM job_log
        WHERE job = ? AND status = 'ok' AND args = ? AND rows_written > 0
        LIMIT 1
        """,
        [stock_plan.JOB, stock_plan.segment_args(item)],
    ).fetchone()
    return found is not None


def main() -> None:
    start, end, tickers = parse_args()
    load_dotenv(config.ROOT / ".env")
    con = db.connect("raw")
    try:
        run(
            con,
            requests.get,
            os.environ.get(config.ALPACA_KEY_ENV, ""),
            os.environ.get(config.ALPACA_SECRET_ENV, ""),
            start,
            end,
            tickers,
            config.TICKER_ALIAS,
        )
    finally:
        con.close()


if __name__ == "__main__":
    main()
