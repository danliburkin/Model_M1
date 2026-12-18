"""A repeated Alpaca page token stops the pair before anything is stored."""

from datetime import date, datetime, timedelta

import pytest

from v2 import config, db, http, option_batch

KEY = "alpaca-key-123456"
SECRET = "alpaca-secret-123456"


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


def test_a_repeated_page_token_is_not_followed() -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    clock = Clock()
    fake = FakeGet([
        {"option_contracts": [], "next_page_token": "again"},
        {"option_contracts": [], "next_page_token": "again"},
    ])
    with pytest.raises(RuntimeError, match="page token"):
        option_batch.pull_pair(
            con,
            fake,
            {config.ALPACA_KEY_HEADER: KEY, config.ALPACA_SECRET_HEADER: SECRET},
            "AAPL",
            date(2025, 4, 17),
            date(2025, 4, 1),
            date(2025, 4, 30),
            clock,
            clock.sleep,
        )
    assert len(fake.calls) == 2
    assert fake.calls[1]["page_token"] == "again"
    assert con.execute("SELECT COUNT(*) FROM option_contract").fetchone()[0] == 0
    status, note = con.execute("SELECT status, note FROM job_log").fetchone()
    assert status == "error"
    assert KEY not in note
