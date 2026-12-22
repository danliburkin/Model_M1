"""Count rows parsed from a provider response before filters."""

from __future__ import annotations

from v2 import config, stock_rows, tiingo_rows


def stock_bars(pages: list, query: str) -> tuple[int, int]:
    """(bars for this query symbol, bars dated after the last included day)."""
    symbol = query.strip().upper()
    received = 0
    holdout = 0
    for page in pages:
        series = stock_rows.bar_series(page).get(symbol, [])
        received += len(series)
        holdout += _holdout_bars(series)
    return received, holdout


def option_contracts(pages: list) -> int:
    """Contracts listed on these pages, before the standard-contract filter."""
    total = 0
    for page in pages:
        if not isinstance(page, dict):
            raise RuntimeError("option contracts response is not an object")
        rows = page.get("option_contracts")
        if rows is None:
            continue
        if not isinstance(rows, list):
            raise RuntimeError("option_contracts is not a list")
        total += len(rows)
    return total


def option_bars(pages: list, symbols: list[str]) -> tuple[int, int]:
    """(bars for these symbols, bars dated after the last included day).

    A symbol the bar request did not send is left out, as in option_rows.bar_rows.
    """
    allowed = {part.strip().upper() for part in symbols}
    received = 0
    holdout = 0
    for page in pages:
        for symbol, series in stock_rows.bar_series(page).items():
            if symbol not in allowed:
                continue
            received += len(series)
            holdout += _holdout_bars(series)
    return received, holdout


def tiingo_prices(body: object) -> tuple[int, int]:
    """(price rows, rows dated after the last included day)."""
    if not isinstance(body, list):
        raise RuntimeError("Tiingo prices are not a list")
    holdout = 0
    for bar in body:
        if not isinstance(bar, dict) or "date" not in bar:
            raise RuntimeError("Tiingo price has no date")
        day = tiingo_rows.session_date(str(bar["date"]))
        if day > config.LAST_INCLUDED_DATE:
            holdout += 1
    return len(body), holdout


def _holdout_bars(series: list) -> int:
    holdout = 0
    for bar in series:
        if not isinstance(bar, dict) or "t" not in bar:
            raise RuntimeError("Alpaca bar has no timestamp")
        day = stock_rows.ny_date(str(bar["t"]))
        if day > config.LAST_INCLUDED_DATE:
            holdout += 1
    return holdout
