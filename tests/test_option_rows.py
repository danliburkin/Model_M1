"""Standard-contract filter, batches of 100, and New York bar dates."""

import json
from datetime import date
from pathlib import Path

import pytest

from v2 import config, option_rows

EXPIRY = date(2025, 4, 17)


def _pages():
    path = Path(__file__).parent / "fixtures" / "alpaca_option_contracts.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _bar(stamp: str, close: float) -> dict:
    return {"t": stamp, "o": close, "h": close, "l": close, "c": close, "v": 1, "n": 1, "vw": close}


def test_each_drop_reason_and_the_first_failure_wins() -> None:
    reasons = {}
    kinds = {}
    kept = {}
    for page in _pages():
        for contract in page["option_contracts"]:
            row = option_rows.classify("AAPL", EXPIRY, contract)
            reasons[row[0]] = row[8]
            kinds[row[0]] = row[3]
            kept[row[0]] = row[7]
    assert reasons == {
        "AAPL1250417C00170000": "symbol",
        "AAPL250417C00175000": "root_symbol",
        "AAPL250417C00180000": "size",
        "AAPL250417C00182250": "strike",
        # Symbol, root, size and strike all fail. The symbol check is first.
        "NOT_A_CONTRACT": "symbol",
        "AAPL250417C00170000": None,
        "AAPL250417P00170000": None,
        "AAPL250417C00170500": None,
    }
    assert kept["AAPL250417C00170500"] is True
    assert kinds["AAPL250417C00170000"] == "C"
    assert kinds["AAPL250417P00170000"] == "P"
    assert reasons["AAPL250417C00180000"] == config.OPTION_DROP_SIZE


def test_a_lower_case_root_matches_and_a_bad_payload_raises() -> None:
    kept = {
        "symbol": " aapl250417c00170000 ",
        "expiration_date": "2025-04-17",
        "root_symbol": "aapl",
        "type": "Call",
        "strike_price": "170",
        "size": "100",
    }
    row = option_rows.classify("AAPL", EXPIRY, kept)
    assert row[0] == "AAPL250417C00170000"
    assert row[7] is True
    broken = dict(kept)
    broken["expiration_date"] = "2025-05-16"
    with pytest.raises(RuntimeError, match="requested expiry"):
        option_rows.classify("AAPL", EXPIRY, broken)
    broken["expiration_date"] = "2025-04-17"
    broken["type"] = "warrant"
    with pytest.raises(RuntimeError, match="call or put"):
        option_rows.classify("AAPL", EXPIRY, broken)
    with pytest.raises(RuntimeError, match="no symbol"):
        option_rows.classify("AAPL", EXPIRY, {"type": "call"})


def test_batches_of_100_and_a_bar_date_is_the_new_york_date() -> None:
    symbols = [f"AAPL250417C{i:08d}" for i in range(101)]
    groups = option_rows.batches(symbols, config.BAR_BATCH)
    assert config.BAR_BATCH == 100
    assert [len(group) for group in groups] == [100, 1]
    assert groups[0][0] == symbols[0]
    assert groups[1] == [symbols[100]]
    with pytest.raises(RuntimeError, match="batch size"):
        option_rows.batches(symbols, 0)
    page = {
        "bars": {
            "AAPL240119C00100000": [
                _bar("2024-01-02T05:00:00Z", 1),
                _bar("2024-01-02T04:59:00Z", 2),
                _bar("2024-07-01T04:00:00Z", 3),
                _bar("2024-07-01T03:59:00Z", 4),
            ],
            "OTHER": [_bar("2024-01-02T05:00:00Z", 9)],
        }
    }
    rows = option_rows.bar_rows(
        [page],
        ["AAPL240119C00100000"],
        date(2024, 1, 2),
        date(2024, 7, 1),
    )
    assert sorted((row[0], row[1], row[5]) for row in rows) == [
        ("AAPL240119C00100000", date(2024, 1, 2), 1),
        ("AAPL240119C00100000", date(2024, 6, 30), 4),
        ("AAPL240119C00100000", date(2024, 7, 1), 3),
    ]
