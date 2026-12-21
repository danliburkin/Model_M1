"""Read a response body and count its rows."""

from __future__ import annotations


def item_count(body: object) -> int:
    """Row count: a list's length, Alpaca's row arrays, or 1 for one document."""
    if isinstance(body, list):
        return len(body)
    if isinstance(body, dict):
        return _dict_count(body)
    if isinstance(body, str):
        return 1 if body else 0
    return 0


def read_body(response, as_json: bool) -> tuple:
    if not as_json:
        text = response.text
        return text, item_count(text), False
    try:
        body = response.json()
    except ValueError:
        return None, None, True
    return body, item_count(body), False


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
