"""Option pull on fixture JSON: pages, New York dates, batches, resume."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from v2 import config, db, http, pull_options

KEY = "alpaca-key-123456"
SECRET = "alpaca-secret-123456"
START = date(2025, 4, 1)
END = date(2025, 4, 30)
DATES = [
    date(2025, 4, 17),
    date(2025, 5, 16),
    date(2025, 6, 20),
    date(2025, 7, 18),
    date(2025, 8, 15),
]
CONTRACT_URL = config.ALPACA_TRADING + "/v2/options/contracts"
BAR_URL = config.ALPACA_DATA + "/v1beta1/options/bars"
KEPT = [
    "AAPL250417C00170000",
    "AAPL250417C00170500",
    "AAPL250417P00170000",
]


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
            raise AssertionError("unexpected option request")
        return Response(self.payloads.pop(0))


class Boom:
    def __init__(self) -> None:
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(url)
        raise AssertionError("a finished pair was requested again")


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


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _run(con, get, tickers, start=START, end=END):
    clock = Clock()
    return pull_options.run(
        con, get, KEY, SECRET, start, end, tickers, clock=clock, sleep=clock.sleep
    )


def _rest(first_pages: list) -> list:
    pages = list(first_pages)
    for _ in DATES[1:]:
        pages.append({"option_contracts": [], "next_page_token": None})
    return pages


def _empty_contract() -> dict:
    return {"option_contracts": [], "next_page_token": None}


def test_pages_filter_new_york_dates_and_leave_aliases_alone() -> None:
    con = _con()
    con.execute(
        """
        INSERT INTO ticker_alias (
            member_symbol, source, valid_from, query_symbol, valid_to, note
        ) VALUES ('AAPL', 'alpaca', ?, 'OLD', NULL, NULL)
        """,
        [date(2020, 1, 1)],
    )
    fake = FakeGet(_rest(_fixture("alpaca_option_contracts.json") + _fixture("alpaca_option_bars.json")))
    assert _run(con, fake, ["AAPL"]) == 2
    assert [call["url"] for call in fake.calls] == [
        CONTRACT_URL, CONTRACT_URL, BAR_URL, BAR_URL,
        CONTRACT_URL, CONTRACT_URL, CONTRACT_URL, CONTRACT_URL,
    ]
    assert [call["params"]["expiration_date"] for call in fake.calls if call["url"] == CONTRACT_URL] == [
        "2025-04-17", "2025-04-17", "2025-05-16", "2025-06-20", "2025-07-18", "2025-08-15",
    ]
    assert "page_token" not in fake.calls[0]["params"]
    assert fake.calls[1]["params"]["page_token"] == "oc2"
    assert fake.calls[0]["params"]["underlying_symbols"] == "AAPL"
    assert fake.calls[0]["params"]["status"] == "inactive"
    assert fake.calls[0]["params"]["limit"] == 10000
    assert fake.calls[0]["headers"] == {
        config.ALPACA_KEY_HEADER: KEY,
        config.ALPACA_SECRET_HEADER: SECRET,
    }
    assert fake.calls[0]["timeout"] == config.HTTP_TIMEOUT_S
    assert fake.calls[2]["params"] == {
        "symbols": ",".join(KEPT),
        "timeframe": "1Day",
        "start": "2025-04-01",
        "end": "2025-04-16",
        "limit": 10000,
    }
    assert fake.calls[3]["params"]["page_token"] == "b2"
    for call in fake.calls:
        assert "feed" not in call["params"]
        assert "adjustment" not in call["params"]
    stored = con.execute(
        """
        SELECT contract, type, strike, root_symbol, size, kept, drop_reason
        FROM option_contract
        ORDER BY contract
        """
    ).fetchall()
    assert stored == [
        ("AAPL1250417C00170000", "C", 170.0, "AAPL", 100, False, "symbol"),
        ("AAPL250417C00170000", "C", 170.0, "AAPL", 100, True, None),
        ("AAPL250417C00170500", "C", 170.5, "AAPL", 100, True, None),
        ("AAPL250417C00175000", "C", 175.0, "AAPL1", 100, False, "root_symbol"),
        ("AAPL250417C00180000", "C", 180.0, "AAPL", 10, False, "size"),
        ("AAPL250417C00182250", "C", 182.25, "AAPL", 100, False, "strike"),
        ("AAPL250417P00170000", "P", 170.0, "AAPL", 100, True, None),
        ("NOT_A_CONTRACT", "C", 1.25, "NO", 10, False, "symbol"),
    ]
    assert con.execute(
        """
        SELECT contract, date, close, volume, vwap, trades
        FROM option_bar
        ORDER BY contract, date
        """
    ).fetchall() == [
        ("AAPL250417C00170000", date(2025, 4, 2), 2.5, 1520.0, 2.33, 310),
        ("AAPL250417P00170000", date(2025, 4, 16), 3.5, 4.0, 3.25, 5),
    ]
    logged = con.execute(
        "SELECT args, rows_written, status FROM job_log ORDER BY args"
    ).fetchall()
    assert logged == [
        ("underlying=AAPL expiry=2025-04-17 start=2025-04-01 end=2025-04-30", 2, "ok"),
        ("underlying=AAPL expiry=2025-05-16 start=2025-04-01 end=2025-04-30", 0, "empty"),
        ("underlying=AAPL expiry=2025-06-20 start=2025-04-01 end=2025-04-30", 0, "empty"),
        ("underlying=AAPL expiry=2025-07-18 start=2025-04-01 end=2025-04-30", 0, "empty"),
        ("underlying=AAPL expiry=2025-08-15 start=2025-04-01 end=2025-04-30", 0, "empty"),
    ]
    assert con.execute("SELECT query_symbol FROM ticker_alias").fetchone()[0] == "OLD"
    for (url,) in con.execute("SELECT url_without_key FROM http_log").fetchall():
        assert KEY not in url
        assert SECRET not in url


def test_kept_contracts_are_requested_in_batches_of_100() -> None:
    con = _con()
    contracts = []
    for i in range(101):
        cents = 5000 + i * 50
        contracts.append({
            "symbol": f"AAPL250417C{cents * 10:08d}",
            "expiration_date": "2025-04-17",
            "root_symbol": "AAPL",
            "type": "call",
            "strike_price": f"{cents / 100:.2f}",
            "size": "100",
        })
    symbols = [row["symbol"] for row in contracts]
    empty_bars = {"bars": {}, "next_page_token": None}
    fake = FakeGet(_rest([
        {"option_contracts": contracts, "next_page_token": None},
        empty_bars,
        empty_bars,
    ]))
    assert _run(con, fake, ["AAPL"]) == 0
    assert config.BAR_BATCH == 100
    assert fake.calls[1]["url"] == BAR_URL
    assert fake.calls[1]["params"]["symbols"] == ",".join(symbols[:100])
    assert fake.calls[2]["params"]["symbols"] == symbols[100]
    assert len(fake.calls) == 7


def test_resume_skips_a_finished_pair_and_a_refetch_replaces_it() -> None:
    con = _con()
    first = FakeGet(_rest(
        _fixture("alpaca_option_contracts.json") + _fixture("alpaca_option_bars.json")
    ))
    assert _run(con, first, ["AAPL"]) == 2
    empty_again = FakeGet([_empty_contract() for _ in DATES[1:]])
    assert _run(con, empty_again, ["AAPL"]) == 0
    assert [call["params"]["expiration_date"] for call in empty_again.calls] == [
        day.isoformat() for day in DATES[1:]
    ]
    con.execute("DELETE FROM job_log")
    put = {
        "symbol": "AAPL250417P00170000",
        "expiration_date": "2025-04-17",
        "root_symbol": "AAPL",
        "type": "put",
        "strike_price": "170",
        "size": "100",
    }
    bar = {
        "bars": {
            "AAPL250417P00170000": [{
                "t": "2025-04-16T04:00:00Z",
                "o": 1, "h": 1, "l": 1, "c": 1, "v": 1, "n": 1, "vw": 1,
            }]
        },
        "next_page_token": None,
    }
    second = FakeGet(_rest([
        {"option_contracts": [put], "next_page_token": None},
        bar,
    ]))
    assert _run(con, second, ["AAPL"]) == 1
    assert con.execute(
        "SELECT contract, kept FROM option_contract ORDER BY contract"
    ).fetchall() == [("AAPL250417P00170000", True)]
    assert con.execute(
        "SELECT contract, date, close FROM option_bar"
    ).fetchall() == [("AAPL250417P00170000", date(2025, 4, 16), 1.0)]


def test_an_error_is_retried_and_an_empty_window_does_not_request() -> None:
    con = _con()
    bad = ErrorGet()
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, bad, ["AAPL"])
    assert len(bad.calls) == len(DATES) * config.HTTP_MAX_TRIES
    logged = con.execute("SELECT status, note FROM job_log").fetchall()
    assert len(logged) == len(DATES)
    assert all(row[0] == "error" for row in logged)
    assert "HTTP 500" in logged[0][1]
    assert KEY not in logged[0][1]
    assert SECRET not in logged[0][1]
    assert con.execute("SELECT COUNT(*) FROM option_contract").fetchone()[0] == 0
    again = FakeGet([_empty_contract() for _ in DATES])
    assert _run(con, again, ["AAPL"]) == 0
    assert len(again.calls) == len(DATES)
    quiet = FakeGet([])
    assert _run(con, quiet, ["AAPL"], date(2023, 6, 1), date(2023, 6, 1)) == 0
    assert quiet.calls == []


def test_universe_s1_is_members_in_the_window_plus_qqq_and_spy() -> None:
    con = _con()
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [(START, "AAPL"), (date(2025, 3, 31), "MSFT")],
    )
    fake = FakeGet([_empty_contract() for _ in range(3 * len(DATES))])
    assert _run(con, fake, None) == 0
    assert [call["params"]["underlying_symbols"] for call in fake.calls] == (
        ["AAPL"] * len(DATES) + ["QQQ"] * len(DATES) + ["SPY"] * len(DATES)
    )


def test_empty_keys_holdout_and_a_missing_membership_do_not_request() -> None:
    con = _con()
    fake = FakeGet([])
    with pytest.raises(RuntimeError, match="empty"):
        pull_options.run(con, fake, "", SECRET, START, END, ["AAPL"])
    with pytest.raises(RuntimeError, match="holdout"):
        pull_options.run(
            con, fake, KEY, SECRET, date(2024, 1, 2), date(2026, 5, 1), ["AAPL"]
        )
    with pytest.raises(RuntimeError, match="start is after end"):
        pull_options.run(con, fake, KEY, SECRET, date(2024, 2, 1), date(2024, 1, 2), ["AAPL"])
    with pytest.raises(RuntimeError, match="membership"):
        pull_options.run(con, fake, KEY, SECRET, START, END, None)
    assert fake.calls == []


FEB_START = date(2025, 2, 3)
FEB_END = date(2025, 2, 28)
WIDE_END = date(2025, 4, 30)
APRIL_CALL = {
    "symbol": "AAPL250417C00170000",
    "expiration_date": "2025-04-17",
    "root_symbol": "AAPL",
    "type": "call",
    "strike_price": "170",
    "size": "100",
}


class WindowGet:
    """Contracts for the April expiry, and bars on 10 February and 10 March."""

    def __init__(self) -> None:
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params})
        if url == CONTRACT_URL:
            rows = [APRIL_CALL] if params["expiration_date"] == "2025-04-17" else []
            return Response({"option_contracts": rows, "next_page_token": None})
        bars = [
            {"t": "2025-02-10T05:00:00Z", "o": 2, "h": 2, "l": 2, "c": 2, "v": 10, "n": 4, "vw": 2},
            {"t": "2025-03-10T04:00:00Z", "o": 3, "h": 3, "l": 3, "c": 3, "v": 11, "n": 5, "vw": 3},
        ]
        return Response({"bars": {"AAPL250417C00170000": bars}, "next_page_token": None})


def _bar_dates(con) -> list:
    return [
        row[0]
        for row in con.execute("SELECT date FROM option_bar ORDER BY date").fetchall()
    ]


def test_a_wider_window_refetches_and_does_not_duplicate_bars() -> None:
    con = _con()
    first = WindowGet()
    assert _run(con, first, ["AAPL"], FEB_START, FEB_END) == 1
    assert _bar_dates(con) == [date(2025, 2, 10)]
    wider = WindowGet()
    assert _run(con, wider, ["AAPL"], FEB_START, WIDE_END) == 2
    assert wider.calls
    assert _bar_dates(con) == [date(2025, 2, 10), date(2025, 3, 10)]
    assert con.execute("SELECT COUNT(*) FROM option_bar").fetchone()[0] == 2
    again = WindowGet()
    assert _run(con, again, ["AAPL"], FEB_START, WIDE_END) == 0
    april = [
        call
        for call in again.calls
        if call["params"].get("expiration_date") == "2025-04-17"
        or "AAPL250417C00170000" in str(call["params"].get("symbols", ""))
    ]
    assert april == []
    assert again.calls
    con.execute(
        "DELETE FROM job_log WHERE args LIKE '%start=2025-02-03 end=2025-02-28'"
    )
    narrowed = WindowGet()
    assert _run(con, narrowed, ["AAPL"], FEB_START, FEB_END) == 1
    assert _bar_dates(con) == [date(2025, 2, 10), date(2025, 3, 10)]


def test_an_old_ok_row_without_a_window_does_not_skip() -> None:
    con = _con()
    con.execute(
        """
        INSERT INTO job_log (job, args, status)
        VALUES ('pull_options', 'underlying=AAPL expiry=2025-04-17', 'ok')
        """
    )
    fake = WindowGet()
    assert _run(con, fake, ["AAPL"], FEB_START, FEB_END) == 1
    assert fake.calls
    assert _bar_dates(con) == [date(2025, 2, 10)]
    args = [
        row[0]
        for row in con.execute(
            "SELECT args FROM job_log WHERE args LIKE '%start=%' ORDER BY args"
        ).fetchall()
    ]
    assert "underlying=AAPL expiry=2025-04-17 start=2025-02-03 end=2025-02-28" in args


def test_command_line_defaults_and_the_s1_choice() -> None:
    assert pull_options.parse_args(["--universe", "s1"]) == (
        date(2024, 1, 2),
        date(2026, 4, 30),
        None,
    )
    assert pull_options.parse_args(
        ["--tickers", "aapl, msft", "--start", "2025-02-03", "--end", "2025-02-28"]
    ) == (date(2025, 2, 3), date(2025, 2, 28), ["AAPL", "MSFT"])
    with pytest.raises(SystemExit):
        pull_options.parse_args([])
    with pytest.raises(SystemExit):
        pull_options.parse_args(["--tickers", "AAPL", "--universe", "s1"])
    with pytest.raises(RuntimeError, match="no tickers"):
        pull_options.parse_args(["--tickers", " , "])


def _no_key(lines: list[str]) -> None:
    text = "\n".join(lines)
    assert KEY not in text
    assert SECRET not in text


def test_progress_lines_match_stored_option_rows(capsys) -> None:
    con = _con()
    fake = FakeGet(_rest(_fixture("alpaca_option_contracts.json") + _fixture("alpaca_option_bars.json")))
    _run(con, fake, ["AAPL"])
    lines = capsys.readouterr().out.splitlines()
    _no_key(lines)
    assert lines[0] == "pull_options planned=5 done=0 to_pull=5"
    unit_lines = [line for line in lines if " UTC pull_options " in line]
    assert len(unit_lines) == 5
    first = unit_lines[0]
    assert "expiry=2025-04-17" in first
    assert "received 8 contracts, 4 bars" in first
    assert "wrote option_contract 8, option_bar 2" in first
    assert con.execute("SELECT COUNT(*) FROM option_contract").fetchone()[0] == 8
    assert con.execute("SELECT COUNT(*) FROM option_bar").fetchone()[0] == 2
    assert sum(1 for line in unit_lines if ": empty," in line) == 4
    assert lines[-1].startswith("pull_options end ok=1 empty=4 error=0")
    assert "wrote option_contract 8, option_bar 2" in lines[-1]


def test_an_extra_malformed_bar_symbol_does_not_fail_the_pair() -> None:
    con = _con()
    bars = _fixture("alpaca_option_bars.json")
    bars[0]["bars"]["ZZZ250417C00170000"] = [{"o": 1}]
    fake = FakeGet(_rest(_fixture("alpaca_option_contracts.json") + bars))
    assert _run(con, fake, ["AAPL"]) == 2
    status = con.execute(
        "SELECT status FROM job_log WHERE args LIKE '%expiry=2025-04-17%'"
    ).fetchone()[0]
    assert status == "ok"
    assert con.execute("SELECT COUNT(*) FROM option_bar").fetchone()[0] == 2


def test_progress_deleted_count_matches_option_rows_removed(capsys) -> None:
    con = _con()
    first = FakeGet(_rest(
        _fixture("alpaca_option_contracts.json") + _fixture("alpaca_option_bars.json")
    ))
    assert _run(con, first, ["AAPL"]) == 2
    capsys.readouterr()
    before_c = {
        row[0] for row in con.execute("SELECT contract FROM option_contract").fetchall()
    }
    before_b = {
        row for row in con.execute("SELECT contract, date FROM option_bar").fetchall()
    }
    con.execute("DELETE FROM job_log")
    put = {
        "symbol": "AAPL250417P00170000",
        "expiration_date": "2025-04-17",
        "root_symbol": "AAPL",
        "type": "put",
        "strike_price": "170",
        "size": "100",
    }
    bar = {
        "bars": {
            "AAPL250417P00170000": [{
                "t": "2025-04-16T04:00:00Z",
                "o": 1, "h": 1, "l": 1, "c": 1, "v": 1, "n": 1, "vw": 1,
            }]
        },
        "next_page_token": None,
    }
    second = FakeGet(_rest([
        {"option_contracts": [put], "next_page_token": None},
        bar,
    ]))
    assert _run(con, second, ["AAPL"]) == 1
    after_c = {
        row[0] for row in con.execute("SELECT contract FROM option_contract").fetchall()
    }
    after_b = {
        row for row in con.execute("SELECT contract, date FROM option_bar").fetchall()
    }
    gone_c = len(before_c - after_c)
    gone_b = len(before_b - after_b)
    lines = capsys.readouterr().out.splitlines()
    unit = [line for line in lines if "expiry=2025-04-17" in line and " UTC " in line][0]
    assert f"deleted option_contract {gone_c}, option_bar {gone_b}" in unit
    assert gone_c == 7
    assert gone_b == 1


def test_progress_error_option_units(capsys) -> None:
    con = _con()
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, ErrorGet(), ["AAPL"])
    lines = capsys.readouterr().out.splitlines()
    _no_key(lines)
    assert lines[0] == "pull_options planned=5 done=0 to_pull=5"
    assert sum(1 for line in lines if ": error," in line and "note " in line) == 5
    assert lines[-1].startswith("pull_options end ok=0 empty=0 error=5")
