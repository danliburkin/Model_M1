"""Logged request address with keys and tokens removed."""

from __future__ import annotations

from urllib.parse import parse_qsl, quote, quote_plus, urlencode, urlsplit, urlunsplit

from v2 import config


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
