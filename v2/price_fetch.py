"""HTTP for the price checks. The same URLs as the stock and Tiingo pulls.

A key stays in the request header. The line kept for the check file has
the key removed. Pages are followed, as in the stock pull, so a bar that
arrives on the next page is not counted as missing.
"""

from __future__ import annotations

import requests

from v2 import config, http, stock_batch, stock_rows, tiingo_rows, tiingo_store
from v2.price_report import RequestLine


def alpaca_bars(con, get, headers: dict, ticker: str, adjustment: str, start, end, clock, sleep):
    """Bars for one symbol and adjustment. Returns (rows, error, request lines)."""
    pages, error, logs = _pages(con, get, headers, ticker, adjustment, start, end, clock, sleep)
    if error:
        return [], error, logs
    try:
        rows = stock_rows.rows_from(pages, [(ticker, ticker, adjustment, start, end)])
    except RuntimeError as parse_error:
        return [], str(parse_error), logs
    return rows, None, logs


def tiingo_prices(con, get, headers: dict, ticker: str, start, end, clock, sleep):
    """One Tiingo daily response. Returns (rows, error, request lines)."""
    body, error, logs = _fetch(
        con,
        get,
        tiingo_store._url(ticker),
        tiingo_store._params((ticker, ticker, start, end)),
        headers,
        config.TIINGO_SOURCE,
        config.TIINGO_PACE_S,
        clock,
        sleep,
    )
    if error or body is None:
        return [], error or "Tiingo returned no body", logs
    try:
        rows = tiingo_rows.rows_from(body, (ticker, ticker, start, end))
    except RuntimeError as parse_error:
        return [], str(parse_error), logs
    return rows, None, logs


def _pages(con, get, headers, ticker, adjustment, start, end, clock, sleep):
    token = None
    seen = set()
    pages = []
    logs = []
    while True:
        params = stock_batch._params([ticker], adjustment, start, end, token)
        body, error, sink = _fetch(
            con,
            get,
            config.ALPACA_DATA + "/v2/stocks/bars",
            params,
            headers,
            config.ALPACA_SOURCE,
            config.ALPACA_PACE_S,
            clock,
            sleep,
        )
        logs.extend(sink)
        if error or body is None:
            return pages, error or "Alpaca returned no body", logs
        pages.append(body)
        try:
            token = stock_rows.next_token(body)
        except RuntimeError as parse_error:
            return pages, str(parse_error), logs
        if token is None:
            return pages, None, logs
        if token in seen:
            return pages, "Alpaca repeated a page token", logs
        seen.add(token)


def _fetch(con, get, url, params, headers, source, pace_s, clock, sleep):
    sink = []
    wrapped = _capture(get, sink)
    try:
        body = http.get_json(
            url,
            params,
            headers,
            source,
            pace_s,
            con,
            get=wrapped,
            sleep=sleep,
            clock=clock,
        )
    except (RuntimeError, requests.RequestException) as error:
        return None, str(error), sink
    return body, None, sink


def _capture(get, sink: list):
    def inner(url, params=None, headers=None, timeout=None):
        safe = http.url_without_key(url, params, headers)
        try:
            response = get(url, params=params, headers=headers, timeout=timeout)
        except requests.RequestException:
            sink.append(RequestLine(safe, None, None))
            raise
        sink.append(RequestLine(safe, response.status_code, _count(response)))
        return response

    return inner


def _count(response):
    if response.status_code >= 400:
        return None
    try:
        body = response.json()
    except ValueError:
        return None
    return http.item_count(body)
