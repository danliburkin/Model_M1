"""GET JSON and text, with pacing, retries, and a log row that has no key."""

from __future__ import annotations

import time
from datetime import datetime, timezone

import duckdb
import requests

from v2 import config, http_retry
from v2.http_body import item_count, read_body
from v2.http_url import url_without_key

# source -> start time of the previous request. The first call of a source does not wait.
_last_call = {}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_json(
    url: str,
    params: dict | None,
    headers: dict | None,
    source: str,
    pace_s: float,
    con: duckdb.DuckDBPyConnection,
    get=requests.get,
    sleep=time.sleep,
    clock=_utc_now,
):
    """GET a URL and return the parsed JSON body."""
    return _get(url, params, headers, source, pace_s, con, get, sleep, clock, True)


def get_text(
    url: str,
    params: dict | None,
    headers: dict | None,
    source: str,
    pace_s: float,
    con: duckdb.DuckDBPyConnection,
    get=requests.get,
    sleep=time.sleep,
    clock=_utc_now,
) -> str:
    """GET a URL and return the response text."""
    return _get(url, params, headers, source, pace_s, con, get, sleep, clock, False)


def _get(
    url: str,
    params: dict | None,
    headers: dict | None,
    source: str,
    pace_s: float,
    con: duckdb.DuckDBPyConnection,
    get,
    sleep,
    clock,
    as_json: bool,
):
    params = {} if params is None else params
    headers = {} if headers is None else headers
    safe_url = url_without_key(url, params, headers)
    waited = 0.0
    status = None
    network_failed = False
    for attempt in range(1, config.HTTP_MAX_TRIES + 1):
        called_at = _pace(source, pace_s, sleep, clock)
        body, status, response, network_failed, done = _one_try(
            url, params, headers, source, safe_url, con, get, called_at, as_json
        )
        if done:
            return body
        retry = network_failed or (status is not None and _will_retry(status))
        waited = _after_fail(
            attempt, waited, retry, network_failed, response, status, source, safe_url, sleep
        )
    _raise_final(network_failed, status, source, safe_url)


def is_not_found(error: Exception) -> bool:
    """True when http raised the RuntimeError for an HTTP 404."""
    return isinstance(error, RuntimeError) and " HTTP 404 " in str(error)


def _one_try(
    url: str,
    params: dict | None,
    headers: dict | None,
    source: str,
    safe_url: str,
    con: duckdb.DuckDBPyConnection,
    get,
    called_at: datetime,
    as_json: bool,
):
    """One GET. done is True when the body can be returned."""
    try:
        response = get(
            url,
            params=params,
            headers=headers,
            timeout=config.HTTP_TIMEOUT_S,
        )
    except requests.RequestException:
        _write_log(con, called_at, source, safe_url, None, None)
        return None, None, None, True, False
    status = response.status_code
    body, n_items, bad_json = read_body(response, as_json)
    _write_log(con, called_at, source, safe_url, status, n_items)
    if status < 400 and not bad_json:
        return body, status, response, False, True
    if status < 400 and bad_json:
        raise RuntimeError(f"{source} response is not JSON for {safe_url}")
    return None, status, response, False, False


def _after_fail(
    attempt: int,
    waited: float,
    retry: bool,
    network_failed: bool,
    response,
    status,
    source: str,
    safe_url: str,
    sleep,
) -> float:
    if not retry or attempt == config.HTTP_MAX_TRIES:
        _raise_final(network_failed, status, source, safe_url)
    wait = http_retry.wait_s(attempt, None if network_failed else response)
    if not http_retry.fits_budget(waited, wait):
        raise RuntimeError(f"{source} retry budget spent for {safe_url}")
    sleep(wait)
    return waited + wait


def _raise_final(network_failed: bool, status, source: str, safe_url: str) -> None:
    if network_failed:
        raise RuntimeError(f"{source} request failed for {safe_url}")
    raise RuntimeError(f"{source} HTTP {status} for {safe_url}")


def _pace(source: str, pace_s: float, sleep, clock) -> datetime:
    now = clock()
    previous = _last_call.get(source)
    if previous is not None and pace_s > 0:
        remaining = pace_s - (now - previous).total_seconds()
        if remaining > 0:
            sleep(remaining)
            now = clock()
    _last_call[source] = now
    return now


def _will_retry(status: int) -> bool:
    return status == 429 or 500 <= status <= 599


def _write_log(
    con: duckdb.DuckDBPyConnection,
    called_at: datetime,
    source: str,
    safe_url: str,
    status,
    n_items,
) -> None:
    # http_log has no primary key. Each try is a new row, so this is INSERT.
    con.execute(
        """
        INSERT INTO http_log (called_at, source, url_without_key, status, n_items)
        VALUES (?, ?, ?, ?, ?)
        """,
        [called_at, source, safe_url, status, n_items],
    )
