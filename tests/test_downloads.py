"""The download runner records each job and keeps going after a failure."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from v2 import config, db, downloads, http, pull_options, pull_rates

KEY = "alpaca-key-123456"
SECRET = "alpaca-secret-123456"
OPTION_START = date(2025, 4, 1)
OPTION_END = date(2025, 4, 30)


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 12, 20, 5)

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)


def _events() -> list[dict]:
    path = Path(config.PROGRESS_PATH)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_download_jobs_match_the_runbook_order() -> None:
    names = [name for name, _module, _args in config.DOWNLOAD_JOBS]
    assert names == [
        "pull_stocks",
        "pull_rates",
        "pull_options",
        "pull_tiingo",
        "pull_sec filings",
        "pull_sec documents",
        "pull_sec facts",
        "checks gaps",
        "checks sec",
        "checks reused",
    ]
    stocks = config.DOWNLOAD_JOBS[0]
    assert stocks[1] == "v2.pull_stocks"
    assert stocks[2] == (
        "--universe",
        "s1",
        "--start",
        "2023-01-01",
        "--end",
        "2026-04-30",
    )
    rates = config.DOWNLOAD_JOBS[1]
    assert rates[2] == ("--years", "2023", "2024", "2025", "2026")


def test_runner_records_exit_codes_and_continues_after_a_failure(capsys) -> None:
    jobs = (
        ("job_a", "v2.job_a", ()),
        ("job_b", "v2.job_b", ("--flag",)),
        ("job_c", "v2.job_c", ()),
    )
    codes = {"v2.job_a": 0, "v2.job_b": 1, "v2.job_c": 0}
    ran = []

    def start_job(module, args):
        ran.append((module, args))
        return codes[module]

    code = downloads.run(jobs=jobs, clock=Clock(), start_job=start_job)
    assert ran == [
        ("v2.job_a", ()),
        ("v2.job_b", ("--flag",)),
        ("v2.job_c", ()),
    ]
    assert code != 0
    events = _events()
    assert events[0]["kind"] == "run_start"
    assert events[0]["run_id"] == "20260430T122005Z"
    assert events[0]["jobs"] == ["job_a", "job_b", "job_c"]
    exits = [event for event in events if event["kind"] == "job_exit"]
    assert [event["code"] for event in exits] == [0, 1, 0]
    assert [event["job"] for event in exits] == ["job_a", "job_b", "job_c"]
    assert events[-1]["kind"] == "run_end"
    assert events[-1]["failed"] == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "=== 12:20:05 UTC start job_a"
    assert "=== 12:20:05 UTC exit 1" in lines
    assert lines[-1] == "=== 12:20:05 UTC exit 0"


def test_ctrl_c_writes_run_stop_and_does_not_start_the_next_job() -> None:
    jobs = (
        ("job_a", "v2.job_a", ()),
        ("job_b", "v2.job_b", ()),
    )
    ran = []

    def start_job(module, args):
        ran.append(module)
        raise KeyboardInterrupt

    code = downloads.run(jobs=jobs, clock=Clock(), start_job=start_job)
    assert code == 130
    assert ran == ["v2.job_a"]
    kinds = [event["kind"] for event in _events()]
    assert kinds == ["run_start", "job_start", "run_stop"]


def test_run_module_passes_output_through(monkeypatch) -> None:
    seen = {}

    class Result:
        returncode = 0

    def fake_run(command, check=False):
        seen["command"] = command
        seen["check"] = check
        return Result()

    monkeypatch.setattr(downloads.subprocess, "run", fake_run)
    assert downloads.run_module("v2.pull_rates", ("--years", "2024")) == 0
    assert seen["command"][1:] == ["-m", "v2.pull_rates", "--years", "2024"]
    assert seen["check"] is False


def test_progress_json_has_no_fixture_key() -> None:
    from tests.test_pull_options import FakeGet, _con, _fixture, _rest

    http._last_call.clear()
    con = _con()
    fake = FakeGet(
        _rest(_fixture("alpaca_option_contracts.json") + _fixture("alpaca_option_bars.json"))
    )
    clock = Clock()
    pull_options.run(
        con,
        fake,
        KEY,
        SECRET,
        OPTION_START,
        OPTION_END,
        ["AAPL"],
        clock=clock,
        sleep=clock.sleep,
    )
    text = Path(config.PROGRESS_PATH).read_text(encoding="utf-8")
    assert KEY not in text
    assert SECRET not in text
    kinds = [event["kind"] for event in _events()]
    assert kinds[0] == "start"
    assert kinds[-1] == "end"
    assert "unit" in kinds


def test_rates_fixture_json_matches_printed_progress(capsys) -> None:
    from tests.test_pull_rates import FakeGet, _fixture

    http._last_call.clear()
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    clock = Clock()
    pull_rates.run(
        con,
        FakeGet([_fixture("treasury_2024.csv")]),
        [2024],
        clock=clock,
        sleep=clock.sleep,
    )
    lines = capsys.readouterr().out.splitlines()
    events = _events()
    assert [event["kind"] for event in events] == ["start", "unit", "end"]
    start = events[0]
    assert lines[0] == (
        f"{start['job']} planned={start['planned']} done={start['done']} "
        f"to_pull={start['to_pull']}"
    )
    unit = events[1]
    printed = lines[1]
    assert f"{unit['n']}/{unit['to_pull']}" in printed
    assert unit["args"] in printed
    assert f": {unit['status']}," in printed
    assert f"received {unit['received']['rows']} rows" in printed
    assert f"wrote treasury_curve {unit['written']['treasury_curve']}" in printed
    end = events[2]
    assert lines[-1].startswith(
        f"{end['job']} end ok={end['ok']} empty={end['empty']} error={end['error']}"
    )
    assert f"wrote treasury_curve {end['written']['treasury_curve']}" in lines[-1]
