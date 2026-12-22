"""One batch follows page tokens, then replaces that segment's bars."""

from datetime import date, datetime, timedelta

import pytest

from v2 import config, db, http, stock_batch


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 12, 0, 0)

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


class Response:
    def __init__(self, payload) -> None:
        self.status_code = 200
        self.payload = payload

    def json(self):
        return self.payload


class FakeGet:
    def __init__(self, payloads: list) -> None:
        self.payloads = list(payloads)
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(params)
        return Response(self.payloads.pop(0))


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _bar(stamp: str, close: float) -> dict:
    return {"t": stamp, "o": close, "h": close, "l": close, "c": close, "v": 1, "n": 1, "vw": close}


def test_a_repeated_page_token_stops_and_writes_nothing() -> None:
    page = {"bars": {"AAPL": [_bar("2024-06-03T04:00:00Z", 1)]}, "next_page_token": "again"}
    fake = FakeGet([page, page])
    item = ("AAPL", "AAPL", "raw", date(2024, 6, 3), date(2024, 6, 4))
    clock = Clock()
    con = _con()
    with pytest.raises(RuntimeError, match="repeated"):
        stock_batch.pull_batch(con, fake, {}, [item], clock, clock.sleep)
    assert fake.calls[0].get("page_token") is None
    assert fake.calls[1]["page_token"] == "again"
    assert con.execute("SELECT COUNT(*) FROM alpaca_stock_bar").fetchone()[0] == 0
    status = con.execute("SELECT status FROM job_log").fetchone()[0]
    assert status == "error"


def test_replace_segment_can_update_a_key_it_just_deleted() -> None:
    con = _con()
    item = ("AAPL", "AAPL", "raw", date(2024, 6, 3), date(2024, 6, 4))
    first = ("AAPL", date(2024, 6, 3), "raw", 1, 1, 1, 1, 1, 1, 1)
    second = ("AAPL", date(2024, 6, 3), "raw", 7, 7, 7, 7, 7, 7, 7)
    extra = ("AAPL", date(2024, 6, 4), "raw", 2, 2, 2, 2, 2, 2, 2)
    stock_batch.replace_segment(con, item, [first, extra])
    stock_batch.replace_segment(con, item, [second])
    found = con.execute(
        "SELECT date, close FROM alpaca_stock_bar ORDER BY date"
    ).fetchall()
    assert found == [(date(2024, 6, 3), 7)]


def test_a_refetch_with_a_null_field_keeps_the_stored_value() -> None:
    con = _con()
    item = ("AAPL", "AAPL", "raw", date(2024, 6, 3), date(2024, 6, 4))
    first = ("AAPL", date(2024, 6, 3), "raw", 1, 1, 1, 10, 1, 1, 1)
    stock_batch.replace_segment(con, item, [first])
    blank = ("AAPL", date(2024, 6, 3), "raw", None, None, None, None, None, None, None)
    stock_batch.replace_segment(con, item, [blank])
    close = con.execute("SELECT close FROM alpaca_stock_bar").fetchone()[0]
    assert close == 10


def test_a_failed_segment_write_rolls_back(monkeypatch) -> None:
    con = _con()
    item = ("AAPL", "AAPL", "raw", date(2024, 6, 3), date(2024, 6, 4))
    first = ("AAPL", date(2024, 6, 3), "raw", 1, 1, 1, 10, 1, 1, 1)

    def boom(*_args, **_kwargs) -> None:
        raise RuntimeError("drop failed")

    monkeypatch.setattr(stock_batch, "_drop_missing_stock", boom)
    with pytest.raises(RuntimeError, match="drop failed"):
        stock_batch.replace_segment(con, item, [first])
    count = con.execute("SELECT COUNT(*) FROM alpaca_stock_bar").fetchone()[0]
    assert count == 0
