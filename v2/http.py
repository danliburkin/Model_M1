"""GET JSON and text, with pacing, retries, and a log row that has no key."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from urllib.parse import parse_qsl, quote, quote_plus, urlencode, urlsplit, urlunsplit

import duckdb
import requests

from v2 import config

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


def url_without_key(url: str, params: dict | None, headers: dict | None) -> str:
    """Address of the request with keys and tokens removed."""
    parts = urlsplit(url)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    pairs.extend(_param_pairs(params))
    kept = [(name, value) for name, value in pairs if not _secret_name(name)]
    safe = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), ""))
    for secret in _header_secrets(headers):
        # The key may also appear percent-encoded (%20 or +).
        safe = safe.replace(secret, config.HTTP_REDACTED)
        safe = safe.replace(quote(secret, safe=""), config.HTTP_REDACTED)
        safe = safe.replace(quote_plus(secret), config.HTTP_REDACTED)
    return safe


def item_count(body: object) -> int:
    """Row count: a list's length, Alpaca's row arrays, or 1 for one document."""
    if isinstance(body, list):
        return len(body)
    if isinstance(body, dict):
        return _dict_count(body)
    if isinstance(body, str):
        return 1 if body else 0
    return 0


def _get(url, params, headers, source, pace_s, con, get, sleep, clock, as_json: bool):
    params = {} if params is None else params
    headers = {} if headers is None else headers
    safe_url = url_without_key(url, params, headers)
    status = None
    for attempt in range(1, config.HTTP_MAX_TRIES + 1):
        called_at = _pace(source, pace_s, sleep, clock)
        try:
            response = get(
                url,
                params=params,
                headers=headers,
                timeout=config.HTTP_TIMEOUT_S,
            )
        except requests.RequestException:
            _write_log(con, called_at, source, safe_url, None, None)
            # Timeout or dropped connection: wait, then retry. The next try still obeys pace_s.
            if attempt < config.HTTP_MAX_TRIES:
                sleep(config.HTTP_WAIT_NETWORK_S)
                continue
            raise RuntimeError(f"{source} request failed for {safe_url}")
        status = response.status_code
        body, n_items, bad_json = _read(response, as_json)
        _write_log(con, called_at, source, safe_url, status, n_items)
        if status < 400 and not bad_json:
            return body
        if status < 400 and bad_json:
            raise RuntimeError(f"{source} response is not JSON for {safe_url}")
        if attempt < config.HTTP_MAX_TRIES and _will_retry(status):
            # 60s on 429 only. The next try still obeys pace_s. A 5xx does not sleep here.
            if status == 429:
                sleep(config.HTTP_WAIT_429_S)
            continue
        break
    raise RuntimeError(f"{source} HTTP {status} for {safe_url}")


def is_not_found(error: Exception) -> bool:
    """True when http raised the RuntimeError for an HTTP 404."""
    return isinstance(error, RuntimeError) and " HTTP 404 " in str(error)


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


def _read(response, as_json: bool):
    if not as_json:
        text = response.text
        return text, item_count(text), False
    try:
        body = response.json()
    except ValueError:
        return None, None, True
    return body, item_count(body), False


def _write_log(con, called_at, source: str, safe_url: str, status, n_items) -> None:
    # http_log has no primary key. Each try is a new row, so this is INSERT.
    con.execute(
        """
        INSERT INTO http_log (called_at, source, url_without_key, status, n_items)
        VALUES (?, ?, ?, ?, ?)
        """,
        [called_at, source, safe_url, status, n_items],
    )


def _param_pairs(params: dict | None) -> list[tuple[str, str]]:
    pairs = []
    for name, value in (params or {}).items():
        if isinstance(value, (list, tuple)):
            for item in value:
                pairs.append((str(name), str(item)))
        elif value is not None:
            pairs.append((str(name), str(value)))
    return pairs


def _secret_name(name: str) -> bool:
    words = name.lower().replace("-", "_")
    return any(word in words for word in config.HTTP_SECRET_WORDS)


def _header_secrets(headers: dict | None) -> list[str]:
    found = []
    for name, value in (headers or {}).items():
        if not _secret_name(name):
            continue
        text = str(value).strip()
        if len(text) >= config.HTTP_SECRET_MIN_LENGTH:
            found.append(text)
        for piece in text.split():
            if len(piece) >= config.HTTP_SECRET_MIN_LENGTH:
                found.append(piece)
    found.sort(key=len, reverse=True)
    return found


def _dict_count(body: dict) -> int:
    contracts = body.get("option_contracts")
    if isinstance(contracts, list):
        return len(contracts)
    bars = body.get("bars")
    if isinstance(bars, dict):
        total = 0
        for rows in bars.values():
            if isinstance(rows, list):
                total += len(rows)
        return total
    return 1
