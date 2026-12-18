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
        count = replace_pair(con, underlying, expiry, contracts, bars)
        _log(con, underlying, expiry, started, clock(), count, "ok", None)
        return count
    except Exception as error:
        _log(con, underlying, expiry, started, clock(), 0, "error", str(error))
        raise


def replace_pair(con, underlying: str, expiry: date, contracts: list, bars: list) -> int:
    """Delete this pair, then insert its contracts and bars."""
    _delete_pair(con, underlying, expiry, contracts)
    _insert_contracts(con, contracts)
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


def _delete_pair(con, underlying: str, expiry: date, contracts: list) -> None:
    # Separate statements. DuckDB 1.1.3 commits each one, so a deleted
    # primary key can be inserted again on the next line.
    con.execute(
        """
        DELETE FROM option_bar
        WHERE contract IN (
            SELECT contract FROM option_contract
            WHERE underlying = ? AND expiry = ?
        )
        """,
        [underlying, expiry],
    )
    symbols = [(row[0],) for row in contracts]
    if symbols:
        con.executemany("DELETE FROM option_bar WHERE contract = ?", symbols)
    con.execute(
        "DELETE FROM option_contract WHERE underlying = ? AND expiry = ?",
        [underlying, expiry],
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
        INSERT OR REPLACE INTO option_bar (
            contract, date, open, high, low, close, volume, vwap, trades
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        bars,
    )


def _log(con, underlying, expiry, started, finished, rows_written: int, status: str, note) -> None:
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            option_expiry.JOB,
            option_expiry.pair_args(underlying, expiry),
            started,
            finished,
            rows_written,
            status,
            note,
        ],
    )
