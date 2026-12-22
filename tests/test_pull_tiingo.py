"""Tiingo daily prices from fixture JSON: fields, pacing, aliases and resume."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from v2 import config, db, http, pull_tiingo

KEY = "tiingo-key-123456"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 12, 0, 0)
        self.slept = []

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now = self.now + timedelta(seconds=seconds)


class Response:
    def __init__(self, payload, status_code: int = 200) -> None:
        self.status_code = status_code
        self.payload = payload

    def json(self):
        return self.payload


class FakeGet:
    def __init__(self, payloads: list, clock: Clock | None = None) -> None:
        self.payloads = list(payloads)
        self.clock = clock
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(
            {
                "url": url,
                "params": params,
                "headers": headers,
                "timeout": timeout,
                "at": None if self.clock is None else self.clock.now,
            }
        )
        if not self.payloads:
            raise AssertionError("unexpected Tiingo request")
        return Response(self.payloads.pop(0))


class Boom:
    def __init__(self) -> None:
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(url)
        raise AssertionError("a finished segment was requested again")


class ErrorGet:
    def __init__(self) -> None:
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(params)
        return Response({}, status_code=500)


class MapGet:
    def __init__(self, pages: dict) -> None:
        self.pages = pages
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(url)
        if url not in self.pages:
            raise AssertionError(f"unexpected Tiingo request {url}")
        payload, status = self.pages[url]
        return Response(payload, status_code=status)


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def _fixture(name: str):
    path = Path(__file__).parent / "fixtures" / name
    return json.loads(path.read_text(encoding="utf-8"))


def _alias(tmp_path, body: str):
    path = tmp_path / "ticker_alias.csv"
    path.write_text(",".join(config.ALIAS_COLUMNS) + "\n" + body, encoding="utf-8")
    return path


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _run(con, get, path, tickers, clock=None):
    if clock is None:
        clock = Clock()
    return pull_tiingo.run(
        con,
        get,
        KEY,
        tickers,
        path,
        clock=clock,
        sleep=clock.sleep,
    )


def _symbol(url: str) -> str:
    return url.rsplit("/", 2)[-2]


def _price(day: str, close: float) -> dict:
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


def _daily(con):
    return con.execute(
        """
        SELECT ticker, date, open, high, low, close, volume,
               adj_open, adj_high, adj_low, adj_close, adj_volume,
               div_cash, split_factor
        FROM tiingo_daily
        ORDER BY ticker, date
        """
    ).fetchall()


def _numbers(bar: dict) -> tuple:
    return (
        bar["open"],
        bar["high"],
        bar["low"],
        bar["close"],
        float(bar["volume"]),
        bar["adjOpen"],
        bar["adjHigh"],
        bar["adjLow"],
        bar["adjClose"],
        float(bar["adjVolume"]),
        bar["divCash"],
        bar["splitFactor"],
    )


def test_fixture_fields_request_and_header(tmp_path) -> None:
    con = _con()
    page = _fixture("tiingo_daily.json")
    fake = FakeGet([page])
    written = _run(con, fake, _alias(tmp_path, ""), ["nvda"])
    assert written == 2
    assert len(fake.calls) == 1
    assert fake.calls[0]["url"] == config.TIINGO + "/tiingo/daily/NVDA/prices"
    assert fake.calls[0]["params"] == {
        "startDate": "2011-01-01",
        "endDate": "2026-04-30",
    }
    assert fake.calls[0]["headers"] == {"Authorization": f"Token {KEY}"}
    assert fake.calls[0]["timeout"] == config.HTTP_TIMEOUT_S
    rows = _daily(con)
    assert [row[:2] for row in rows] == [
        ("NVDA", date(2024, 6, 7)),
        ("NVDA", date(2024, 6, 10)),
    ]
    assert rows[0][2:] == _numbers(page[1])
    assert rows[1][2:] == _numbers(page[2])
    logged = con.execute(
        "SELECT args, rows_written, status FROM job_log"
    ).fetchone()
    assert logged == (
        "ticker=NVDA query=NVDA start=2011-01-01 end=2026-04-30",
        2,
        "ok",
    )
    for (url,) in con.execute("SELECT url_without_key FROM http_log").fetchall():
        assert KEY not in url


def test_pacing_uses_the_pace_constant(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "TIINGO_PACE_S", 17)
    con = _con()
    page = _fixture("tiingo_daily.json")
    clock = Clock()
    fake = FakeGet([page, page], clock)
    _run(con, fake, _alias(tmp_path, ""), ["MSFT", "AAPL"], clock)
    assert [_symbol(call["url"]) for call in fake.calls] == ["AAPL", "MSFT"]
    assert clock.slept == [17]
    assert fake.calls[1]["at"] - fake.calls[0]["at"] == timedelta(seconds=17)


def test_resume_skips_an_ok_segment_and_a_refetch_replaces_it(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    page = _fixture("tiingo_daily.json")
    one = _fixture("tiingo_one.json")
    clock = Clock()
    first = FakeGet([page, page], clock)
    assert _run(con, first, path, ["NVDA", "AAPL"], clock) == 4
    boom = Boom()
    assert _run(con, boom, path, ["NVDA", "AAPL"], clock) == 0
    assert boom.calls == []
    con.execute("DELETE FROM job_log WHERE args LIKE 'ticker=AAPL %'")
    second = FakeGet([one], clock)
    assert _run(con, second, path, ["NVDA", "AAPL"], clock) == 1
    assert [_symbol(call["url"]) for call in second.calls] == ["AAPL"]
    found = con.execute(
        "SELECT ticker, date, close FROM tiingo_daily ORDER BY ticker, date"
    ).fetchall()
    assert found == [
        ("AAPL", date(2024, 6, 11), one[0]["close"]),
        ("NVDA", date(2024, 6, 7), page[1]["close"]),
        ("NVDA", date(2024, 6, 10), page[2]["close"]),
    ]


def test_an_empty_response_is_requested_again_on_rerun(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    clock = Clock()
    assert _run(con, FakeGet([[]], clock), path, ["CELG"], clock) == 0
    status, rows = con.execute("SELECT status, rows_written FROM job_log").fetchone()
    assert (status, rows) == ("empty", 0)
    page = _fixture("tiingo_one.json")
    again = FakeGet([page], clock)
    assert _run(con, again, path, ["CELG"], clock) == 1
    assert [_symbol(call["url"]) for call in again.calls] == ["CELG"]


def test_alias_is_the_query_symbol_and_the_member_is_stored(tmp_path) -> None:
    con = _con()
    con.execute(
        """
        INSERT INTO ticker_alias (
            member_symbol, source, valid_from, query_symbol, valid_to, note
        ) VALUES ('KEEP', 'alpaca', ?, 'KEEP', NULL, NULL)
        """,
        [date(2020, 1, 1)],
    )
    path = _alias(
        tmp_path,
        "fb,Tiingo,2022-06-09,meta,,rename\n"
        "old,alpaca,2023-01-01,zzz,,not used as a tiingo query\n",
    )
    fake = FakeGet([
        [_price("2011-01-03", 1), _price("2022-06-09", 9)],
        [_price("2011-01-03", 7), _price("2022-06-09", 2)],
    ])
    assert _run(con, fake, path, ["fb"], Clock()) == 2
    assert [_symbol(call["url"]) for call in fake.calls] == ["FB", "META"]
    assert [call["params"] for call in fake.calls] == [
        {"startDate": "2011-01-01", "endDate": "2022-06-08"},
        {"startDate": "2022-06-09", "endDate": "2026-04-30"},
    ]
    assert con.execute(
        "SELECT ticker, date, close FROM tiingo_daily ORDER BY date"
    ).fetchall() == [
        ("FB", date(2011, 1, 3), 1),
        ("FB", date(2022, 6, 9), 2),
    ]
    stored = con.execute(
        """
        SELECT member_symbol, source, query_symbol
        FROM ticker_alias
        ORDER BY member_symbol
        """
    ).fetchall()
    assert stored == [("FB", "tiingo", "META"), ("OLD", "alpaca", "ZZZ")]


def test_an_error_is_retried_on_the_next_run(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    clock = Clock()
    bad = ErrorGet()
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, bad, path, ["AAPL"], clock)
    assert len(bad.calls) == config.HTTP_MAX_TRIES
    status, note = con.execute("SELECT status, note FROM job_log").fetchone()
    assert status == "error"
    assert KEY not in note
    assert con.execute("SELECT COUNT(*) FROM tiingo_daily").fetchone()[0] == 0
    page = _fixture("tiingo_one.json")
    again = FakeGet([page], clock)
    assert _run(con, again, path, ["AAPL"], clock) == 1
    assert _daily(con)[0][:2] == ("AAPL", date(2024, 6, 11))


def test_universe_s2_requests_members_in_the_long_window_plus_qqq_and_spy(tmp_path) -> None:
    con = _con()
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [
            (date(2012, 1, 3), "AAPL"),
            (date(2012, 1, 2), "MSFT"),
            (date(2026, 4, 30), "QQQ"),
        ],
    )
    fake = FakeGet([[], [], []])
    written = _run(con, fake, _alias(tmp_path, ""), None)
    assert written == 0
    assert [_symbol(call["url"]) for call in fake.calls] == ["AAPL", "QQQ", "SPY"]
    assert fake.calls[0]["params"]["startDate"] == "2011-01-01"
    assert con.execute("SELECT COUNT(*) FROM job_log WHERE status = 'empty'").fetchone()[0] == 3


def test_explicit_tickers_are_not_expanded(tmp_path) -> None:
    con = _con()
    con.execute(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [date(2012, 1, 3), "MSFT"],
    )
    fake = FakeGet([[]])
    _run(con, fake, _alias(tmp_path, ""), ["aapl"])
    assert [_symbol(call["url"]) for call in fake.calls] == ["AAPL"]


def test_a_bad_alias_file_does_not_request_or_wipe_the_table(tmp_path) -> None:
    con = _con()
    con.execute(
        """
        INSERT INTO ticker_alias (
            member_symbol, source, valid_from, query_symbol, valid_to, note
        ) VALUES ('KEEP', 'tiingo', ?, 'KEEP', NULL, NULL)
        """,
        [date(2020, 1, 1)],
    )
    path = _alias(
        tmp_path,
        "AA,tiingo,2023-01-01,BB,2023-06-01,one\n"
        "AA,tiingo,2023-06-01,CC,,two\n",
    )
    fake = FakeGet([])
    with pytest.raises(RuntimeError, match="overlap"):
        _run(con, fake, path, ["AA"])
    assert fake.calls == []
    assert con.execute("SELECT member_symbol FROM ticker_alias").fetchone()[0] == "KEEP"


def test_an_empty_key_does_not_request_or_wipe_the_table(tmp_path) -> None:
    con = _con()
    con.execute(
        """
        INSERT INTO ticker_alias (
            member_symbol, source, valid_from, query_symbol, valid_to, note
        ) VALUES ('KEEP', 'tiingo', ?, 'KEEP', NULL, NULL)
        """,
        [date(2020, 1, 1)],
    )
    fake = FakeGet([])
    with pytest.raises(RuntimeError, match="empty"):
        pull_tiingo.run(con, fake, "  ", ["AAPL"], _alias(tmp_path, ""))
    assert fake.calls == []
    assert con.execute("SELECT member_symbol FROM ticker_alias").fetchone()[0] == "KEEP"


def test_an_empty_membership_window_does_not_request(tmp_path) -> None:
    con = _con()
    fake = FakeGet([])
    with pytest.raises(RuntimeError, match="membership"):
        _run(con, fake, _alias(tmp_path, ""), None)
    assert fake.calls == []


def test_404_is_logged_and_the_next_symbol_is_requested(tmp_path, capsys) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    clock = Clock()
    page = _fixture("tiingo_one.json")
    fake = MapGet(
        {
            config.TIINGO + "/tiingo/daily/AAPL/prices": (page, 200),
            config.TIINGO + "/tiingo/daily/CTRP/prices": ({"detail": "Not found."}, 404),
            config.TIINGO + "/tiingo/daily/MSFT/prices": (page, 200),
        }
    )
    written = _run(con, fake, path, ["AAPL", "CTRP", "MSFT"], clock)
    assert [_symbol(url) for url in fake.calls] == ["AAPL", "CTRP", "MSFT"]
    assert written == 2
    logged = con.execute(
        "SELECT args, status, note, rows_written FROM job_log ORDER BY args"
    ).fetchall()
    assert logged[1][1:] == ("empty", "404 no data", 0)
    assert "CTRP" in logged[1][0]
    assert KEY not in (logged[1][2] or "")
    assert con.execute(
        "SELECT COUNT(*) FROM tiingo_daily WHERE ticker = 'CTRP'"
    ).fetchone()[0] == 0
    first_lines = capsys.readouterr().out.splitlines()
    other = [
        line
        for line in first_lines
        if not line.startswith("pull_tiingo ") and " UTC pull_tiingo " not in line
    ]
    assert other == ["CTRP"]
    again = MapGet(
        {config.TIINGO + "/tiingo/daily/CTRP/prices": (page, 200)}
    )
    assert _run(con, again, path, ["AAPL", "CTRP", "MSFT"], clock) == 1
    assert [_symbol(url) for url in again.calls] == ["CTRP"]
    again_lines = capsys.readouterr().out.splitlines()
    assert "CTRP" not in again_lines


def test_command_line_accepts_tickers_or_universe_s2() -> None:
    assert pull_tiingo.parse_args(["--universe", "s2"]) is None
    assert pull_tiingo.parse_args(["--tickers", "aapl, msft"]) == ["AAPL", "MSFT"]
    with pytest.raises(SystemExit):
        pull_tiingo.parse_args([])
    with pytest.raises(SystemExit):
        pull_tiingo.parse_args(["--tickers", "AAPL", "--universe", "s2"])
    with pytest.raises(RuntimeError, match="no tickers"):
        pull_tiingo.parse_args(["--tickers", ","])


def test_progress_lines_match_stored_tiingo_rows(tmp_path, capsys) -> None:
    con = _con()
    page = _fixture("tiingo_daily.json")
    _run(con, FakeGet([page]), _alias(tmp_path, ""), ["NVDA"])
    lines = capsys.readouterr().out.splitlines()
    assert KEY not in "\n".join(lines)
    assert lines[0] == "pull_tiingo planned=1 done=0 to_pull=1"
    assert "ticker=NVDA" in lines[1]
    assert "received 4 rows" in lines[1]
    assert "wrote tiingo_daily 2" in lines[1]
    assert "dropped 1 holdout" in lines[1]
    assert con.execute("SELECT COUNT(*) FROM tiingo_daily").fetchone()[0] == 2
    assert lines[-1].startswith("pull_tiingo end ok=1 empty=0 error=0")
    assert "wrote tiingo_daily 2" in lines[-1]


def test_progress_deleted_count_matches_tiingo_rows_removed(tmp_path, capsys) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    clock = Clock()
    _run(con, FakeGet([_fixture("tiingo_daily.json")], clock), path, ["NVDA"], clock)
    capsys.readouterr()
    before = {
        row for row in con.execute("SELECT ticker, date FROM tiingo_daily").fetchall()
    }
    con.execute("DELETE FROM job_log")
    _run(con, FakeGet([_fixture("tiingo_one.json")], clock), path, ["NVDA"], clock)
    after = {
        row for row in con.execute("SELECT ticker, date FROM tiingo_daily").fetchall()
    }
    gone = len(before - after)
    lines = capsys.readouterr().out.splitlines()
    unit = [line for line in lines if " UTC pull_tiingo " in line][0]
    assert f"deleted tiingo_daily {gone}" in unit
    assert gone == 2


def test_progress_empty_and_error_tiingo_units(tmp_path, capsys) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    _run(con, FakeGet([[]]), path, ["AAPL"])
    empty_lines = capsys.readouterr().out.splitlines()
    assert KEY not in "\n".join(empty_lines)
    assert ": empty," in empty_lines[1]
    assert empty_lines[-1].startswith("pull_tiingo end ok=0 empty=1 error=0")

    class ErrorGet:
        def __call__(self, url, params=None, headers=None, timeout=None):
            return Response({}, status_code=500)

    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, ErrorGet(), path, ["MSFT"])
    error_lines = capsys.readouterr().out.splitlines()
    assert KEY not in "\n".join(error_lines)
    assert ": error," in error_lines[1]
    assert "note " in error_lines[1]
    assert error_lines[-1].startswith("pull_tiingo end ok=0 empty=0 error=1")
