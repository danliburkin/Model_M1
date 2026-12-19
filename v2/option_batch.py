"""One underlying and one expiry: contract pages, then bars in batches of 100."""

from __future__ import annotations

from datetime import date

from v2 import config, http, option_expiry, option_rows, stock_rows


def pull_pair(
    con,
    get,
    headers: dict,
    underlying: str,
    expiry: date,
    start: date,
    end: date,
    clock,
    sleep,
) -> int:
    """Store this pair and return how many bars were written."""
    started = clock()
    try:
        contracts, bars = _fetch(
            con, get, headers, underlying, expiry, start, end, clock, sleep
        )
        count = replace_pair(con, underlying, expiry, start, end, contracts, bars)
        _log(con, underlying, expiry, start, end, started, clock(), count, "ok", None)
        return count
    except Exception as error:
        _log(con, underlying, expiry, start, end, started, clock(), 0, "error", str(error))
        raise


def replace_pair(con, underlying, expiry, start, end, contracts: list, bars: list) -> int:
    """Delete this pair's bars in the window, then insert contracts and bars."""
    _delete_window(con, underlying, expiry, start, end, contracts)
    _insert_contracts(con, contracts)
    _drop_unused(con, underlying, expiry, contracts)
    _insert_bars(con, bars)
    return len(bars)


def _fetch(con, get, headers, underlying, expiry, start, end, clock, sleep):
    pages = _pages(
        con, get, headers,
        _contract_params(underlying, expiry),
        config.ALPACA_TRADING + "/v2/options/contracts",
        clock, sleep,
    )
    contracts = option_rows.contract_rows(pages, underlying, expiry)
    kept = [row[0] for row in contracts if row[7]]
    bar_start, bar_end = option_expiry.bar_window(expiry, start, end)
    if not kept or bar_start > bar_end:
        return contracts, []
    bars = []
    url = config.ALPACA_DATA + "/v1beta1/options/bars"
    for batch in option_rows.batches(kept, config.BAR_BATCH):
        pages = _pages(
            con, get, headers, _bar_params(batch, bar_start, bar_end), url, clock, sleep
        )
        bars.extend(option_rows.bar_rows(pages, batch, bar_start, bar_end))
    return contracts, bars


def _pages(con, get, headers, params: dict, url: str, clock, sleep) -> list:
    token = None
    seen = set()
    pages = []
    while True:
        query = dict(params)
        if token:
            query["page_token"] = token
        pages.append(_get(con, get, headers, url, query, clock, sleep))
        token = stock_rows.next_token(pages[-1])
        if token is None:
            return pages
        if token in seen:
            raise RuntimeError("Alpaca repeated a page token")
        seen.add(token)


def _contract_params(underlying: str, expiry: date) -> dict:
    return {
        "underlying_symbols": underlying,
        "status": config.OPTION_CONTRACT_STATUS,
        "expiration_date": expiry.isoformat(),
        "limit": config.PAGE_LIMIT,
    }


def _bar_params(symbols: list[str], start: date, end: date) -> dict:
    return {
        "symbols": ",".join(symbols),
        "timeframe": config.OPTION_TIMEFRAME,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "limit": config.PAGE_LIMIT,
    }


def _get(con, get, headers, url: str, params: dict, clock, sleep):
    return http.get_json(
        url,
        params,
        headers,
        config.ALPACA_SOURCE,
        config.ALPACA_PACE_S,
        con,
        get=get,
        sleep=sleep,
        clock=clock,
    )


def _delete_window(con, underlying, expiry, start, end, contracts: list) -> None:
    # DuckDB 1.1.3 commits each statement, so the next INSERT can reuse a key.
    con.execute(
        """
        DELETE FROM option_bar
        WHERE date BETWEEN ? AND ?
          AND contract IN (
            SELECT contract FROM option_contract
            WHERE underlying = ? AND expiry = ?
          )
        """,
        [start, end, underlying, expiry],
    )
    rows = [(row[0], start, end) for row in contracts]
    if rows:
        con.executemany(
            "DELETE FROM option_bar WHERE contract = ? AND date BETWEEN ? AND ?",
            rows,
        )


def _drop_unused(con, underlying: str, expiry: date, contracts: list) -> None:
    keep = [row[0] for row in contracts] or [""]
    marks = ", ".join(["?"] * len(keep))
    con.execute(
        f"""
        DELETE FROM option_contract
        WHERE underlying = ? AND expiry = ?
          AND contract NOT IN ({marks})
          AND contract NOT IN (SELECT DISTINCT contract FROM option_bar)
        """,
        [underlying, expiry, *keep],
    )


def _insert_contracts(con, contracts: list) -> None:
    if not contracts:
        return
    con.executemany(
        """
        INSERT OR REPLACE INTO option_contract (
            contract, underlying, expiry, type, strike, root_symbol,
            size, kept, drop_reason
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        contracts,
    )


def _insert_bars(con, bars: list) -> None:
    if not bars:
        return
    con.executemany(
        """
        INSERT OR REPLACE INTO option_bar
        (contract, date, open, high, low, close, volume, vwap, trades)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        bars,
    )


def _log(con, underlying, expiry, start, end, started, finished, rows_written, status, note) -> None:
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            option_expiry.JOB,
            option_expiry.pair_args(underlying, expiry, start, end),
            started,
            finished,
            rows_written,
            status,
            note,
        ],
    )
