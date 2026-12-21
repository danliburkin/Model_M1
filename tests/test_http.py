"""Pacing, retries, and a log that stores no key or token."""

import inspect
from datetime import datetime, timedelta

import pytest
import requests

from v2 import config, db, http


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 15, 0, 0)
        self.slept = []

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now = self.now + timedelta(seconds=seconds)


class Response:
    def __init__(self, status: int, payload, headers=None) -> None:
        self.status_code = status
        self.payload = payload
        self.text = payload if isinstance(payload, str) else ""
        self.headers = {} if headers is None else headers

    def json(self):
        if not isinstance(self.payload, (dict, list)):
            raise ValueError("not json")
        return self.payload


class FakeGet:
    def __init__(self, clock: Clock, responses: list) -> None:
        self.clock = clock
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(
            {
                "url": url,
                "params": params,
                "headers": headers,
                "timeout": timeout,
                "at": self.clock(),
            }
        )
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def _schema():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _rows(con):
    return con.execute(
        """
        SELECT called_at, source, url_without_key, status, n_items
        FROM http_log
        ORDER BY rowid
        """
    ).fetchall()


def test_pacing_waits_on_the_fake_clock() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(clock, [Response(200, [{"a": 1}]), Response(200, [{"a": 2}])])
    first = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "tiingo",
        75,
        con,
        fake,
        clock.sleep,
        clock,
    )
    second = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "tiingo",
        75,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert first == [{"a": 1}]
    assert second == [{"a": 2}]
    assert clock.slept == [75]
    assert fake.calls[1]["at"] - fake.calls[0]["at"] == timedelta(seconds=75)
    assert fake.calls[0]["timeout"] == 60
    logged = _rows(con)
    assert logged[0][0] == datetime(2026, 4, 30, 15, 0, 0)
    assert logged[1][0] == datetime(2026, 4, 30, 15, 1, 15)
    assert [row[4] for row in logged] == [1, 1]


def test_pacing_is_per_source() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(clock, [Response(200, {}), Response(200, {}), Response(200, {})])
    http.get_json("https://api.example.com/a", None, None, "tiingo", 75, con, fake, clock.sleep, clock)
    http.get_json("https://api.example.com/b", None, None, "sec", 0.15, con, fake, clock.sleep, clock)
    http.get_json("https://api.example.com/b", None, None, "sec", 0.15, con, fake, clock.sleep, clock)
    assert clock.slept == [0.15]
    assert fake.calls[1]["at"] == fake.calls[0]["at"]
    assert fake.calls[2]["at"] - fake.calls[1]["at"] == timedelta(seconds=0.15)


def test_retry_on_429_waits_the_backoff_base() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(
        clock,
        [Response(429, {"message": "slow"}), Response(200, [{"date": "2024-06-10"}])],
    )
    body = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "tiingo",
        0,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert body == [{"date": "2024-06-10"}]
    assert len(fake.calls) == 2
    assert clock.slept == [config.HTTP_BACKOFF_BASE_S]
    assert fake.calls[1]["at"] - fake.calls[0]["at"] == timedelta(
        seconds=config.HTTP_BACKOFF_BASE_S
    )
    assert [row[3] for row in _rows(con)] == [429, 200]


def test_retry_on_429_still_respects_a_longer_pace() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(clock, [Response(429, {"message": "slow"}), Response(200, [])])
    http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "tiingo",
        75,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert clock.slept == [config.HTTP_BACKOFF_BASE_S, 75 - config.HTTP_BACKOFF_BASE_S]
    assert fake.calls[1]["at"] - fake.calls[0]["at"] == timedelta(seconds=75)


def test_retry_after_7_waits_7_seconds() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(
        clock,
        [
            Response(429, {"message": "slow"}, {"Retry-After": "7"}),
            Response(200, [{"date": "2024-06-10"}]),
        ],
    )
    body = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "tiingo",
        0,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert body == [{"date": "2024-06-10"}]
    assert len(fake.calls) == 2
    assert clock.slept == [7]
    assert fake.calls[1]["at"] - fake.calls[0]["at"] == timedelta(seconds=7)
    assert [row[3] for row in _rows(con)] == [429, 200]


def test_503_then_503_then_200_grows_the_wait() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(
        clock,
        [Response(503, "down"), Response(503, "down"), Response(200, {"ok": True})],
    )
    body = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "alpaca",
        0,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert body == {"ok": True}
    assert len(fake.calls) == 3
    assert clock.slept == [config.HTTP_BACKOFF_BASE_S, config.HTTP_BACKOFF_CAP_S]
    assert clock.slept[1] > clock.slept[0]
    assert [row[3] for row in _rows(con)] == [503, 503, 200]
    assert _rows(con)[0][4] is None


def test_retry_on_5xx_still_respects_pace() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(clock, [Response(503, "down"), Response(200, {"ok": True})])
    body = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "alpaca",
        75,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert body == {"ok": True}
    assert len(fake.calls) == 2
    assert clock.slept == [config.HTTP_BACKOFF_BASE_S, 75 - config.HTTP_BACKOFF_BASE_S]
    assert [row[3] for row in _rows(con)] == [503, 200]
    assert _rows(con)[0][4] is None


def test_stops_after_four_tries() -> None:
    for status in (429, 500, 599):
        http._last_call.clear()
        clock = Clock()
        con = _schema()
        url = "https://api.example.com/KEYVALUE9999/prices"
        headers = {"APCA-API-KEY-ID": "KEYVALUE9999"}
        fake = FakeGet(clock, [Response(status, {"message": "no"})] * 4)
        with pytest.raises(RuntimeError) as caught:
            http.get_json(url, None, headers, "alpaca", 0, con, fake, clock.sleep, clock)
        assert len(fake.calls) == 4
        assert "KEYVALUE9999" not in str(caught.value)
        assert [row[3] for row in _rows(con)] == [status, status, status, status]
        assert clock.slept == [
            config.HTTP_BACKOFF_BASE_S,
            config.HTTP_BACKOFF_CAP_S,
            config.HTTP_BACKOFF_CAP_S,
        ]


def test_spent_wait_budget_raises() -> None:
    clock = Clock()
    con = _schema()
    too_long = str(int(config.HTTP_RETRY_WAIT_S) + 1)
    fake = FakeGet(
        clock,
        [Response(503, "down", {"Retry-After": too_long}), Response(200, {"ok": True})],
    )
    with pytest.raises(RuntimeError, match="retry budget spent"):
        http.get_json(
            "https://api.example.com/prices",
            None,
            None,
            "alpaca",
            0,
            con,
            fake,
            clock.sleep,
            clock,
        )
    assert len(fake.calls) == 1
    assert clock.slept == []
    assert [row[3] for row in _rows(con)] == [503]


def test_client_error_is_not_retried() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(clock, [Response(404, {"message": "missing"})])
    with pytest.raises(RuntimeError, match="HTTP 404"):
        http.get_json(
            "https://api.example.com/missing",
            None,
            None,
            "sec",
            0,
            con,
            fake,
            clock.sleep,
            clock,
        )
    assert len(fake.calls) == 1
    assert clock.slept == []
    assert [row[3] for row in _rows(con)] == [404]


class FlakyGet:
    def __init__(self, clock: Clock, outcomes: list) -> None:
        self.clock = clock
        self.outcomes = list(outcomes)
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(url)
        item = self.outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_connection_error_is_retried_like_a_5xx() -> None:
    clock = Clock()
    con = _schema()
    fake = FlakyGet(
        clock,
        [requests.ConnectionError("down"), Response(200, [{"date": "2024-06-10"}])],
    )
    body = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "tiingo",
        0,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert body == [{"date": "2024-06-10"}]
    assert len(fake.calls) == 2
    assert clock.slept == [config.HTTP_BACKOFF_BASE_S]
    logged = _rows(con)
    assert [row[3] for row in logged] == [None, 200]
    assert logged[0][4] is None


def test_timeout_is_retried_and_still_respects_pace() -> None:
    clock = Clock()
    con = _schema()
    fake = FlakyGet(
        clock,
        [requests.Timeout("slow"), Response(200, {"ok": True})],
    )
    body = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "alpaca",
        75,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert body == {"ok": True}
    assert len(fake.calls) == 2
    assert clock.slept == [config.HTTP_BACKOFF_BASE_S, 75 - config.HTTP_BACKOFF_BASE_S]


def test_connection_error_stops_after_four_tries() -> None:
    clock = Clock()
    con = _schema()
    url = "https://api.example.com/KEYVALUE9999/prices"
    headers = {"APCA-API-KEY-ID": "KEYVALUE9999"}
    fake = FlakyGet(clock, [requests.ConnectionError("down")] * 4)
    with pytest.raises(RuntimeError, match="request failed") as caught:
        http.get_json(url, None, headers, "alpaca", 0, con, fake, clock.sleep, clock)
    assert len(fake.calls) == 4
    assert "KEYVALUE9999" not in str(caught.value)
    logged = _rows(con)
    assert len(logged) == 4
    assert [row[3] for row in logged] == [None, None, None, None]
    assert clock.slept == [
        config.HTTP_BACKOFF_BASE_S,
        config.HTTP_BACKOFF_CAP_S,
        config.HTTP_BACKOFF_CAP_S,
    ]


def test_network_error_then_200_waits_the_backoff_base() -> None:
    clock = Clock()
    con = _schema()
    fake = FlakyGet(
        clock,
        [requests.ConnectionError("down"), Response(200, [{"date": "2024-06-10"}])],
    )
    body = http.get_json(
        "https://api.example.com/prices",
        None,
        None,
        "tiingo",
        0,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert body == [{"date": "2024-06-10"}]
    assert len(fake.calls) == 2
    assert clock.slept == [config.HTTP_BACKOFF_BASE_S]
    assert [row[3] for row in _rows(con)] == [None, 200]


def test_http_log_never_stores_a_key_or_a_token() -> None:
    clock = Clock()
    con = _schema()
    secrets = (
        "TOKENVALUE99",
        "KEYVALUE9999",
        "ALPACAKEY9999",
        "ALPASECRET999",
        "PAGETOKEN999",
        "NEXTTKN99999",
        "FRAGMENT9999",
    )
    url = "https://api.example.com/ALPACAKEY9999/prices?token=TOKENVALUE99#access_token=FRAGMENT9999"
    params = {
        "api_key": "KEYVALUE9999",
        "startDate": "2011-01-01",
        "page_token": "PAGETOKEN999",
        "next_page_token": "NEXTTKN99999",
        "note": "dan@example.com",
    }
    headers = {
        "Authorization": "Token TOKENVALUE99",
        "APCA-API-KEY-ID": "ALPACAKEY9999",
        "APCA-API-SECRET-KEY": "ALPASECRET999",
        "User-Agent": "Dan Example dan@example.com",
    }
    fake = FakeGet(clock, [Response(200, [{"date": "2024-06-10"}])])
    body = http.get_json(url, params, headers, "tiingo", 0, con, fake, clock.sleep, clock)
    assert body == [{"date": "2024-06-10"}]
    assert fake.calls[0]["params"]["api_key"] == "KEYVALUE9999"
    assert fake.calls[0]["headers"]["Authorization"] == "Token TOKENVALUE99"
    logged = _rows(con)
    assert len(logged) == 1
    stored = logged[0][2]
    assert stored == (
        "https://api.example.com/REDACTED/prices"
        "?startDate=2011-01-01&note=dan%40example.com"
    )
    visible = " ".join(str(value) for value in logged[0])
    for secret in secrets:
        assert secret not in visible
    assert "token" not in stored.lower()
    assert "key" not in stored.lower()


def test_n_items_follows_the_response_shape() -> None:
    clock = Clock()
    con = _schema()
    payloads = [
        ([{"date": "2024-06-10"}, {"date": "2024-06-11"}], 2),
        ({"option_contracts": [{}], "next_page_token": None}, 1),
        ({"bars": {"AAPL": [{}, {}, {}], "MSFT": [{}]}, "next_page_token": None}, 4),
        ({"cik": "320193", "facts": {}}, 1),
    ]
    fake = FakeGet(clock, [Response(200, payload) for payload, _count in payloads])
    for payload, _count in payloads:
        http.get_json(
            "https://api.example.com/item",
            None,
            None,
            "alpaca",
            0,
            con,
            fake,
            clock.sleep,
            clock,
        )
    assert [row[4] for row in _rows(con)] == [count for _payload, count in payloads]


def test_get_text_returns_the_body_and_does_not_parse_json() -> None:
    clock = Clock()
    con = _schema()

    class TextResponse:
        status_code = 200
        text = "<ACCEPTANCE-DATETIME>20240201163055"

        def json(self):
            raise AssertionError("get_text must not parse JSON")

    fake = FakeGet(clock, [TextResponse(), Response(200, "")])
    text = http.get_text(
        "https://www.sec.gov/Archives/edgar/data/320193/file.txt",
        None,
        {"User-Agent": "Dan Example dan@example.com"},
        "sec",
        0,
        con,
        fake,
        clock.sleep,
        clock,
    )
    empty = http.get_text(
        "https://www.sec.gov/empty.txt",
        None,
        None,
        "sec",
        0,
        con,
        fake,
        clock.sleep,
        clock,
    )
    assert text == "<ACCEPTANCE-DATETIME>20240201163055"
    assert empty == ""
    assert [row[4] for row in _rows(con)] == [1, 0]


def test_bad_json_is_logged_and_raised() -> None:
    clock = Clock()
    con = _schema()
    fake = FakeGet(clock, [Response(200, "<html>nope</html>")])
    with pytest.raises(RuntimeError, match="not JSON"):
        http.get_json(
            "https://api.example.com/prices",
            None,
            None,
            "sec",
            0,
            con,
            fake,
            clock.sleep,
            clock,
        )
    logged = _rows(con)
    assert len(logged) == 1
    assert logged[0][3] == 200
    assert logged[0][4] is None


def test_get_defaults_to_requests_get() -> None:
    for function in (http.get_json, http.get_text):
        assert inspect.signature(function).parameters["get"].default is requests.get
