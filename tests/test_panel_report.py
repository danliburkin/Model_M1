"""The leak test fails when strikes were chosen from later prices."""

import math
from datetime import date, timedelta

from panel.calendar import xnys_sessions
from panel.const import HOLDOUT_START
from panel.db import connect
from panel.report import leak_stats, leak_verdict
from panel.store import contracts, option_bars, sessions, stock_bars
from panel.views import apply_views


def test_leak_test_fails_when_strikes_use_later_prices(tmp_path):
    con = connect(tmp_path / "research.duckdb")
    start = date(2025, 1, 2)
    end = date(2025, 4, 30)
    days = xnys_sessions(start, end)
    assert end < HOLDOUT_START
    assert len(days) > 40
    prices = [100 * (1 + 0.04 * math.sin(index / 3)) for index in range(len(days))]
    stock_bars(
        con,
        [
            {
                "ticker": "NVDA",
                "date": day,
                "open": price,
                "high": price,
                "low": price,
                "close": price,
                "volume": 1,
                "vwap": price,
            }
            for day, price in zip(days, prices)
        ],
    )
    previous = None
    session_rows = []
    for day in days:
        session_rows.append((day, previous))
        previous = day
    sessions(con, session_rows)
    stored_contracts = []
    bars = []
    horizon = 20
    for index, day in enumerate(days):
        if index + horizon >= len(days):
            break
        future = prices[index + horizon]
        expiry = day + timedelta(days=5)
        contract = f"C{index}"
        stored_contracts.append(
            {
                "contract": contract,
                "underlying": "NVDA",
                "expiry": expiry,
                "contract_type": "call",
                "strike": future,
            }
        )
        bars.append(
            {
                "contract": contract,
                "date": day,
                "open": 1,
                "high": 1,
                "low": 1,
                "close": 1,
                "volume": 1,
                "vwap": 1,
                "trades": 1,
                "source": "massive",
            }
        )
    contracts(con, stored_contracts)
    option_bars(con, bars)
    apply_views(con)
    stats = leak_stats(con)
    verdict = leak_verdict(stats)
    assert verdict == "FAIL"
    failed = [
        item
        for item in stats
        if item["corr"] is not None
        and abs(item["corr"]) >= 0.05
        and item["lo"] is not None
        and (item["lo"] > 0 or item["hi"] < 0)
    ]
    assert failed
