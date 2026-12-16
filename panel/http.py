"""Paced HTTP. Keys stay in headers. 429 waits; other errors are returned."""

from __future__ import annotations

import time
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests

from panel.const import MAX_TRIES, RETRY_429_SLEEP


@dataclass
class CallResult:
    ok: bool
    status_code: int | None
    payload: dict | None
    error: str | None
    headers: dict
    elapsed_ms: float
    url: str


def url_without_key(url: str, api_key: str = "") -> str:
    parsed = urlparse(url)
    kept = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() != "apikey"
    ]
    clean = urlunparse(parsed._replace(query=urlencode(kept)))
    if api_key:
        clean = clean.replace(api_key, "")
    return clean


def redact(text: str, api_key: str) -> str:
    if not text or not api_key:
        return text
    return text.replace(api_key, "")


def default_send(url: str, params: dict | None, headers: dict):
    return requests.get(url, params=params, headers=headers, timeout=60)


class PacedGet:
    def __init__(self, *, min_interval: float, api_key: str, send=None, sleep=None, now=None):
        self.min_interval = min_interval
        self.api_key = api_key
        self.send = send or default_send
        self.sleep = sleep or time.sleep
        self.now = now or time.monotonic
        self.last: float | None = None

    def _wait(self) -> None:
        if self.last is None:
            return
        remaining = self.min_interval - (self.now() - self.last)
        if remaining > 0:
            self.sleep(remaining)

    def get(self, url: str, params: dict | None, headers: dict) -> CallResult:
        logged = url_without_key(url, self.api_key)
        if params:
            logged = url_without_key(f"{url}?{urlencode(params)}", self.api_key)
        for attempt in range(MAX_TRIES):
            self._wait()
            self.last = self.now()
            started = self.now()
            try:
                response = self.send(url, params, headers)
            except requests.RequestException as exc:
                return CallResult(
                    False, None, None, redact(str(exc), self.api_key)[:300], {}, 0.0, logged
                )
            elapsed = (self.now() - started) * 1000
            status = response.status_code
            if status == 429 and attempt < MAX_TRIES - 1:
                self.sleep(RETRY_429_SLEEP)
                continue
            header_map = {str(key): str(value) for key, value in dict(response.headers).items()}
            if not response.ok:
                body = redact(getattr(response, "text", "") or "", self.api_key)[:300]
                return CallResult(False, status, None, body, header_map, elapsed, logged)
            try:
                payload = response.json()
            except ValueError as exc:
                return CallResult(
                    False, status, None, redact(str(exc), self.api_key), header_map, elapsed, logged
                )
            return CallResult(True, status, payload, None, header_map, elapsed, logged)
        return CallResult(False, 429, None, "429", {}, 0.0, logged)
