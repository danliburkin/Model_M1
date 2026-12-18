"""Which Tiingo symbols to ask for, and the job_log line that resumes each one."""

from __future__ import annotations

import duckdb

from v2 import alias_rows, config, stock_plan

JOB = "pull_tiingo"


def universe_symbols(
    con: duckdb.DuckDBPyConnection,
    tickers: list[str] | None,
) -> list[str]:
    """Explicit tickers, or S2 members on any session plus QQQ and SPY."""
    return stock_plan.universe_symbols(
        con,
        config.S2_MEMBER_START,
        config.MEMBER_END,
        tickers,
    )


def work_items(rows: list[tuple], symbols: list[str]) -> list[tuple]:
    """One item per member and query segment.

    An item is (member, query, seg_start, seg_end). With no tiingo alias
    the segment is the whole price history, 2011-01-01 through 2026-04-30.
    """
    start = config.PRICE_HISTORY_START
    end = config.LAST_INCLUDED_DATE
    items = []
    for symbol in symbols:
        parts = alias_rows.segments(rows, symbol, config.TIINGO_SOURCE, start, end)
        for query, seg_start, seg_end in parts:
            items.append((symbol, query, seg_start, seg_end))
    return items


def segment_args(item: tuple) -> str:
    """Identity of one finished request. A matching ok row is not pulled again."""
    member, query, start, end = item
    return (
        f"ticker={member} query={query} "
        f"start={start.isoformat()} end={end.isoformat()}"
    )
