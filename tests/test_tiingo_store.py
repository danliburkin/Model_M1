"""One Tiingo segment: a bad body is not stored, and a refetch deletes the old dates."""

from datetime import date, datetime, timedelta

import pytest

from v2 import config, db, tiingo_store


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 12, 0, 0)

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


class Response:
    def __init__(self, payload, status_code: int = 200) -> None:
        self.status_code = status_code
        self.payload = payload

    def json(self):
        return self.payload


class FakeGet:
    def __init__(self, payloads: list) -> None:
        self.payloads = list(payloads)

    def __call__(self, url, params=None, headers=None, timeout=None):
        return Response(self.payloads.pop(0))


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _bar(day: str, close: float) -> dict:
    return {
        "date": f"{day}T00:00:00.000Z",
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": close,
        "adjOpen": close,
        "adjHigh": close,
        "adjLow": close,
        "adjClose": close,
        "adjVolume": close,
        "divCash": 0.0,
        "splitFactor": 1.0,
    }


def test_a_price_missing_a_field_is_not_stored() -> None:
    con = _con()
    item = ("NVDA", "NVDA", date(2011, 1, 1), date(2026, 4, 30))
    bar = _bar("2024-06-10", 1)
    del bar["close"]
    clock = Clock()
    with pytest.raises(RuntimeError, match="close"):
        tiingo_store.pull_one(
            con,
            FakeGet([[bar]]),
            {"Authorization": "Token tiingo-key-123456"},
            item,
            clock,
            clock.sleep,
        )
    assert con.execute("SELECT COUNT(*) FROM tiingo_daily").fetchone()[0] == 0
    status, note = con.execute("SELECT status, note FROM job_log").fetchone()
    assert status == "error"
    assert "tiingo-key-123456" not in note


def test_replace_drops_dates_the_new_rows_left_out_and_keeps_the_rest() -> None:
    con = _con()
    con.executemany(
        """
        INSERT INTO tiingo_daily (
            ticker, date, open, high, low, close, volume,
            adj_open, adj_high, adj_low, adj_close, adj_volume, div_cash, split_factor
        ) VALUES (?, ?, 1, 1, 1, ?, 1, 1, 1, 1, 1, 1, 0, 1)
        """,
        [
            ("NVDA", date(2024, 6, 7), 7),
            ("NVDA", date(2024, 6, 10), 10),
            ("NVDA", date(2024, 7, 1), 11),
        ],
    )
    item = ("NVDA", "NVDA", date(2024, 6, 1), date(2024, 6, 30))
    kept = (
        "NVDA",
        date(2024, 6, 11),
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        0.0,
        1.0,
    )
    assert tiingo_store.replace_segment(con, item, [kept]) == 1
    found = con.execute(
        "SELECT date, close FROM tiingo_daily ORDER BY date"
    ).fetchall()
    assert found == [(date(2024, 6, 11), 8.0), (date(2024, 7, 1), 11.0)]


def test_a_failed_segment_write_rolls_back(monkeypatch) -> None:
    con = _con()
    item = ("NVDA", "NVDA", date(2024, 6, 1), date(2024, 6, 30))
    kept = (
        "NVDA",
        date(2024, 6, 11),
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        8.0,
        0.0,
        1.0,
    )

    def boom(*_args, **_kwargs) -> None:
        raise RuntimeError("drop failed")

    monkeypatch.setattr(tiingo_store, "_drop_missing_tiingo", boom)
    with pytest.raises(RuntimeError, match="drop failed"):
        tiingo_store.replace_segment(con, item, [kept])
    count = con.execute("SELECT COUNT(*) FROM tiingo_daily").fetchone()[0]
    assert count == 0
