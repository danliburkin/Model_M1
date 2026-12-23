"""Move inputs. The score return is not computed here."""

from __future__ import annotations

from datetime import date


def load_splits(con) -> dict:
    found: dict[str, list] = {}
    for symbol, ex_date, to_factor, for_factor in con.execute(
        "SELECT act_symbol, ex_date, to_factor, for_factor FROM split"
    ).fetchall():
        found.setdefault(symbol, []).append((ex_date, to_factor, for_factor))
    return found


def load_dividends(con) -> dict:
    found: dict[str, list] = {}
    for symbol, ex_date, amount in con.execute(
        "SELECT act_symbol, ex_date, amount FROM dividend"
    ).fetchall():
        found.setdefault(symbol, []).append((ex_date, amount))
    return found


def move_ready(
    symbol: str,
    start: date,
    end: date,
    closes: dict,
    splits: list[tuple],
    dividends: list[tuple],
) -> bool:
    """True when both closes and every factor and amount in the move window exist."""
    if (symbol, start) not in closes or (symbol, end) not in closes:
        return False
    if ("SPY", start) not in closes or ("SPY", end) not in closes:
        return False
    for ex_date, to_factor, for_factor in splits:
        if start < ex_date <= end and (to_factor is None or for_factor is None or for_factor == 0):
            return False
    for ex_date, amount in dividends:
        if start < ex_date <= end and amount is None:
            return False
    return True
