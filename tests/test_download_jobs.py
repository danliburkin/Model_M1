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
    events = download_view.events_for_run(
        download_view.read_events(FIXTURE), "20260430T100000Z"
    )
    rows = download_view.job_rows(events, datetime(2026, 4, 30, 12, 20, 0))
    stocks = rows[0]
    assert stocks["job"] == "pull_stocks"
    assert stocks["state"] == "done"
    assert stocks["rate_per_hour"] == 6.0
    assert "unit_times" not in stocks
    assert "started" not in stocks
