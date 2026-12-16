"""Collector flags for a hosted run. Fake clock, fake HTTP, no network."""

import json
import os
import signal
from datetime import date, datetime, timedelta, timezone

import pytest
import requests

from panel.calendar import last_session_before, sessions_after
from panel.collect import main
from panel.db import connect, meta_get, meta_set
from panel.jobs import ensure
from panel.massive import MassiveClient

TODAY = date(2025, 6, 23)


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload
        self.headers = {}
        self.text = ""
        self.ok = 200 <= status < 300

    def json(self):
        return self._payload


def _ms(day: date) -> int:
    moment = datetime(day.year, day.month, day.day, 16, tzinfo=timezone.utc)
    return int(moment.timestamp() * 1000)


def _option(day: date) -> dict:
    return {"t": _ms(day), "o": 1, "h": 1, "l": 1, "c": 1, "v": 4, "vw": 1, "n": 1}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(requests, "get", boom)
    monkeypatch.setattr(requests.sessions.Session, "request", boom)


def _paths(tmp_path, monkeypatch, today=TODAY):
    import panel.collect as collect

    db = tmp_path / "panel.duckdb"
    monkeypatch.setattr(collect, "PANEL_DB", db)
    monkeypatch.setattr(collect, "RESEARCH_DB", tmp_path / "research.duckdb")
    monkeypatch.setattr(collect, "EXPORTS_PIT", tmp_path / "pit")
    monkeypatch.setattr(collect, "DOCS_DIR", tmp_path / "docs")
    monkeypatch.setattr(collect, "MEMBERS_PATH", tmp_path / "members.json")
    holder = {"today": today}
    monkeypatch.setattr(collect, "today_ny", lambda: holder["today"])
    monkeypatch.setenv("POLYGON_API_KEY", "SECRET")
    monkeypatch.setenv("ALPACA_API_KEY_ID", "")
    monkeypatch.setenv("ALPACA_API_SECRET_KEY", "")
    return db, holder


def _prepare(db, today=TODAY):
    con = connect(db)
    meta_set(con, "bar_mode", "massive")
    meta_set(con, "last_refresh_session:a", last_session_before(today).isoformat())
    con.close()
    return db


def _bar_job(con, contract: str, start: date, end: date) -> str:
    return ensure(
        con,
        kind="bars",
        underlying="NVDA",
        expiry=date(2025, 6, 20),
        payload=json.dumps([contract]),
        span_start=start,
        span_end=end,
        source="massive",
    )


def _install_massive(monkeypatch, send):
    import panel.collect as collect

    def factory(api_key, *, on_call=None):
        return MassiveClient(
            api_key,
            on_call=on_call,
            send=send,
            sleep=lambda _seconds: None,
            now=lambda: 0,
        )

    monkeypatch.setattr(collect, "MassiveClient", factory)


def _statuses(db):
    con = connect(db)
    rows = con.execute(
        "SELECT span_start, status, tries FROM pull_job ORDER BY span_start"
    ).fetchall()
    con.close()
    return rows


def _empty_massive(monkeypatch):
    def send(_url, _params, _headers):
        return FakeResponse(200, {"results": []})

    _install_massive(monkeypatch, send)


def test_filtered_cycle_leaves_the_refresh_marker_unset(tmp_path, monkeypatch):
    db, _holder = _paths(tmp_path, monkeypatch)
    con = connect(db)
    meta_set(con, "bar_mode", "massive")
    con.close()
    _empty_massive(monkeypatch)
    code = main(
        [
            "--universe",
            "a",
            "--ticker",
            "NVDA",
            "--expiry",
            "2025-06-20",
            "--once",
            "--pull-only",
        ]
    )
    assert code == 0
    con = connect(db)
    assert meta_get(con, "last_refresh_session:a") is None
    assert meta_get(con, "last_refresh_session") is None
    con.close()


def test_unfiltered_universe_a_sets_the_refresh_marker(tmp_path, monkeypatch):
    db, _holder = _paths(tmp_path, monkeypatch)
    con = connect(db)
    meta_set(con, "bar_mode", "massive")
    con.close()
    _empty_massive(monkeypatch)
    code = main(["--universe", "a", "--once", "--pull-only"])
    assert code == 0
    con = connect(db)
    assert meta_get(con, "last_refresh_session:a") == last_session_before(TODAY).isoformat()
    assert meta_get(con, "last_refresh_session") is None
    con.close()


def test_old_refresh_key_counts_as_due(tmp_path):
    from panel.collect import refresh_due

    con = connect(tmp_path / "panel.duckdb")
    meta_set(con, "last_refresh_session", "2025-06-20")
    assert refresh_due(con, "massive", date(2025, 6, 20), "a") is True
    con.close()


def test_max_minutes_stores_the_job_in_progress_and_stops(tmp_path, monkeypatch):
    import panel.collect as collect

    db, _holder = _paths(tmp_path, monkeypatch)
    _prepare(db)
    con = connect(db)
    _bar_job(con, "O:AAA", date(2025, 1, 2), date(2025, 1, 3))
    _bar_job(con, "O:BBB", date(2025, 2, 3), date(2025, 2, 4))
    con.close()
    state = {"t": 0.0}

    def clock():
        return state["t"]

    def send(url, _params, _headers):
        state["t"] = 10_000
        assert "SECRET" not in url
        return FakeResponse(200, {"results": [_option(date(2025, 1, 2))]})

    monkeypatch.setattr(collect, "_clock", clock)
    _install_massive(monkeypatch, send)
    status = tmp_path / "status.json"
    code = main(
        [
            "--universe",
            "a",
            "--once",
            "--pull-only",
            "--max-minutes",
            "1",
            "--status-file",
            str(status),
        ]
    )
    assert code == 0
    body = json.loads(status.read_text())
    assert body["stop_reason"] == "time_budget"
    assert body["jobs_done"] == 1
    assert body["jobs_left"] == 1
    assert body["calls"] == 1
    rows = _statuses(db)
    assert rows[0][1] == "ok"
    assert rows[1][1] == "todo"


def test_pull_only_skips_the_research_export_and_the_report(tmp_path, monkeypatch):
    db, _holder = _paths(tmp_path, monkeypatch)
    _prepare(db)
    code = main(["--universe", "a", "--once", "--pull-only"])
    assert code == 0
    assert not (tmp_path / "research.duckdb").exists()
    assert not (tmp_path / "docs" / "panel_report.md").exists()
    code = main(["--universe", "a", "--once"])
    assert code == 0
    assert (tmp_path / "research.duckdb").is_file()
    report = (tmp_path / "docs" / "panel_report.md").read_text()
    assert "verdict:" in report


def test_once_refreshes_on_the_massive_cadence_and_works_todo_jobs(tmp_path, monkeypatch):
    import panel.collect as collect

    db, holder = _paths(tmp_path, monkeypatch)
    _prepare(db)
    con = connect(db)
    _bar_job(con, "O:ERR", date(2025, 1, 2), date(2025, 1, 8))
    con.close()
    seen = []
    planned = {"n": 0}

    def send(url, _params, _headers):
        seen.append(url)
        if "O:ERR" in url:
            return FakeResponse(500, {})
        return FakeResponse(200, {"results": []})

    def plan(*_args, **_kwargs):
        planned["n"] += 1
        return []

    _install_massive(monkeypatch, send)
    monkeypatch.setattr(collect, "plan_underlying", plan)
    argv = ["--universe", "a", "--ticker", "NVDA", "--once", "--pull-only"]
    assert main(argv) == 0
    assert main(argv) == 0
    assert planned["n"] == 0
    assert sum("O:ERR" in url for url in seen) == 2
    assert _statuses(db)[0][2] == 2
    window_end = last_session_before(TODAY)
    fifth = sessions_after(window_end, 5)[-1]
    holder["today"] = fifth + timedelta(days=1)
    assert last_session_before(holder["today"]) >= fifth
    assert main(argv) == 0
    assert planned["n"] == 1
    assert sum("O:ERR" in url for url in seen) == 3


def test_keys_in_the_environment_and_a_missing_pit_directory(tmp_path, monkeypatch, capsys):
    import panel.collect as collect

    db, _holder = _paths(tmp_path, monkeypatch)
    _prepare(db)
    monkeypatch.delenv("POLYGON_API_KEY", raising=False)
    monkeypatch.setenv("POLYGON_API_KEY", "SECRET")
    monkeypatch.setenv("ALPACA_API_KEY_ID", "")
    monkeypatch.setenv("ALPACA_API_SECRET_KEY", "")

    def refuse_alpaca(*_args, **_kwargs):
        raise AssertionError("alpaca")

    monkeypatch.setattr(collect, "AlpacaClient", refuse_alpaca)
    assert not (collect.ROOT / ".env").exists()
    code = main(["--universe", "a", "--once", "--pull-only"])
    assert code == 0
    assert "exports/pit absent" in capsys.readouterr().out


def test_sigterm_stores_the_job_and_exits_cleanly(tmp_path, monkeypatch):
    db, _holder = _paths(tmp_path, monkeypatch)
    _prepare(db)
    con = connect(db)
    _bar_job(con, "O:AAA", date(2025, 1, 2), date(2025, 1, 3))
    _bar_job(con, "O:BBB", date(2025, 2, 3), date(2025, 2, 4))
    con.close()

    def send(url, _params, _headers):
        os.kill(os.getpid(), signal.SIGTERM)
        return FakeResponse(200, {"results": [_option(date(2025, 1, 2))]})

    _install_massive(monkeypatch, send)
    status = tmp_path / "status.json"
    code = main(
        ["--universe", "a", "--once", "--pull-only", "--status-file", str(status)]
    )
    assert code == 0
    body = json.loads(status.read_text())
    assert body["stop_reason"] == "signal"
    assert body["jobs_done"] == 1
    rows = _statuses(db)
    assert rows[0][1] == "ok"
    assert rows[1][1] == "todo"


def test_report_only_writes_the_files_without_http(tmp_path, monkeypatch):
    import panel.collect as collect

    _paths(tmp_path, monkeypatch)
    monkeypatch.delenv("POLYGON_API_KEY", raising=False)

    def refuse(*_args, **_kwargs):
        raise AssertionError("client")

    monkeypatch.setattr(collect, "MassiveClient", refuse)
    monkeypatch.setattr(collect, "AlpacaClient", refuse)
    code = main(["--universe", "a", "--report-only"])
    assert code == 0
    assert (tmp_path / "research.duckdb").is_file()
    report = (tmp_path / "docs" / "panel_report.md").read_text()
    assert "verdict:" in report
