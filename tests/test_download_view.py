"""Dashboard rows come from progress events, with no database."""

from datetime import datetime
from pathlib import Path

from v2 import download_view

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "progress.jsonl"
NOW = datetime(2026, 4, 30, 12, 20, 0)


def _events() -> list[dict]:
    return download_view.read_events(FIXTURE)


def _start_of(run_id: str) -> int:
    for run in download_view.list_runs(_events()):
        if run["run_id"] == run_id:
            return run["start"]
    raise AssertionError(run_id)


def _rows(run_id: str, now: datetime = NOW) -> list[dict]:
    events = download_view.events_for_run(_events(), _start_of(run_id))
    return download_view.job_rows(events, now)


def _by_job(rows: list[dict]) -> dict[str, dict]:
    return {row["job"]: row for row in rows}


def test_list_runs_keeps_done_stopped_and_in_progress() -> None:
    runs = download_view.list_runs(_events())
    assert [run["run_id"] for run in runs] == [
        "20260430T100000Z",
        "20260430T113000Z",
        "20260430T120000Z",
    ]
    assert [run["status"] for run in runs] == ["failed", "stopped", "running"]
    assert [run["start"] for run in runs] == [0, 25, 30]


def test_each_job_state_on_the_fixture() -> None:
    done = _by_job(_rows("20260430T100000Z"))
    assert done["pull_stocks"]["state"] == "done"
    assert done["pull_rates"]["state"] == "failed"
    assert done["pull_options"]["state"] == "done"
    stopped = _by_job(_rows("20260430T113000Z"))
    assert stopped["pull_stocks"]["state"] == "stopped"
    assert stopped["pull_rates"]["state"] == "waiting"
    live = _by_job(_rows("20260430T120000Z"))
    assert live["pull_stocks"]["state"] == "done"
    assert live["pull_sec filings"]["state"] == "running"
    assert live["pull_rates"]["state"] == "waiting"


def test_units_received_and_written_follow_the_progress_events() -> None:
    stocks = _by_job(_rows("20260430T100000Z"))["pull_stocks"]
    assert stocks["units_done"] == 2
    assert stocks["to_pull"] == 2
    assert stocks["received"] == {"bars": 10}
    assert stocks["written"] == {"alpaca_stock_bar": 10}
    live = _by_job(_rows("20260430T120000Z"))["pull_sec filings"]
    assert live["units_done"] == 3
    assert live["to_pull"] == 10
    assert live["received"] == {"filings": 6}
    assert live["written"] == {"sec_filing": 6}


def test_rate_uses_the_job_window_and_time_left_divides_units() -> None:
    stocks = _by_job(_rows("20260430T100000Z"))["pull_stocks"]
    assert stocks["rate_per_hour"] == 6.0
    assert stocks["time_left_hours"] == 0.0
    options = _by_job(_rows("20260430T100000Z"))["pull_options"]
    assert options["rate_per_hour"] == 14.0
    live = _by_job(_rows("20260430T120000Z"))["pull_sec filings"]
    assert live["rate_per_hour"] == 10.0
    assert live["time_left_hours"] == 0.7


def test_stale_warning_when_the_running_job_is_quiet() -> None:
    rows = _rows("20260430T120000Z")
    warning = download_view.stale_warning(rows, NOW)
    assert warning == "pull_sec filings has written no line for 10 minutes"
    quiet = datetime(2026, 4, 30, 12, 14, 0)
    assert download_view.stale_warning(_rows("20260430T120000Z", quiet), quiet) is None
    finished = _rows("20260430T100000Z")
    assert download_view.stale_warning(finished, NOW) is None


def test_empty_and_error_units_keep_their_notes() -> None:
    events = download_view.events_for_run(_events(), _start_of("20260430T100000Z"))
    rows = download_view.problem_units(events)
    assert rows == [
        {
            "job": "pull_stocks",
            "at": "2026-04-30T10:20:00Z",
            "args": "ticker=MSFT",
            "status": "empty",
            "note": None,
        },
        {
            "job": "pull_rates",
            "at": "2026-04-30T10:25:00Z",
            "args": "year=2024",
            "status": "error",
            "note": "HTTP 500",
        },
    ]


def test_a_run_still_in_progress_has_no_end_event() -> None:
    events = download_view.events_for_run(_events(), _start_of("20260430T120000Z"))
    kinds = [event["kind"] for event in events]
    assert kinds[0] == "run_start"
    assert "run_end" not in kinds
    assert "run_stop" not in kinds
    live = download_view.list_runs(_events())[-1]
    assert live["status"] == "running"
    assert live["ended"] is None


def test_a_cut_last_line_is_skipped(tmp_path) -> None:
    path = tmp_path / "progress.jsonl"
    path.write_text(FIXTURE.read_text(encoding="utf-8") + '{"job":"pull_sec"', encoding="utf-8")
    events = download_view.read_events(path)
    assert events[-1]["kind"] == "unit"
    assert events[-1]["n"] == 3


def test_two_runs_with_one_run_id_keep_their_own_events(tmp_path) -> None:
    path = tmp_path / "progress.jsonl"
    path.write_text(
        "\n".join(
            [
                '{"job":"downloads","kind":"run_start","at":"2026-04-30T10:00:00Z","run_id":"SAME","jobs":["pull_stocks"]}',
                '{"job":"pull_stocks","kind":"job_start","at":"2026-04-30T10:00:00Z","module":"v2.pull_stocks","args":[]}',
                '{"job":"downloads","kind":"run_stop","at":"2026-04-30T10:01:00Z"}',
                '{"job":"downloads","kind":"run_start","at":"2026-04-30T10:00:00Z","run_id":"SAME","jobs":["pull_rates"]}',
                '{"job":"pull_rates","kind":"job_start","at":"2026-04-30T10:00:00Z","module":"v2.pull_rates","args":[]}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    events = download_view.read_events(path)
    runs = download_view.list_runs(events)
    assert [run["run_id"] for run in runs] == ["SAME", "SAME"]
    first = download_view.events_for_run(events, runs[0]["start"])
    second = download_view.events_for_run(events, runs[1]["start"])
    assert [event["kind"] for event in first] == ["run_start", "job_start", "run_stop"]
    assert first[1]["job"] == "pull_stocks"
    assert [event["kind"] for event in second] == ["run_start", "job_start"]
    assert second[1]["job"] == "pull_rates"


def test_a_stopped_job_with_units_left_has_no_time_left() -> None:
    stopped = _by_job(_rows("20260430T113000Z"))["pull_stocks"]
    assert stopped["state"] == "stopped"
    assert stopped["units_done"] == 1
    assert stopped["to_pull"] == 4
    assert stopped["time_left_hours"] is None


def test_dashboard_modules_do_not_import_duckdb() -> None:
    root = Path(__file__).resolve().parents[1]
    for relative in ("app/downloads.py", "v2/download_view.py"):
        text = (root / relative).read_text(encoding="utf-8")
        assert "duckdb" not in text
        assert "import db" not in text
        assert "from v2 import db" not in text
    jobs = (root / "v2" / "download_jobs.py").read_text(encoding="utf-8")
    assert "duckdb" not in jobs
