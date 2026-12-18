"""Alpaca option JSON as option_contract and option_bar rows.

The first failed check (symbol, root, size, strike) is the drop_reason. The bar date is the New York date of t.
"""

from __future__ import annotations

import math
import re
from datetime import date

from v2 import config, stock_rows


def classify(underlying: str, expiry: date, contract: object) -> tuple:
    """Row: contract, underlying, expiry, type, strike, root, size, kept, drop_reason."""
    if not isinstance(contract, dict):
        raise RuntimeError("option contract is not an object")
    symbol = _symbol(contract)
    if _listed(contract) != expiry:
        raise RuntimeError("expiration_date is not the requested expiry")
    root = _root(contract)
    size = _whole(contract.get("size"))
    strike = _strike(contract)
    kind = _kind(contract)
    reason = _reason(underlying, symbol, root, size, strike)
    return (symbol, underlying, expiry, kind, strike, root, size, reason is None, reason)


def contract_rows(pages: list, underlying: str, expiry: date) -> list[tuple]:
    """Every contract on these pages. The last copy of a symbol wins."""
    found = {}
    for page in pages:
        for contract in _contracts(page):
            row = classify(underlying, expiry, contract)
            found[row[0]] = row
    return list(found.values())


def batches(symbols: list[str], size: int) -> list[list[str]]:
    """Sorted unique symbols, at most `size` per batch."""
    if size < 1:
        raise RuntimeError("batch size must be at least 1")
    ordered = sorted({part.strip().upper() for part in symbols if part and str(part).strip()})
    return [ordered[start:start + size] for start in range(0, len(ordered), size)]


def bar_rows(pages: list, symbols: list[str], start: date, end: date) -> list[tuple]:
    """Bars for these symbols whose New York date falls inside the window.

    The last copy of a (contract, date) wins. Any other symbol is left out.
    """
    allowed = {part.strip().upper() for part in symbols}
    found = {}
    for page in pages:
        for symbol, series in stock_rows.bar_series(page).items():
            if symbol not in allowed:
                continue
            for bar in series:
                row = _bar_row(symbol, bar, start, end)
                if row is not None:
                    found[(row[0], row[1])] = row
    return list(found.values())


def _reason(underlying: str, symbol: str, root: str, size: int | None, strike: float | None):
    if not _symbol_ok(underlying, symbol):
        return config.OPTION_DROP_SYMBOL
    if root != underlying:
        return config.OPTION_DROP_ROOT
    if size != config.CONTRACT_SIZE:
        return config.OPTION_DROP_SIZE
    if not _strike_ok(strike):
        return config.OPTION_DROP_STRIKE
    return None


def _symbol_ok(underlying: str, symbol: str) -> bool:
    # {6} is part of the pattern. format() would treat it as a field.
    ticker = re.escape(underlying)
    pattern = config.CONTRACT_SYMBOL.replace("{underlying}", ticker)
    return re.fullmatch(pattern, symbol) is not None


def _strike_ok(strike: float | None) -> bool:
    # Cents, so a value such as 170.5 still lands on the $0.50 grid.
    if strike is None or not math.isfinite(strike):
        return False
    cents = strike * 100
    nearest = round(cents)
    if abs(cents - nearest) > config.STRIKE_CENT_TOLERANCE:
        return False
    step = int(round(config.STRIKE_STEP * 100))
    return int(nearest) % step == 0


def _symbol(contract: dict) -> str:
    raw = contract.get("symbol")
    if not isinstance(raw, str) or not raw.strip():
        raise RuntimeError("option contract has no symbol")
    return raw.strip().upper()


def _root(contract: dict) -> str:
    raw = contract.get("root_symbol")
    if not isinstance(raw, str):
        return ""
    return raw.strip().upper()


def _strike(contract: dict) -> float | None:
    value = contract.get("strike_price")
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str) and value.strip():
        try:
            number = float(value)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number):
        return None
    return number


def _whole(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        number = value
    elif isinstance(value, str) and value.strip():
        try:
            number = float(value)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number) or number != int(number):
        return None
    return int(number)


def _kind(contract: dict) -> str:
    raw = contract.get("type")
    if not isinstance(raw, str):
        raise RuntimeError("option contract type is missing")
    text = raw.strip().upper()
    if text in ("CALL", "C"):
        return "C"
    if text in ("PUT", "P"):
        return "P"
    raise RuntimeError("option contract type is not call or put")


def _listed(contract: dict) -> date:
    raw = contract.get("expiration_date")
    if not isinstance(raw, str) or len(raw) < 10:
        raise RuntimeError("option contract has no expiration_date")
    if len(raw) > 10 and raw[10] not in "T ":
        raise RuntimeError("option contract expiration_date is not a date")
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        raise RuntimeError("option contract expiration_date is not a date") from None


def _contracts(page: object) -> list:
    if not isinstance(page, dict):
        raise RuntimeError("option contracts response is not an object")
    rows = page.get("option_contracts")
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise RuntimeError("option_contracts is not a list")
    return rows


def _bar_row(symbol: str, bar: object, start: date, end: date):
    if not isinstance(bar, dict) or "t" not in bar:
        raise RuntimeError("Alpaca bar has no timestamp")
    day = stock_rows.ny_date(str(bar["t"]))
    if day < start or day > end:
        return None
    return (
        symbol,
        day,
        stock_rows.bar_number(bar, "o"),
        stock_rows.bar_number(bar, "h"),
        stock_rows.bar_number(bar, "l"),
        stock_rows.bar_number(bar, "c"),
        stock_rows.bar_number(bar, "v"),
        stock_rows.bar_number(bar, "vw"),
        stock_rows.bar_trades(bar),
    )
