"""Price checks over fake HTTP: PASS and FAIL for feed, volume, split and CELG."""

import sys
from datetime import date, datetime, timedelta

import pytest
import requests

from v2 import calendar_job, checks, config, db, http, price_checks

ALPACA_KEY = "ALPACAKEY123456"
ALPACA_SECRET = "ALPACASECRET123"
TIINGO_KEY = "TIINGOKEY123456"
SESSIONS = price_checks.sessions_ending(config.VOLUME_CHECK_END, config.VOLUME_CHECK_SESSIONS)
BEFORE = price_checks.previous_session(config.SPLIT_CHECK_DATE)
CELG_LAST = date(2019, 11, 20)
CELG_DAYS = calendar_job.session_dates(config.DELISTED_REQUEST_START, CELG_LAST)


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
        self.calls.append(
            {"url": url, "params": params, "headers": headers, "timeout": timeout}
        )
        return self.handler(url, params or {})


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 12, 0, 0)
        self.slept = []

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now = self.now + timedelta(seconds=seconds)


def _alpaca_bar(day: date, close: float, volume: float) -> dict:
    return {
        "t": f"{day.isoformat()}T15:00:00Z",
        "o": close,
        "h": close,
        "l": close,
        "c": close,
        "v": volume,
        "n": 1,
        "vw": close,
    }


def _tiingo_bar(day: date, close: float, volume: float, adjusted: float, split: float) -> dict:
    return {
        "date": f"{day.isoformat()}T00:00:00.000Z",
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": volume,
        "adjOpen": adjusted,
        "adjHigh": adjusted,
        "adjLow": adjusted,
        "adjClose": adjusted,
        "adjVolume": volume,
        "divCash": 0.0,
        "splitFactor": split,
    }


def _alpaca_body(symbol: str, bars: list) -> dict:
    return {"bars": {symbol: bars}, "next_page_token": None}


def _con():
    connection = db.connect(":memory:")
    db.run_sql_file(connection, config.RAW_SCHEMA)
    return connection


def _headers() -> dict:
    return {
        config.ALPACA_KEY_HEADER: ALPACA_KEY,
        config.ALPACA_SECRET_HEADER: ALPACA_SECRET,
    }


def _tiingo_headers() -> dict:
    return {config.TIINGO_AUTH_HEADER: f"{config.TIINGO_TOKEN_SCHEME} {TIINGO_KEY}"}


def _still(seconds: float) -> None:
    return None


def _now() -> datetime:
    return datetime(2026, 4, 30, 12, 0, 0)


def _pass_alpaca(params: dict):
    symbol = params["symbols"]
    if symbol == "AAPL" and params["start"] == params["end"]:
        bars = [_alpaca_bar(config.VOLUME_CHECK_END, 190.0, 1000.0)]
    elif symbol == "AAPL":
        bars = [_alpaca_bar(day, 190.0, 1000.0) for day in SESSIONS]
    elif params["adjustment"] == "raw":
        bars = [
            _alpaca_bar(BEFORE, 1000.0, 10.0),
            _alpaca_bar(config.SPLIT_CHECK_DATE, 100.0, 10.0),
        ]
    else:
        bars = [
            _alpaca_bar(BEFORE, 100.0, 10.0),
            _alpaca_bar(config.SPLIT_CHECK_DATE, 100.0, 10.0),
        ]
    return Response(200, _alpaca_body(symbol, bars))


def _pass_tiingo(url: str):
    if "/AAPL/" in url:
        bars = [_tiingo_bar(day, 190.0, 1000.0, 190.0, 1.0) for day in SESSIONS]
    elif "/NVDA/" in url:
        bars = [
            _tiingo_bar(BEFORE, 1000.0, 10.0, 100.0, 1.0),
            _tiingo_bar(config.SPLIT_CHECK_DATE, 100.0, 10.0, 100.0, 10.0),
        ]
    else:
        bars = [_tiingo_bar(day, 50.0, 10.0, 50.0, 1.0) for day in CELG_DAYS]
    return Response(200, bars)


def pass_handler(url, params):
    if "stocks/bars" in url:
        return _pass_alpaca(params)
    return _pass_tiingo(url)


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def test_volume_window_and_the_split_session() -> None:
    assert SESSIONS[0] == date(2026, 4, 17)
    assert SESSIONS[-1] == date(2026, 4, 30)
    assert len(SESSIONS) == 10
    assert BEFORE == date(2024, 6, 7)
    assert len(CELG_DAYS) >= config.DELISTED_MIN_ROWS
    assert CELG_DAYS[-1] == CELG_LAST


def test_write_prices_passes_and_the_second_tiingo_call_waits(tmp_path) -> None:
    fake = FakeGet(pass_handler)
    clock = Clock()
    connection = _con()
    path = price_checks.write_prices(
        connection,
        fake,
        ALPACA_KEY,
        ALPACA_SECRET,
        TIINGO_KEY,
        path=tmp_path / "prices.md",
        clock=clock,
        sleep=clock.sleep,
    )
    text = path.read_text(encoding="utf-8")
    connection.close()
    assert "## Feed\n\nStatus: PASS" in text
    assert "## Volume\n\nStatus: PASS" in text
    assert "## Split\n\nStatus: PASS" in text
    assert "## Delisted name\n\nStatus: PASS" in text
    assert "Median ratio: 1.0000." in text
    assert "Tiingo split factor: 10.0000." in text
    assert "Last date: 2019-11-20." in text
    assert "feed=sip" in text
    assert "Bar on that session: yes." in text
    assert ALPACA_KEY not in text
    assert ALPACA_SECRET not in text
    assert TIINGO_KEY not in text
    # The first Tiingo call does not wait. Each later call starts at the
    # same instant as the previous one, so it waits the full pace.
    assert clock.slept == [float(config.TIINGO_PACE_S), float(config.TIINGO_PACE_S)]
    assert any(call["headers"].get("Authorization") == f"Token {TIINGO_KEY}" for call in fake.calls)
    assert any(call["headers"].get(config.ALPACA_KEY_HEADER) == ALPACA_KEY for call in fake.calls)
    assert all(call["timeout"] == config.HTTP_TIMEOUT_S for call in fake.calls)


def test_feed_refusal_fails_and_the_other_checks_are_still_written(tmp_path) -> None:
    def handler(url, params):
        one_day = params.get("start") == params.get("end") == config.VOLUME_CHECK_END.isoformat()
        if "stocks/bars" in url and one_day:
            return Response(403, {"message": "forbidden"})
        return pass_handler(url, params)

    fake = FakeGet(handler)
    clock = Clock()
    connection = _con()
    path = price_checks.write_prices(
        connection,
        fake,
        ALPACA_KEY,
        ALPACA_SECRET,
        TIINGO_KEY,
        path=tmp_path / "prices.md",
        clock=clock,
        sleep=clock.sleep,
    )
    text = path.read_text(encoding="utf-8")
    connection.close()
    assert "## Feed\n\nStatus: FAIL" in text
    assert "Protocol §2.3" in text
    assert "| 403 |  |" in text
    assert "feed=sip" in text
    assert ALPACA_KEY not in text
    assert "## Volume\n\nStatus: PASS" in text
    assert "## Delisted name\n\nStatus: PASS" in text


def test_feed_without_a_bar_fails() -> None:
    def handler(url, params):
        assert params["feed"] == "sip"
        assert params["adjustment"] == "raw"
        assert params["symbols"] == "AAPL"
        assert params["timeframe"] == "1Day"
        return Response(200, _alpaca_body("AAPL", []))

    result = price_checks.check_feed(_con(), FakeGet(handler), _headers(), _now, _still)
    assert result.status == "FAIL"
    assert "Protocol §2.3" in result.detail
    assert "Bar on that session: no." in result.detail


def test_volume_below_0_15_fails_as_a_single_exchange_feed() -> None:
    def handler(url, params):
        if "stocks/bars" in url:
            bars = [_alpaca_bar(day, 190.0, 1000.0) for day in SESSIONS]
            return Response(200, _alpaca_body("AAPL", bars))
        bars = [_tiingo_bar(day, 190.0, 10000.0, 190.0, 1.0) for day in SESSIONS]
        return Response(200, bars)

    result = price_checks.check_volume(
        _con(), FakeGet(handler), _headers(), _tiingo_headers(), _now, _still
    )
    assert result.status == "FAIL"
    assert "single-exchange" in result.detail
    assert "Median ratio: 0.1000." in result.detail


def test_volume_above_the_band_must_be_explained() -> None:
    def handler(url, params):
        if "stocks/bars" in url:
            bars = [_alpaca_bar(day, 190.0, 2000.0) for day in SESSIONS]
            return Response(200, _alpaca_body("AAPL", bars))
        bars = [_tiingo_bar(day, 190.0, 1000.0, 190.0, 1.0) for day in SESSIONS]
        return Response(200, bars)

    result = price_checks.check_volume(
        _con(), FakeGet(handler), _headers(), _tiingo_headers(), _now, _still
    )
    assert result.status == "EXPLAIN"
    assert "does not qualify" in result.detail
    assert "Median ratio: 2.0000." in result.detail


def test_volume_with_a_missing_session_must_be_explained() -> None:
    kept = SESSIONS[:-1]

    def handler(url, params):
        if "stocks/bars" in url:
            bars = [_alpaca_bar(day, 190.0, 1000.0) for day in SESSIONS]
            return Response(200, _alpaca_body("AAPL", bars))
        bars = [_tiingo_bar(day, 190.0, 1000.0, 190.0, 1.0) for day in kept]
        return Response(200, bars)

    result = price_checks.check_volume(
        _con(), FakeGet(handler), _headers(), _tiingo_headers(), _now, _still
    )
    assert result.status == "EXPLAIN"
    assert f"| {SESSIONS[-1].isoformat()} | 1000 |  |  |" in result.detail


def test_split_passes_on_the_ten_for_one_jump() -> None:
    def handler(url, params):
        return pass_handler(url, params)

    result = price_checks.check_split(
        _con(), FakeGet(handler), _headers(), _tiingo_headers(), _now, _still
    )
    assert result.status == "PASS"
    assert "Alpaca raw close ratio: 10.0000." in result.detail
    assert "Alpaca adjusted close ratio: 1.0000." in result.detail
    assert "Tiingo adjusted close ratio: 1.0000." in result.detail
    urls = " ".join(line.url for line in result.requests)
    assert "adjustment=raw" in urls
    assert "adjustment=all" in urls
    assert TIINGO_KEY not in urls


def test_split_fails_when_the_factor_is_not_ten() -> None:
    def handler(url, params):
        if "stocks/bars" in url:
            return _pass_alpaca(params)
        return Response(
            200,
            [
                _tiingo_bar(BEFORE, 1000.0, 10.0, 100.0, 1.0),
                _tiingo_bar(config.SPLIT_CHECK_DATE, 100.0, 10.0, 100.0, 1.0),
            ],
        )

    result = price_checks.check_split(
        _con(), FakeGet(handler), _headers(), _tiingo_headers(), _now, _still
    )
    assert result.status == "FAIL"
    assert "Tiingo split factor: 1.0000." in result.detail
    assert "factor was not 10" in result.detail


def test_delisted_name_passes_when_history_ends_on_2019_11_20() -> None:
    def handler(url, params):
        assert "CELG" in url
        bars = [_tiingo_bar(day, 50.0, 10.0, 50.0, 1.0) for day in CELG_DAYS]
        return Response(200, bars)

    result = price_checks.check_delisted(_con(), FakeGet(handler), _tiingo_headers(), _now, _still)
    assert result.status == "PASS"
    assert "Last date: 2019-11-20." in result.detail
    assert "Protocol §1.3" not in result.detail


def test_delisted_name_passes_with_one_stray_row_after_the_last_session() -> None:
    stray = date(2019, 11, 22)
    days = list(CELG_DAYS) + [stray]
    assert CELG_DAYS[-1] == date(2019, 11, 20)
    assert date(2019, 11, 21) not in days

    def handler(url, params):
        bars = [_tiingo_bar(day, 50.0, 10.0, 50.0, 1.0) for day in days]
        return Response(200, bars)

    result = price_checks.check_delisted(_con(), FakeGet(handler), _tiingo_headers(), _now, _still)
    assert result.status == "PASS"
    assert "Stray row after 2019-11-20: 2019-11-22." in result.detail
    assert "2019-11-21" not in result.detail
    assert "Protocol §1.3" not in result.detail


def test_delisted_name_fails_when_history_ends_on_2019_11_19() -> None:
    days = [day for day in CELG_DAYS if day < date(2019, 11, 20)]
    assert days[-1] == date(2019, 11, 19)
    assert len(days) >= config.DELISTED_MIN_ROWS

    def handler(url, params):
        bars = [_tiingo_bar(day, 50.0, 10.0, 50.0, 1.0) for day in days]
        return Response(200, bars)

    result = price_checks.check_delisted(_con(), FakeGet(handler), _tiingo_headers(), _now, _still)
    assert result.status == "FAIL"
    assert "Last date: 2019-11-19." in result.detail
    assert "Stray row" not in result.detail
    assert "Protocol §1.3" in result.detail


def test_owner_explain_line_survives_a_rewrite(tmp_path) -> None:
    path = tmp_path / "prices.md"
    delisted_note = (
        "EXPLAIN (owner, 2026-12-18): one stray row on 2019-11-22 is still a history."
    )
    volume_note = "EXPLAIN (owner, 2026-12-18): the volume gap is the opening auction."
    path.write_text(
        "\n".join(
            [
                "# Price-source checks",
                "",
                "## Volume",
                "",
                "Status: EXPLAIN",
                "",
                volume_note,
                "not an owner line",
                "",
                "## Delisted name",
                "",
                "Status: FAIL",
                "",
                delisted_note,
                "",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    clock = Clock()
    connection = _con()
    price_checks.write_prices(
        connection,
        FakeGet(pass_handler),
        ALPACA_KEY,
        ALPACA_SECRET,
        TIINGO_KEY,
        path=path,
        clock=clock,
        sleep=clock.sleep,
    )
    price_checks.write_prices(
        connection,
        FakeGet(pass_handler),
        ALPACA_KEY,
        ALPACA_SECRET,
        TIINGO_KEY,
        path=path,
        clock=clock,
        sleep=clock.sleep,
    )
    text = path.read_text(encoding="utf-8")
    connection.close()
    volume = text.split("## Volume", 1)[1].split("## ", 1)[0]
    delisted = text.split("## Delisted name", 1)[1]
    assert volume_note in volume
    assert delisted_note in delisted
    assert text.count(delisted_note) == 1
    assert text.count(volume_note) == 1
    assert "not an owner line" not in text
    assert "## Delisted name\n\nStatus: PASS" in text


def test_delisted_name_fails_when_tiingo_returns_nothing() -> None:
    result = price_checks.check_delisted(
        _con(), FakeGet(lambda url, params: Response(200, [])), _tiingo_headers(), _now, _still
    )
    assert result.status == "FAIL"
    assert "No rows." in result.detail
    assert "Protocol §1.3" in result.detail
    assert "survivor sample" in result.detail


def test_blank_keys_make_no_request(tmp_path) -> None:
    fake = FakeGet(pass_handler)
    connection = _con()
    with pytest.raises(RuntimeError, match="Alpaca"):
        price_checks.write_prices(
            connection, fake, "  ", ALPACA_SECRET, TIINGO_KEY, path=tmp_path / "prices.md"
        )
    with pytest.raises(RuntimeError, match="Tiingo"):
        price_checks.write_prices(
            connection, fake, ALPACA_KEY, ALPACA_SECRET, "", path=tmp_path / "prices.md"
        )
    connection.close()
    assert fake.calls == []
    assert not (tmp_path / "prices.md").exists()


def test_prices_command_calls_run_cli(monkeypatch) -> None:
    called = []
    monkeypatch.setattr(price_checks, "run_cli", lambda: called.append("prices"))
    monkeypatch.setattr(sys, "argv", ["v2.checks", "prices"])
    checks.main()
    assert called == ["prices"]


def test_run_cli_reads_keys_from_the_environment(monkeypatch) -> None:
    seen = {}
    monkeypatch.setattr(price_checks, "load_dotenv", lambda path: seen.setdefault("dotenv", path))
    values = {
        config.ALPACA_KEY_ENV: "key-a",
        config.ALPACA_SECRET_ENV: "key-b",
        config.TIINGO_KEY_ENV: "key-c",
    }
    monkeypatch.setattr(price_checks.keys, "read", lambda name: values.get(name, ""))
    connection = db.connect(":memory:")
    monkeypatch.setattr(price_checks.db, "connect", lambda name: connection)

    def fake_write(con, get, key, secret, tiingo_key, **kwargs):
        seen["args"] = (key, secret, tiingo_key, get)

    monkeypatch.setattr(price_checks, "write_prices", fake_write)
    price_checks.run_cli()
    assert seen["dotenv"] == config.ROOT / ".env"
    assert seen["args"] == ("key-a", "key-b", "key-c", requests.get)
