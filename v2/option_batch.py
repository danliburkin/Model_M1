"""One underlying and one expiry: contract pages, then bars in batches of 100."""

from __future__ import annotations

from datetime import date

from v2 import config, http, job_units, option_expiry, option_rows, option_store, progress, received, stock_rows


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
    state=None,
) -> int:
    """Store this pair and return how many bars were written."""
    started = clock()
    try:
        contracts, bars, got_contracts, got_bars, holdout = _fetch(
            con, get, headers, underlying, expiry, start, end, clock, sleep
        )
        wrote_c, wrote_b, del_c, del_b = option_store.pair_counts(
            con, underlying, expiry, start, end, contracts, bars
        )
        status = job_units.row_status(wrote_b)
        finished = clock()
        _log(con, underlying, expiry, start, end, started, finished, wrote_b, status, None)
        _print_unit(
            state, underlying, expiry, start, end, started, finished, status,
            got_contracts, got_bars, wrote_c, wrote_b, del_c, del_b, holdout, None,
        )
        return wrote_b
    except Exception as error:
        note = str(error)
        finished = clock()
        _log(con, underlying, expiry, start, end, started, finished, 0, config.JOB_ERROR, note)
        _print_unit(
            state, underlying, expiry, start, end, started, finished, config.JOB_ERROR,
            0, 0, 0, 0, 0, 0, 0, note,
        )
        raise


def replace_pair(con, underlying, expiry, start, end, contracts: list, bars: list) -> int:
    """Upsert contracts and bars, then drop window bars the response no longer has."""
    return option_store.replace_pair(con, underlying, expiry, start, end, contracts, bars)


def _fetch(con, get, headers, underlying, expiry, start, end, clock, sleep):
    pages = _pages(
        con, get, headers,
        _contract_params(underlying, expiry),
        config.ALPACA_TRADING + "/v2/options/contracts",
        clock, sleep,
    )
    contracts = option_rows.contract_rows(pages, underlying, expiry)
    got_contracts = received.option_contracts(pages)
    kept = [row[0] for row in contracts if row[7]]
    bar_start, bar_end = option_expiry.bar_window(expiry, start, end)
    if not kept or bar_start > bar_end:
        return contracts, [], got_contracts, 0, 0
    bars = []
    got_bars = 0
    holdout = 0
    url = config.ALPACA_DATA + "/v1beta1/options/bars"
    for batch in option_rows.batches(kept, config.BAR_BATCH):
        bar_pages = _pages(
            con, get, headers, _bar_params(batch, bar_start, bar_end), url, clock, sleep
        )
        bars.extend(option_rows.bar_rows(bar_pages, batch, bar_start, bar_end))
        page_bars, page_holdout = received.option_bars(bar_pages, batch)
        got_bars += page_bars
        holdout += page_holdout
    return contracts, bars, got_contracts, got_bars, holdout


def _print_unit(
    state, underlying, expiry, start, end, started, finished, status,
    got_c, got_b, wrote_c, wrote_b, del_c, del_b, holdout, note,
) -> None:
    if state is None:
        return
    args = option_expiry.pair_args(underlying, expiry, start, end)
    progress.pulled(
        state,
        finished,
        started,
        args,
        status,
        [("contracts", got_c), ("bars", got_b)],
        [("option_contract", wrote_c), ("option_bar", wrote_b)],
        [("option_contract", del_c), ("option_bar", del_b)],
        holdout,
        note,
    )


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


def _log(con, underlying, expiry, start, end, started, finished, rows_written, status, note) -> None:
    args = option_expiry.pair_args(underlying, expiry, start, end)
    job_units.log(con, option_expiry.JOB, args, started, finished, rows_written, status, note)
