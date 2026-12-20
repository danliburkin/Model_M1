"""Which stock symbols to ask for, and the job_log line that resumes each one."""

from __future__ import annotations

from datetime import date

import duckdb

from v2 import alias_rows, config

JOB = "pull_stocks"


def check_window(start: date, end: date) -> None:
    if start > end:
        raise RuntimeError("start is after end")
    if start >= config.HOLDOUT_START or end >= config.HOLDOUT_START:
        raise RuntimeError("the stock window includes the holdout")


def universe_symbols(
    con: duckdb.DuckDBPyConnection,
    start: date,
    end: date,
    tickers: list[str] | None,
) -> list[str]:
    """Explicit tickers, or members on any session in the window plus QQQ and SPY."""
    if tickers is not None:
        return _given(tickers)
    count = con.execute(
        "SELECT COUNT(*) FROM member_day WHERE date BETWEEN ? AND ?",
        [start, end],
    ).fetchone()[0]
    if count == 0:
        raise RuntimeError("no membership rows in the window; run members first")
    values = ", ".join(["(?)"] * len(config.REFERENCE_TICKERS))
    rows = con.execute(
        f"""
        SELECT DISTINCT ticker
        FROM member_day
        WHERE date BETWEEN ? AND ?
        UNION
        SELECT ticker FROM (VALUES {values}) AS ref(ticker)
        ORDER BY 1
        """,
        [start, end, *config.REFERENCE_TICKERS],
    ).fetchall()
    return [row[0] for row in rows]


def work_items(rows: list[tuple], symbols: list[str], start: date, end: date) -> list[tuple]:
    """One item per member, query segment and adjustment.

    An item is (member, query, adjustment, seg_start, seg_end).
    """
    items = []
    for symbol in symbols:
        parts = alias_rows.segments(rows, symbol, config.ALPACA_SOURCE, start, end)
        for query, seg_start, seg_end in parts:
            for adjustment in config.ADJUSTMENTS:
                items.append((symbol, query, adjustment, seg_start, seg_end))
    return items


def segment_args(item: tuple) -> str:
    """Identity of one finished segment. An ok row with bars is not pulled again."""
    member, query, adjustment, start, end = item
    return (
        f"ticker={member} query={query} adjustment={adjustment} "
        f"start={start.isoformat()} end={end.isoformat()}"
    )


def _given(tickers: list[str]) -> list[str]:
    symbols = sorted({part.strip().upper() for part in tickers if part and part.strip()})
    if not symbols:
        raise RuntimeError("no tickers were given")
    return symbols
