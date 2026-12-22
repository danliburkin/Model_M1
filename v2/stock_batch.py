"""One Alpaca request batch: every page, then the bars and the job_log rows."""

from __future__ import annotations

from datetime import date

from v2 import config, db, http, job_units, progress, received, stock_plan, stock_rows


def pull_batch(con, get, headers: dict, batch: list[tuple], clock, sleep, state=None) -> int:
    """Fetch every page, replace those segments, and log each one."""
    started = clock()
    try:
        pages = _pages(con, get, headers, batch, clock, sleep)
        bars = stock_rows.rows_from(pages, batch)
        return _store(con, batch, pages, bars, started, clock, state)
    except Exception as error:
        finished = clock()
        _log_error(con, batch, started, finished, str(error))
        _print_errors(state, batch, started, finished, str(error))
        raise


def _pages(con, get, headers: dict, batch: list[tuple], clock, sleep) -> list:
    adjustment, start, end = _window(batch)
    symbols = stock_rows.query_symbols(batch)
    token = None
    seen = set()
    pages = []
    while True:
        params = _params(symbols, adjustment, start, end, token)
        pages.append(_get_page(con, get, headers, params, clock, sleep))
        token = stock_rows.next_token(pages[-1])
        if token is None:
            return pages
        if token in seen:
            raise RuntimeError("Alpaca repeated a page token")
        seen.add(token)


def _window(batch: list[tuple]) -> tuple:
    adjustment, start, end = batch[0][2], batch[0][3], batch[0][4]
    for item in batch[1:]:
        if item[2] != adjustment or item[3] != start or item[4] != end:
            raise RuntimeError("a stock batch mixes windows")
    return adjustment, start, end


def _params(symbols: list[str], adjustment: str, start: date, end: date, token):
    params = {
        "symbols": ",".join(symbols),
        "timeframe": config.STOCK_TIMEFRAME,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "limit": config.PAGE_LIMIT,
        "adjustment": adjustment,
        "feed": config.ALPACA_STOCK_FEED,
    }
    if token:
        params["page_token"] = token
    return params


def _get_page(con, get, headers: dict, params: dict, clock, sleep):
    return http.get_json(
        config.ALPACA_DATA + "/v2/stocks/bars",
        params,
        headers,
        config.ALPACA_SOURCE,
        config.ALPACA_PACE_S,
        con,
        get=get,
        sleep=sleep,
        clock=clock,
    )


def _store(con, batch: list[tuple], pages: list, bars: list[tuple], started, clock, state) -> int:
    total = 0
    for item in batch:
        count, deleted = _segment_counts(con, item, bars)
        status = job_units.row_status(count)
        finished = clock()
        _log(con, stock_plan.segment_args(item), started, finished, count, status, None)
        _print_unit(state, item, pages, started, finished, status, count, deleted, None)
        total += count
    return total


def replace_segment(con, item: tuple, bars: list[tuple]) -> int:
    """Upsert this segment's bars, then drop dates the response no longer has."""
    return _segment_counts(con, item, bars)[0]


def _segment_counts(con, item: tuple, bars: list[tuple]) -> tuple[int, int]:
    def write() -> tuple[int, int]:
        own = [row for row in bars if row[0] == item[0] and row[2] == item[2]]
        db.upsert_keep(
            con,
            "alpaca_stock_bar",
            (
                "ticker",
                "date",
                "adjustment",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "vwap",
                "trades",
            ),
            ("ticker", "date", "adjustment"),
            own,
        )
        deleted = _drop_missing_stock(con, item, own)
        return len(own), deleted

    return db.run_unit(con, write)


def _drop_missing_stock(con, item: tuple, own: list[tuple]) -> int:
    where = "ticker = ? AND adjustment = ? AND date BETWEEN ? AND ?"
    params = [item[0], item[2], item[3], item[4]]
    if own:
        marks = ", ".join(["?"] * len(own))
        where += f" AND date NOT IN ({marks})"
        params.extend(row[1] for row in own)
    deleted = int(
        con.execute(f"SELECT COUNT(*) FROM alpaca_stock_bar WHERE {where}", params).fetchone()[0]
    )
    con.execute(f"DELETE FROM alpaca_stock_bar WHERE {where}", params)
    return deleted


def _print_unit(state, item, pages, started, finished, status, written, deleted, note) -> None:
    if state is None:
        return
    got, holdout = received.stock_bars(pages, item[1])
    progress.pulled(
        state, finished, started, stock_plan.segment_args(item), status,
        [("bars", got)], [("alpaca_stock_bar", written)],
        [("alpaca_stock_bar", deleted)], holdout, note,
    )


def _print_errors(state, batch: list[tuple], started, finished, note: str) -> None:
    if state is None:
        return
    for item in batch:
        progress.pulled(
            state, finished, started, stock_plan.segment_args(item), config.JOB_ERROR,
            [("bars", 0)], [("alpaca_stock_bar", 0)], [("alpaca_stock_bar", 0)], 0, note,
        )


def _log_error(con, batch: list[tuple], started, finished, note: str) -> None:
    for item in batch:
        _log(con, stock_plan.segment_args(item), started, finished, 0, config.JOB_ERROR, note)


def _log(con, args: str, started, finished, rows_written: int, status: str, note) -> None:
    job_units.log(con, stock_plan.JOB, args, started, finished, rows_written, status, note)
