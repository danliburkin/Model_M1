"""Alpaca pages and a refused request. The logged URL has no key."""

from datetime import date, datetime

import pytest

from v2 import config, db, http, price_fetch

DAY = date(2026, 4, 30)
KEY = "ALPACAKEY123456"


class Response:
    def __init__(self, status_code: int, payload) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class FakeGet:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers})
        return self.handler(url, params or {})


def _bar(day: date) -> dict:
    return {
        "t": f"{day.isoformat()}T15:00:00Z",
        "o": 1.0,
        "h": 1.0,
        "l": 1.0,
        "c": 1.0,
        "v": 10.0,
        "n": 1,
        "vw": 1.0,
    }


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _clock():
    return datetime(2026, 4, 30, 12, 0, 0)


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def test_the_next_page_is_requested_and_its_bar_is_kept() -> None:
    def handler(url, params):
        if params.get("page_token") == "page-2":
            body = {"bars": {"AAPL": [_bar(DAY)]}, "next_page_token": None}
        else:
            body = {"bars": {"AAPL": []}, "next_page_token": "page-2"}
        return Response(200, body)

    fake = FakeGet(handler)
    con = _con()
    rows, error, logs = price_fetch.alpaca_bars(
        con, fake, {config.ALPACA_KEY_HEADER: KEY}, "AAPL", "raw", DAY, DAY, _clock, lambda seconds: None
    )
    con.close()
    assert error is None
    assert [row[1] for row in rows] == [DAY]
    assert fake.calls[1]["params"]["page_token"] == "page-2"
    assert [line.status for line in logs] == [200, 200]
    assert KEY not in logs[0].url
    assert "feed=sip" in logs[0].url


def test_a_repeated_page_token_is_an_error() -> None:
    fake = FakeGet(lambda url, params: Response(200, {"bars": {}, "next_page_token": "again"}))
    con = _con()
    rows, error, logs = price_fetch.alpaca_bars(
        con, fake, {}, "AAPL", "raw", DAY, DAY, _clock, lambda seconds: None
    )
    con.close()
    assert rows == []
    assert error == "Alpaca repeated a page token"
    assert len(logs) == 2


def test_a_refusal_keeps_the_status_and_drops_the_key() -> None:
    def handler(url, params):
        assert KEY not in url
        return Response(403, {"message": "forbidden"})

    fake = FakeGet(handler)
    con = _con()
    rows, error, logs = price_fetch.alpaca_bars(
        con,
        fake,
        {config.ALPACA_KEY_HEADER: KEY, config.ALPACA_SECRET_HEADER: "SECRETVALUE99"},
        "AAPL",
        "raw",
        DAY,
        DAY,
        _clock,
        lambda seconds: None,
    )
    con.close()
    assert rows == []
    assert "HTTP 403" in error
    assert logs[0].status == 403
    assert logs[0].rows is None
    assert KEY not in logs[0].url
    assert "SECRETVALUE99" not in logs[0].url
    assert len(fake.calls) == 1
