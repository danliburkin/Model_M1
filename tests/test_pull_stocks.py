"""Alpaca stock bars from fixture JSON: pages, dates, adjustments, aliases, resume."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from v2 import config, db, http, pull_stocks

KEY = "alpaca-key-123456"
SECRET = "alpaca-secret-123456"
URL = config.ALPACA_DATA + "/v2/stocks/bars"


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
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(
            {"url": url, "params": params, "headers": headers, "timeout": timeout}
        )
        if not self.payloads:
            raise AssertionError("unexpected stock request")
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


def _run(con, get, path, tickers, start, end, batch_size=None):
    clock = Clock()
    return pull_stocks.run(
        con,
        get,
        KEY,
        SECRET,
        start,
        end,
        tickers,
        path,
        clock=clock,
        sleep=clock.sleep,
        batch_size=batch_size,
    )


def _params(symbols: str, adjustment: str, start: str, end: str, token: str | None = None):
    params = {
        "symbols": symbols,
        "timeframe": "1Day",
        "start": start,
        "end": end,
        "limit": 10000,
        "adjustment": adjustment,
        "feed": "sip",
    }
    if token is not None:
        params["page_token"] = token
    return params


def _bars(con):
    return con.execute(
        """
        SELECT ticker, date, adjustment, open, high, low, close, volume, vwap, trades
        FROM alpaca_stock_bar
        ORDER BY ticker, adjustment, date
        """
    ).fetchall()


def test_pages_new_york_dates_and_both_adjustments(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    fake = FakeGet([
        _fixture("alpaca_stock_page1.json"),
        _fixture("alpaca_stock_page2.json"),
        _fixture("alpaca_stock_all.json"),
    ])
    written = _run(con, fake, path, ["AAPL"], date(2024, 3, 1), date(2024, 7, 1))
    assert written == 4
    assert [call["url"] for call in fake.calls] == [URL, URL, URL]
    assert [call["params"] for call in fake.calls] == [
        _params("AAPL", "raw", "2024-03-01", "2024-07-01"),
        _params("AAPL", "raw", "2024-03-01", "2024-07-01", "p2"),
        _params("AAPL", "all", "2024-03-01", "2024-07-01"),
    ]
    assert fake.calls[0]["headers"] == {
        config.ALPACA_KEY_HEADER: KEY,
        config.ALPACA_SECRET_HEADER: SECRET,
    }
    assert fake.calls[0]["timeout"] == config.HTTP_TIMEOUT_S
    assert _bars(con) == [
        ("AAPL", date(2024, 3, 1), "all", 100.0, 101.0, 99.0, 100.5, 8.0, 100.1, 2),
        ("AAPL", date(2024, 3, 1), "raw", 1.1, 2.6, 0.5, 1.5, 10.0, 1.4, 3),
        ("AAPL", date(2024, 6, 30), "raw", 10.0, 11.0, 9.0, 10.5, 20.0, 10.2, 4),
        ("AAPL", date(2024, 7, 1), "raw", 11.0, 12.0, 10.0, 11.5, 21.0, 11.2, 5),
    ]
    logged = con.execute(
        "SELECT args, rows_written, status FROM job_log ORDER BY args"
    ).fetchall()
    assert logged == [
        (
            "ticker=AAPL query=AAPL adjustment=all start=2024-03-01 end=2024-07-01",
            1,
            "ok",
        ),
        (
            "ticker=AAPL query=AAPL adjustment=raw start=2024-03-01 end=2024-07-01",
            3,
            "ok",
        ),
    ]
    for (url,) in con.execute("SELECT url_without_key FROM http_log").fetchall():
        assert KEY not in url
        assert SECRET not in url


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
        "fb,Alpaca,2023-06-03,meta,,rename\n"
        "old,tiingo,2023-01-01,zzz,,not used for stocks\n",
    )
    page = _fixture("alpaca_alias_bars.json")
    fake = FakeGet([page, page, page, page, page, page])
    _run(con, fake, path, ["fb", "old"], date(2023, 6, 1), date(2023, 6, 5))
    assert [call["params"]["symbols"] for call in fake.calls] == [
        "FB",
        "OLD",
        "META",
        "FB",
        "OLD",
        "META",
    ]
    assert [call["params"]["adjustment"] for call in fake.calls] == [
        "raw", "raw", "raw", "all", "all", "all",
    ]
    assert [call["params"]["start"] for call in fake.calls] == [
        "2023-06-01",
        "2023-06-01",
        "2023-06-03",
        "2023-06-01",
        "2023-06-01",
        "2023-06-03",
    ]
    assert [call["params"]["end"] for call in fake.calls] == [
        "2023-06-02",
        "2023-06-05",
        "2023-06-05",
        "2023-06-02",
        "2023-06-05",
        "2023-06-05",
    ]
    closes = con.execute(
        """
        SELECT ticker, date, adjustment, close
        FROM alpaca_stock_bar
        ORDER BY adjustment, ticker, date
        """
    ).fetchall()
    assert closes == [
        ("FB", date(2023, 6, 1), "all", 1),
        ("FB", date(2023, 6, 5), "all", 8),
        ("OLD", date(2023, 6, 1), "all", 3),
        ("OLD", date(2023, 6, 5), "all", 4),
        ("FB", date(2023, 6, 1), "raw", 1),
        ("FB", date(2023, 6, 5), "raw", 8),
        ("OLD", date(2023, 6, 1), "raw", 3),
        ("OLD", date(2023, 6, 5), "raw", 4),
    ]
    stored = con.execute(
        """
        SELECT member_symbol, source, query_symbol
        FROM ticker_alias
        ORDER BY member_symbol
        """
    ).fetchall()
    assert stored == [("FB", "alpaca", "META"), ("OLD", "tiingo", "ZZZ")]


def test_resume_skips_a_finished_segment_and_a_refetch_replaces_it(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    start, end = date(2024, 6, 3), date(2024, 6, 4)
    two = _fixture("alpaca_aapl_two.json")
    one = _fixture("alpaca_aapl_one.json")
    first = FakeGet([two, two])
    assert _run(con, first, path, ["AAPL"], start, end) == 4
    boom = Boom()
    assert _run(con, boom, path, ["AAPL"], start, end) == 0
    assert boom.calls == []
    con.execute("DELETE FROM job_log WHERE args LIKE '%adjustment=raw%'")
    second = FakeGet([one])
    assert _run(con, second, path, ["AAPL"], start, end) == 1
    assert second.calls[0]["params"]["adjustment"] == "raw"
    assert len(second.calls) == 1
    found = con.execute(
        "SELECT date, adjustment, close FROM alpaca_stock_bar ORDER BY adjustment, date"
    ).fetchall()
    assert found == [
        (date(2024, 6, 3), "all", 1),
        (date(2024, 6, 4), "all", 2),
        (date(2024, 6, 3), "raw", 7),
    ]


def test_a_null_bars_segment_is_requested_again_on_rerun(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    start, end = date(2024, 6, 3), date(2024, 6, 4)
    empty = _fixture("alpaca_bars_empty.json")
    first = FakeGet([empty, empty])
    assert _run(con, first, path, ["AAPL"], start, end) == 0
    assert con.execute("SELECT COUNT(*) FROM alpaca_stock_bar").fetchone()[0] == 0
    logged = con.execute(
        "SELECT rows_written, status FROM job_log ORDER BY args"
    ).fetchall()
    assert logged == [(0, "empty"), (0, "empty")]
    page = _fixture("alpaca_aapl_two.json")
    second = FakeGet([page, page])
    assert _run(con, second, path, ["AAPL"], start, end) == 4
    assert [call["params"]["adjustment"] for call in second.calls] == ["raw", "all"]
    assert con.execute("SELECT COUNT(*) FROM alpaca_stock_bar").fetchone()[0] == 4
    boom = Boom()
    assert _run(con, boom, path, ["AAPL"], start, end) == 0
    assert boom.calls == []


def test_an_error_is_retried_on_the_next_run(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    bad = ErrorGet()
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, bad, path, ["AAPL"], date(2024, 6, 3), date(2024, 6, 4))
    assert len(bad.calls) == 2 * config.HTTP_MAX_TRIES
    logged = con.execute("SELECT status, note FROM job_log ORDER BY args").fetchall()
    assert [row[0] for row in logged] == ["error", "error"]
    assert KEY not in logged[0][1]
    assert SECRET not in logged[0][1]
    assert con.execute("SELECT COUNT(*) FROM alpaca_stock_bar").fetchone()[0] == 0
    page = _fixture("alpaca_aapl_one.json")
    again = FakeGet([page, page])
    assert _run(con, again, path, ["AAPL"], date(2024, 6, 3), date(2024, 6, 4)) == 2
    assert [call["params"]["adjustment"] for call in again.calls] == ["raw", "all"]


def test_universe_s1_requests_members_plus_qqq_and_spy(tmp_path) -> None:
    con = _con()
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [(date(2024, 1, 2), "AAPL"), (date(2023, 12, 29), "MSFT")],
    )
    empty = _fixture("alpaca_bars_empty.json")
    fake = FakeGet([empty, empty])
    written = _run(con, fake, _alias(tmp_path, ""), None, date(2024, 1, 2), date(2024, 1, 31))
    assert written == 0
    assert [call["params"]["symbols"] for call in fake.calls] == ["AAPL,QQQ,SPY", "AAPL,QQQ,SPY"]
    assert con.execute("SELECT COUNT(*) FROM job_log WHERE status = 'empty'").fetchone()[0] == 6


def test_symbols_are_requested_in_batches_of_the_given_size(tmp_path) -> None:
    con = _con()
    empty = _fixture("alpaca_bars_empty.json")
    fake = FakeGet([empty, empty, empty, empty])
    _run(
        con,
        fake,
        _alias(tmp_path, ""),
        ["CCC", "AAA", "BBB"],
        date(2024, 1, 2),
        date(2024, 1, 3),
        batch_size=2,
    )
    assert [call["params"]["symbols"] for call in fake.calls] == [
        "AAA,BBB",
        "CCC",
        "AAA,BBB",
        "CCC",
    ]


def test_a_bad_alias_file_does_not_request_or_wipe_the_table(tmp_path) -> None:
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
        "AA,alpaca,2023-01-01,BB,2023-06-01,one\n"
        "AA,alpaca,2023-06-01,CC,,two\n",
    )
    fake = FakeGet([])
    with pytest.raises(RuntimeError, match="overlap"):
        _run(con, fake, path, ["AA"], date(2023, 1, 1), date(2023, 6, 30))
    assert fake.calls == []
    assert con.execute("SELECT member_symbol FROM ticker_alias").fetchone()[0] == "KEEP"


def test_empty_keys_and_the_holdout_do_not_request(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    fake = FakeGet([])
    with pytest.raises(RuntimeError, match="empty"):
        pull_stocks.run(
            con, fake, "", SECRET, date(2024, 1, 2), date(2024, 1, 3), ["AAPL"], path
        )
    with pytest.raises(RuntimeError, match="holdout"):
        _run(con, fake, path, ["AAPL"], date(2023, 1, 1), date(2026, 5, 1))
    assert fake.calls == []


def test_a_500_logs_error_and_the_run_fails_after_the_other_units(tmp_path) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    bad = ErrorGet()
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, bad, path, ["AAPL", "MSFT"], date(2024, 6, 3), date(2024, 6, 4), batch_size=1)
    logged = con.execute(
        "SELECT args, status FROM job_log ORDER BY args"
    ).fetchall()
    assert len(logged) == 4
    assert all(status == "error" for _, status in logged)
    assert any("ticker=MSFT" in args for args, _ in logged)


def test_command_line_defaults_and_the_s1_choice() -> None:
    assert pull_stocks.parse_args(["--universe", "s1"]) == (
        date(2023, 1, 1),
        date(2026, 4, 30),
        None,
    )
    assert pull_stocks.parse_args(
        ["--tickers", "aapl, msft", "--start", "2024-01-02", "--end", "2024-01-31"]
    ) == (date(2024, 1, 2), date(2024, 1, 31), ["AAPL", "MSFT"])
    with pytest.raises(SystemExit):
        pull_stocks.parse_args([])
    with pytest.raises(SystemExit):
        pull_stocks.parse_args(["--tickers", "AAPL", "--universe", "s1"])
    with pytest.raises(RuntimeError, match="no tickers"):
        pull_stocks.parse_args(["--tickers", ","])


def _no_key(lines: list[str]) -> None:
    text = "\n".join(lines)
    assert KEY not in text
    assert SECRET not in text


def test_progress_lines_match_stored_stock_rows(tmp_path, capsys) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    fake = FakeGet([
        _fixture("alpaca_stock_page1.json"),
        _fixture("alpaca_stock_page2.json"),
        _fixture("alpaca_stock_all.json"),
    ])
    _run(con, fake, path, ["AAPL"], date(2024, 3, 1), date(2024, 7, 1))
    lines = capsys.readouterr().out.splitlines()
    _no_key(lines)
    assert lines[0] == "pull_stocks planned=2 done=0 to_pull=2"
    unit_lines = [line for line in lines if " UTC pull_stocks " in line]
    assert len(unit_lines) == 2
    raw = [line for line in unit_lines if "adjustment=raw" in line][0]
    adjusted = [line for line in unit_lines if "adjustment=all" in line][0]
    assert "received 4 bars" in raw
    assert "wrote alpaca_stock_bar 3" in raw
    assert "received 1 bars" in adjusted
    assert "wrote alpaca_stock_bar 1" in adjusted
    stored = con.execute("SELECT COUNT(*) FROM alpaca_stock_bar").fetchone()[0]
    assert stored == 4
    assert "wrote alpaca_stock_bar 4" in lines[-1]
    assert lines[-1].startswith("pull_stocks end ok=2 empty=0 error=0")


def test_progress_deleted_count_matches_stock_rows_removed(tmp_path, capsys) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    start, end = date(2024, 6, 3), date(2024, 6, 4)
    two = _fixture("alpaca_aapl_two.json")
    one = _fixture("alpaca_aapl_one.json")
    _run(con, FakeGet([two, two]), path, ["AAPL"], start, end)
    capsys.readouterr()
    before = {
        row
        for row in con.execute(
            "SELECT ticker, date, adjustment FROM alpaca_stock_bar"
        ).fetchall()
    }
    con.execute("DELETE FROM job_log WHERE args LIKE '%adjustment=raw%'")
    _run(con, FakeGet([one]), path, ["AAPL"], start, end)
    after = {
        row
        for row in con.execute(
            "SELECT ticker, date, adjustment FROM alpaca_stock_bar"
        ).fetchall()
    }
    gone = len(before - after)
    lines = capsys.readouterr().out.splitlines()
    unit = [line for line in lines if " UTC pull_stocks " in line][0]
    assert f"deleted alpaca_stock_bar {gone}" in unit
    assert gone == 1


def test_progress_empty_and_error_stock_units(tmp_path, capsys) -> None:
    con = _con()
    path = _alias(tmp_path, "")
    empty = _fixture("alpaca_bars_empty.json")
    _run(con, FakeGet([empty, empty]), path, ["AAPL"], date(2024, 6, 3), date(2024, 6, 4))
    empty_lines = capsys.readouterr().out.splitlines()
    _no_key(empty_lines)
    assert empty_lines[0] == "pull_stocks planned=2 done=0 to_pull=2"
    assert sum(1 for line in empty_lines if ": empty," in line) == 2
    assert empty_lines[-1].startswith("pull_stocks end ok=0 empty=2 error=0")
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, ErrorGet(), path, ["MSFT"], date(2024, 6, 3), date(2024, 6, 4))
    error_lines = capsys.readouterr().out.splitlines()
    _no_key(error_lines)
    assert any(": error," in line and "note " in line for line in error_lines)
    assert error_lines[-1].startswith("pull_stocks end ok=0 empty=0 error=2")
