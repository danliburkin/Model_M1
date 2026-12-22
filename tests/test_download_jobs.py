"""Job rows keep waiting, running, done, failed and stopped states."""

from datetime import datetime
from pathlib import Path

from v2 import download_jobs, download_view

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "progress.jsonl"


def test_blank_row_starts_waiting() -> None:
    row = download_jobs.blank("pull_stocks")
    assert row["state"] == "waiting"
    assert row["to_pull"] is None
    assert row["units_done"] == 0


def test_finish_sets_the_rate_on_a_done_job() -> None:
    events = download_view.read_events(FIXTURE)
    start = download_view.list_runs(events)[0]["start"]
    events = download_view.events_for_run(events, start)
    rows = download_view.job_rows(events, datetime(2026, 4, 30, 12, 20, 0))
    stocks = rows[0]
    assert stocks["job"] == "pull_stocks"
    assert stocks["state"] == "done"
    assert stocks["rate_per_hour"] == 6.0
    assert "unit_times" not in stocks
    assert "started" not in stocks


def test_a_failed_job_with_units_left_has_no_time_left() -> None:
    row = download_jobs.blank("pull_options")
    row["state"] = "failed"
    row["to_pull"] = 8
    row["units_done"] = 3
    row["started"] = datetime(2026, 4, 30, 10, 30, 0)
    row["last_at"] = datetime(2026, 4, 30, 10, 45, 0)
    row["unit_times"] = [
        datetime(2026, 4, 30, 10, 35, 0),
        datetime(2026, 4, 30, 10, 40, 0),
        datetime(2026, 4, 30, 10, 45, 0),
    ]
    finished = download_jobs.finish(row, datetime(2026, 4, 30, 12, 20, 0), False)
    assert finished["time_left_hours"] is None
