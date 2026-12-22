"""Turn download progress events into dashboard rows.

The page reads data/progress.jsonl and draws these rows. No database.
A run is the lines from run_start through run_end or run_stop.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from v2 import config, download_jobs

parse_at = download_jobs.parse_at


def read_events(path: Path) -> list[dict]:
    """Read JSON lines. A missing file is empty. A cut last line is skipped."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    events = []
    last = len(lines) - 1
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            if index != last:
                raise
    return events


def list_runs(events: list[dict]) -> list[dict]:
    """Each run_start opens a run. The latest run is last.

    `start` is the index of that run_start in `events`, so two runs that
    share a run_id stay apart.
    """
    runs = []
    current = None
    for index, event in enumerate(events):
        kind = event.get("kind")
        if kind == "run_start":
            if current is not None:
                current["status"] = "stopped"
                current["ended"] = event["at"]
            current = {
                "run_id": event["run_id"],
                "start": index,
                "started": event["at"],
                "jobs": list(event.get("jobs") or []),
                "ended": None,
                "status": "running",
                "failed": 0,
            }
            runs.append(current)
        elif current is None:
            continue
        elif kind == "run_end":
            current["ended"] = event["at"]
            current["failed"] = int(event.get("failed") or 0)
            current["status"] = "failed" if current["failed"] else "done"
            current = None
        elif kind == "run_stop":
            current["ended"] = event["at"]
            current["status"] = "stopped"
            current = None
    return runs


def events_for_run(events: list[dict], start: int) -> list[dict]:
    """Lines of one run, from the run_start at this events index."""
    if start < 0 or start >= len(events):
        return []
    if events[start].get("kind") != "run_start":
        return []
    chosen = [events[start]]
    for event in events[start + 1 :]:
        kind = event.get("kind")
        if kind == "run_start":
            break
        chosen.append(event)
        if kind in ("run_end", "run_stop"):
            break
    return chosen


def job_rows(run_events: list[dict], now: datetime) -> list[dict]:
    """One row per job in run order."""
    jobs = []
    if run_events and run_events[0].get("kind") == "run_start":
        jobs = list(run_events[0].get("jobs") or [])
    rows = {name: download_jobs.blank(name) for name in jobs}
    order = list(jobs)
    current = None
    stopped = False
    for event in run_events:
        current, stopped = download_jobs.step(rows, order, current, stopped, event)
    return [download_jobs.finish(rows[name], now, stopped) for name in order]


def problem_units(run_events: list[dict]) -> list[dict]:
    """Empty and error units of this run, with their notes."""
    found = []
    current = None
    for event in run_events:
        kind = event.get("kind")
        if kind == "job_start":
            current = event["job"]
        elif kind in ("job_exit", "run_stop"):
            current = None
        elif kind == "unit" and event.get("status") in ("empty", "error"):
            found.append(
                {
                    "job": current or event.get("job"),
                    "at": event["at"],
                    "args": event.get("args"),
                    "status": event["status"],
                    "note": event.get("note"),
                }
            )
    return found


def stale_warning(rows: list[dict], now: datetime) -> str | None:
    """Warn when the running job has written no line for the stale window."""
    limit = timedelta(minutes=config.DOWNLOAD_STALE_MINUTES)
    for row in rows:
        if row["state"] != "running" or row["last_at"] is None:
            continue
        if now - row["last_at"] >= limit:
            return (
                f"{row['job']} has written no line for "
                f"{config.DOWNLOAD_STALE_MINUTES} minutes"
            )
    return None
