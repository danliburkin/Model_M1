"""Received counts are parsed rows, including holdout dates."""

import json
from pathlib import Path

from v2 import received

FIXTURES = Path(__file__).parent / "fixtures"


def _json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_stock_pages_count_every_bar_for_the_query() -> None:
    pages = [_json("alpaca_stock_page1.json"), _json("alpaca_stock_page2.json")]
    assert received.stock_bars(pages, "AAPL") == (4, 0)
    assert received.stock_bars(pages, "MSFT") == (0, 0)


def test_option_pages_count_contracts_and_bars() -> None:
    contracts = _json("alpaca_option_contracts.json")
    bars = _json("alpaca_option_bars.json")
    symbols = [
        "AAPL250417C00170000",
        "AAPL250417C00180000",
        "AAPL250417P00170000",
    ]
    assert received.option_contracts(contracts) == 8
    assert received.option_bars(bars, symbols) == (5, 0)


def test_option_bars_skip_a_symbol_outside_the_batch() -> None:
    bars = _json("alpaca_option_bars.json")
    bars[0]["bars"]["ZZZ250417C00170000"] = [{"o": 1}]
    kept = [
        "AAPL250417C00170000",
        "AAPL250417C00170500",
        "AAPL250417P00170000",
    ]
    assert received.option_bars(bars, kept) == (4, 0)


def test_tiingo_list_counts_the_holdout_row() -> None:
    assert received.tiingo_prices(_json("tiingo_daily.json")) == (4, 1)
