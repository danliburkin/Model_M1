"""Retry wait: exponential backoff, Retry-After seconds, and the wait budget."""

from __future__ import annotations

from v2 import config


def wait_s(attempt: int, response: object) -> float:
    """Seconds to wait after a failed try. attempt is 1 for the first try."""
    after = retry_after_s(response)
    if after is not None:
        return after
    return backoff_s(attempt)


def backoff_s(attempt: int) -> float:
    """min(cap, base * 2^(attempt-1))."""
    wait = config.HTTP_BACKOFF_BASE_S * (2 ** (attempt - 1))
    if wait > config.HTTP_BACKOFF_CAP_S:
        return float(config.HTTP_BACKOFF_CAP_S)
    return float(wait)


def retry_after_s(response: object) -> float | None:
    """Seconds in Retry-After, or None when the header is missing or not a number."""
    if response is None:
        return None
    headers = getattr(response, "headers", None)
    text = _header(headers, "Retry-After")
    if text is None:
        return None
    try:
        seconds = float(str(text).strip())
    except ValueError:
        return None
    if seconds < 0:
        return None
    return seconds


def fits_budget(waited: float, wait: float) -> bool:
    """True when this wait still fits in the total retry-wait budget."""
    return waited + wait <= config.HTTP_RETRY_WAIT_S


def _header(headers: object, name: str):
    if headers is None:
        return None
    target = name.lower()
    getter = getattr(headers, "get", None)
    if getter is not None:
        value = getter(name)
        if value is None:
            value = getter(target)
        if value is not None:
            return value
    items = getattr(headers, "items", None)
    if items is None:
        return None
    for key, value in items():
        if str(key).lower() == target:
            return value
    return None
