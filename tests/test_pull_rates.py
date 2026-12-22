"""Treasury yields from a fixture CSV: store, pace, resume, replace."""

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from v2 import config, db, http, pull_rates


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
    def __init__(self, text: str, status_code: int = 200) -> None:
        self.status_code = status_code
        self.text = text


class FakeGet:
    def __init__(self, pages: list, clock: Clock | None = None) -> None:
        self.pages = list(pages)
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
        if not self.pages:
            raise AssertionError("unexpected Treasury request")
        return Response(self.pages.pop(0))


class Boom:
    def __call__(self, url, params=None, headers=None, timeout=None):
        raise AssertionError("a finished year was requested again")


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def _fixture(name: str) -> str:
    path = Path(__file__).parent / "fixtures" / name
    return path.read_text(encoding="utf-8")


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _run(con, get, years, clock=None):
    if clock is None:
        clock = Clock()
    return pull_rates.run(con, get, years, clock=clock, sleep=clock.sleep)


def _curve(con):
    return con.execute(
        "SELECT date, bill_3m FROM treasury_curve ORDER BY date"
    ).fetchall()


def test_fixture_is_stored_as_published_percent() -> None:
    con = _con()
    text = _fixture("treasury_2024.csv")
    clock = Clock()
    fake = FakeGet([text], clock)
    written = _run(con, fake, [2024], clock)
    assert written == 2
    assert len(fake.calls) == 1
    assert fake.calls[0]["url"] == config.TREASURY_URL.format(year=2024)
    assert fake.calls[0]["params"] == {}
    assert fake.calls[0]["headers"] == {}
    assert fake.calls[0]["timeout"] == config.HTTP_TIMEOUT_S
    assert _curve(con) == [
        (date(2024, 1, 2), 5.40),
        (date(2024, 1, 3), 5.45),
    ]
    logged = con.execute(
        "SELECT job, args, rows_written, status, note FROM job_log"
    ).fetchone()
    assert logged == ("pull_rates", "year=2024", 2, "ok", None)
    http_row = con.execute(
        "SELECT source, url_without_key, status, n_items FROM http_log"
    ).fetchone()
    assert http_row == ("treasury", config.TREASURY_URL.format(year=2024), 200, 1)


def test_pacing_uses_the_pace_constant(monkeypatch) -> None:
    monkeypatch.setattr(config, "TREASURY_PACE_S", 17)
    con = _con()
    clock = Clock()
    later = "Date,3 Mo\n06/02/2025,4.30\n"
    fake = FakeGet([_fixture("treasury_2024.csv"), later], clock)
    written = _run(con, fake, [2024, 2025], clock)
    assert written == 3
    assert clock.slept == [17]
    assert fake.calls[1]["at"] == datetime(2026, 4, 30, 12, 0, 17)
    assert [row[0].year for row in _curve(con)] == [2024, 2024, 2025]


def test_an_ok_year_is_not_requested_again() -> None:
    con = _con()
    text = _fixture("treasury_2024.csv")
    _run(con, FakeGet([text, "Date,3 Mo\n01/02/2025,4.10\n"]), [2024, 2025])
    written = _run(con, Boom(), [2024, 2025])
    assert written == 0
    assert len(_curve(con)) == 3


def test_a_refetch_replaces_the_year_and_a_bad_file_does_not() -> None:
    con = _con()
    _run(con, FakeGet([_fixture("treasury_2024.csv")]), [2024])
    con.execute("DELETE FROM job_log")
    replacement = "Date,3 Mo\n01/04/2024,5.10\n"
    written = _run(con, FakeGet([replacement]), [2024])
    assert written == 1
    assert _curve(con) == [(date(2024, 1, 4), 5.10)]
    con.execute("DELETE FROM job_log")
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, FakeGet(["Date,1 Mo\n01/02/2024,5.40\n"]), [2024])
    assert _curve(con) == [(date(2024, 1, 4), 5.10)]
    status, rows, note = con.execute(
        "SELECT status, rows_written, note FROM job_log ORDER BY started_at"
    ).fetchall()[-1]
    assert (status, rows) == ("error", 0)
    assert "format differs" in note


def test_http_error_logs_the_year_and_writes_no_row() -> None:
    con = _con()

    class ErrorGet:
        def __init__(self) -> None:
            self.calls = 0

        def __call__(self, url, params=None, headers=None, timeout=None):
            self.calls += 1
            return Response("down", status_code=500)

    error_get = ErrorGet()
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, error_get, [2024])
    assert error_get.calls == config.HTTP_MAX_TRIES
    assert _curve(con) == []
    logged = con.execute("SELECT args, status, rows_written FROM job_log").fetchone()
    assert logged == ("year=2024", "error", 0)


def test_a_header_with_no_rows_is_empty_and_requested_again() -> None:
    con = _con()
    empty = FakeGet(["Date,3 Mo\n"])
    assert _run(con, empty, [2024]) == 0
    logged = con.execute("SELECT status, rows_written FROM job_log").fetchone()
    assert logged == ("empty", 0)
    again = FakeGet([_fixture("treasury_2024.csv")])
    assert _run(con, again, [2024]) == 2
    assert len(again.calls) == 1


def test_holdout_rate_is_not_stored_and_the_last_included_day_is() -> None:
    con = _con()
    text = "Date,3 Mo\n04/30/2026,4.20\n05/04/2026,4.21\n"
    written = _run(con, FakeGet([text]), [2026])
    assert written == 1
    assert _curve(con) == [(date(2026, 4, 30), 4.20)]


def test_a_bad_holdout_cell_does_not_stop_the_year() -> None:
    con = _con()
    text = "Date,3 Mo\n04/30/2026,4.20\n05/04/2026,N/A\n"
    written = _run(con, FakeGet([text]), [2026])
    assert written == 1
    assert _curve(con) == [(date(2026, 4, 30), 4.20)]
    logged = con.execute("SELECT status, rows_written, note FROM job_log").fetchone()
    assert logged == ("ok", 1, None)


def test_a_year_outside_the_window_or_a_repeat_raises_before_a_request() -> None:
    con = _con()
    fake = FakeGet([_fixture("treasury_2024.csv")])
    with pytest.raises(RuntimeError, match="outside"):
        _run(con, fake, [2022])
    with pytest.raises(RuntimeError, match="twice"):
        pull_rates.parse_args(["--years", "2024", "2024"])
    assert fake.calls == []
    assert pull_rates.parse_args(["--years", "2024", "2025"]) == [2024, 2025]


def test_progress_lines_match_stored_rate_rows(capsys) -> None:
    con = _con()
    _run(con, FakeGet([_fixture("treasury_2024.csv")]), [2024])
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "pull_rates planned=1 done=0 to_pull=1"
    assert "year=2024" in lines[1]
    assert "received 2 rows" in lines[1]
    assert "wrote treasury_curve 2" in lines[1]
    assert con.execute("SELECT COUNT(*) FROM treasury_curve").fetchone()[0] == 2
    assert lines[-1].startswith("pull_rates end ok=1 empty=0 error=0")
    assert "wrote treasury_curve 2" in lines[-1]


def test_progress_deleted_count_matches_rate_rows_removed(capsys) -> None:
    con = _con()
    _run(con, FakeGet([_fixture("treasury_2024.csv")]), [2024])
    capsys.readouterr()
    before = {row[0] for row in con.execute("SELECT date FROM treasury_curve").fetchall()}
    con.execute("DELETE FROM job_log")
    _run(con, FakeGet(["Date,3 Mo\n01/04/2024,5.10\n"]), [2024])
    after = {row[0] for row in con.execute("SELECT date FROM treasury_curve").fetchall()}
    gone = len(before - after)
    lines = capsys.readouterr().out.splitlines()
    unit = [line for line in lines if " UTC pull_rates " in line][0]
    assert f"deleted treasury_curve {gone}" in unit
    assert gone == 2


def test_progress_empty_error_and_holdout_rate_units(capsys) -> None:
    con = _con()
    _run(con, FakeGet(["Date,3 Mo\n"]), [2024])
    empty_lines = capsys.readouterr().out.splitlines()
    assert ": empty," in empty_lines[1]
    assert empty_lines[-1].startswith("pull_rates end ok=0 empty=1 error=0")

    class ErrorGet:
        def __call__(self, url, params=None, headers=None, timeout=None):
            return Response("down", status_code=500)

    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, ErrorGet(), [2025])
    error_lines = capsys.readouterr().out.splitlines()
    assert ": error," in error_lines[1]
    assert "note " in error_lines[1]
    assert error_lines[-1].startswith("pull_rates end ok=0 empty=0 error=1")
    holdout = _con()
    _run(holdout, FakeGet(["Date,3 Mo\n04/30/2026,4.20\n05/04/2026,4.21\n"]), [2026])
    holdout_lines = capsys.readouterr().out.splitlines()
    assert "received 2 rows" in holdout_lines[1]
    assert "wrote treasury_curve 1" in holdout_lines[1]
    assert "dropped 1 holdout" in holdout_lines[1]
