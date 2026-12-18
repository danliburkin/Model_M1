"""cik_map is replaced from the SEC file, and tickers with a gap are printed."""

from datetime import date, datetime, timedelta

import pytest

from v2 import ciks, config, db, http

HEADER = "ticker,valid_from,valid_to,cik,company,note\n"
AGENT = "Example Research research@example.com"
MANUAL = (
    "AAPL,2018-01-01,2018-12-31,111111,Apple Manual,overlap\n"
    "PART,2012-05-18,2022-06-08,1326801,Partial Inc.,ends before a later member day\n"
)


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 15, 0, 0)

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
        self.calls.append(
            {"url": url, "params": params, "headers": headers, "timeout": timeout}
        )
        return Response(self.payloads.pop(0))


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def _sec(*tickers: tuple[str, int, str]) -> dict:
    payload = {}
    for index, (ticker, cik, company) in enumerate(tickers):
        payload[str(index)] = {"cik_str": cik, "ticker": ticker, "title": company}
    return payload


def _manual(tmp_path, body: str):
    path = tmp_path / "cik_manual.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def _members() -> list[tuple[date, str]]:
    return [
        (date(2016, 1, 4), "AAPL"),
        (date(2018, 6, 1), "AAPL"),
        (date(2020, 1, 2), "AAPL"),
        (date(2020, 1, 2), "MSFT"),
        (date(2018, 6, 1), "PART"),
        (date(2024, 1, 2), "PART"),
        (date(2019, 1, 2), "CELG"),
    ]


def _covering(con, ticker: str, day: date):
    return con.execute(
        """
        SELECT cik, origin
        FROM cik_map
        WHERE ticker = ?
          AND valid_from <= ?
          AND (valid_to IS NULL OR valid_to >= ?)
        """,
        [ticker, day, day],
    ).fetchall()


def test_manual_overrides_and_unmapped_tickers_are_listed(tmp_path, capsys) -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        _members(),
    )
    path = _manual(tmp_path, MANUAL)
    clock = Clock()
    payload = _sec(
        ("AAPL", 320193, "Apple Inc."),
        ("MSFT", 789019, "Microsoft Corporation"),
    )
    get = FakeGet([payload])
    missing = ciks.run(
        con, get, AGENT, manual_path=path, clock=clock, sleep=clock.sleep
    )
    printed = capsys.readouterr().out.splitlines()
    assert missing == ["CELG", "PART"]
    assert printed == ["CELG", "PART"]
    assert _covering(con, "AAPL", date(2018, 6, 1)) == [(111111, "manual")]
    assert _covering(con, "AAPL", date(2016, 1, 4)) == [(320193, "sec_tickers")]
    assert _covering(con, "AAPL", date(2020, 1, 2)) == [(320193, "sec_tickers")]
    assert _covering(con, "MSFT", date(2020, 1, 2)) == [(789019, "sec_tickers")]
    assert _covering(con, "PART", date(2018, 6, 1)) == [(1326801, "manual")]
    assert _covering(con, "PART", date(2024, 1, 2)) == []
    assert _covering(con, "CELG", date(2019, 1, 2)) == []
    assert get.calls[0]["url"] == ciks.tickers_url()
    assert get.calls[0]["headers"] == {"User-Agent": AGENT}
    assert get.calls[0]["timeout"] == config.HTTP_TIMEOUT_S
    logged = con.execute(
        "SELECT source, url_without_key, status FROM http_log"
    ).fetchone()
    assert logged == ("sec", ciks.tickers_url(), 200)
    assert AGENT not in logged[1]
    job = con.execute(
        """
        SELECT job, args, rows_written, status, note
        FROM job_log
        WHERE job = 'ciks'
        """
    ).fetchone()
    stored = con.execute("SELECT COUNT(*) FROM cik_map").fetchone()[0]
    assert job == ("ciks", f"manual={path.name}", stored, "ok", None)
    assert stored == 5


def test_rerun_drops_a_ticker_the_sec_file_no_longer_lists(tmp_path) -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [(date(2020, 1, 2), "AAPL"), (date(2020, 1, 2), "MSFT")],
    )
    path = _manual(tmp_path, "")
    clock = Clock()
    first = _sec(("AAPL", 320193, "Apple Inc."), ("MSFT", 789019, "Microsoft Corporation"))
    second = _sec(("AAPL", 111111, "Apple Manual"))
    get = FakeGet([first, second])
    ciks.run(con, get, AGENT, manual_path=path, clock=clock, sleep=clock.sleep)
    ciks.run(con, get, AGENT, manual_path=path, clock=clock, sleep=clock.sleep)
    tickers = con.execute("SELECT ticker, cik, origin FROM cik_map ORDER BY ticker").fetchall()
    assert tickers == [("AAPL", 111111, "sec_tickers")]
    logs = con.execute(
        "SELECT status, rows_written FROM job_log WHERE job = 'ciks' ORDER BY rowid"
    ).fetchall()
    assert logs == [("ok", 2), ("ok", 1)]


def test_a_failed_run_leaves_the_map(tmp_path) -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute(
        """
        INSERT INTO member_day (date, ticker) VALUES (?, ?)
        """,
        [date(2020, 1, 2), "AAPL"],
    )
    path = _manual(tmp_path, "")
    clock = Clock()
    get = FakeGet([_sec(("AAPL", 320193, "Apple Inc.")), _sec(("AAPL", 1, "Nope"))])
    ciks.run(con, get, AGENT, manual_path=path, clock=clock, sleep=clock.sleep)
    path.write_text("ticker,cik\nAAPL,9\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="valid_from"):
        ciks.run(con, get, AGENT, manual_path=path, clock=clock, sleep=clock.sleep)
    left = con.execute("SELECT cik, origin FROM cik_map").fetchall()
    assert left == [(320193, "sec_tickers")]
    status = con.execute(
        "SELECT status, rows_written FROM job_log WHERE job = 'ciks' ORDER BY rowid"
    ).fetchall()
    assert status == [("ok", 1), ("error", 0)]


def test_empty_membership_does_not_fetch_or_delete(tmp_path) -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, cik, company, origin)
        VALUES ('AAPL', ?, 320193, 'Apple Inc.', 'sec_tickers')
        """,
        [config.MEMBER_START],
    )
    get = FakeGet([_sec(("AAPL", 1, "Nope"))])
    with pytest.raises(RuntimeError, match="members"):
        ciks.run(
            con,
            get,
            AGENT,
            manual_path=_manual(tmp_path, ""),
            clock=Clock(),
            sleep=Clock().sleep,
        )
    assert get.calls == []
    assert con.execute("SELECT COUNT(*) FROM cik_map").fetchone()[0] == 1


def test_empty_user_agent_does_not_fetch(tmp_path) -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [date(2020, 1, 2), "AAPL"],
    )
    get = FakeGet([_sec(("AAPL", 1, "Nope"))])
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT"):
        ciks.run(con, get, "  ", manual_path=_manual(tmp_path, ""), clock=Clock())
    assert get.calls == []
