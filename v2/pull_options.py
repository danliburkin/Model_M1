"""Pull Alpaca option contracts and daily bars.

One job_log row per underlying, expiry, start and end. A latest ok row
with bars skips only that same window. Empty and error units are requested
again. An old row without a window never matches.
Kept contracts are standard: the symbol shape, root, size 100 and a
strike on a $0.50 grid. Their bars are fetched in batches of 100.
The member symbol is the underlying. This job does not read ticker_alias.
"""

from __future__ import annotations

import argparse
import time
from datetime import date, datetime, timezone

import duckdb
import requests
from dotenv import load_dotenv

from v2 import config, db, job_units, keys, option_batch, option_expiry, progress, stock_plan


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
    clock=_utc_now,
    sleep=time.sleep,
) -> int:
    """Pull each missing (underlying, expiry, window). Returns bars written."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    option_expiry.check_window(start, end)
    _check_keys(key, secret)
    symbols = stock_plan.universe_symbols(con, start, end, tickers)
    dates = option_expiry.expiries(start, end)
    headers = _headers(key, secret)
    planned = [(symbol, expiry) for symbol in symbols for expiry in dates]
    pending = [
        (symbol, expiry)
        for symbol, expiry in planned
        if not _done(con, symbol, expiry, start, end)
    ]
    state = progress.begin(
        option_expiry.JOB, len(planned), len(planned) - len(pending), clock
    )
    total = 0
    failed = 0
    for symbol, expiry in pending:
        try:
            total += option_batch.pull_pair(
                con, get, headers, symbol, expiry, start, end, clock, sleep, state
            )
        except RuntimeError:
            failed += 1
    progress.end(state, clock)
    job_units.finish(failed, option_expiry.JOB)
    return total


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pull Alpaca option contracts and daily bars."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--tickers", help="Comma-separated symbols, for example AAPL,MSFT")
    group.add_argument(
        "--universe",
        choices=("s1",),
        help="Members on any session in the window, plus QQQ and SPY",
    )
    parser.add_argument("--start", default=config.OPTION_START.isoformat())
    parser.add_argument("--end", default=config.OPTION_END.isoformat())
    return parser


def _check_keys(key: str, secret: str) -> None:
    if not (key or "").strip() or not (secret or "").strip():
        raise RuntimeError("Alpaca key or secret is empty")


def _headers(key: str, secret: str) -> dict:
    return {
        config.ALPACA_KEY_HEADER: key,
        config.ALPACA_SECRET_HEADER: secret,
    }


def _done(con, underlying: str, expiry: date, start: date, end: date) -> bool:
    args = option_expiry.pair_args(underlying, expiry, start, end)
    return job_units.done(con, option_expiry.JOB, args)


def main() -> None:
    start, end, tickers = parse_args()
    load_dotenv(config.ROOT / ".env")
    con = db.connect("raw")
    try:
        run(
            con,
            requests.get,
            keys.read(config.ALPACA_KEY_ENV),
            keys.read(config.ALPACA_SECRET_ENV),
            start,
            end,
            tickers,
        )
    finally:
        con.close()


if __name__ == "__main__":
    main()
