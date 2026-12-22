"""One dashboard row per download job.

Progress events belong to the runner job between job_start and job_exit.
The rate uses the last DOWNLOAD_RATE_MINUTES, or the time since start.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from v2 import config

_PROGRESS = ("start", "unit", "end")


def parse_at(text: str) -> datetime:
    """UTC time from an event. The trailing Z is dropped."""
    if text.endswith("Z"):
        text = text[:-1]
    return datetime.fromisoformat(text)


def blank(name: str) -> dict:
    return {
        "job": name,
        "state": "waiting",
        "units_done": 0,
        "to_pull": None,
        "received": {},
        "written": {},
        "rate_per_hour": None,
        "time_left_hours": None,
        "last_at": None,
        "started": None,
        "unit_times": [],
    }


def step(rows, order, current, stopped, event):
    kind = event.get("kind")
    if kind == "job_start":
        current = event["job"]
        if current not in rows:
            rows[current] = blank(current)
            order.append(current)
        rows[current]["state"] = "running"
        rows[current]["started"] = parse_at(event["at"])
        rows[current]["last_at"] = parse_at(event["at"])
    elif kind == "job_exit" and current is not None:
        row = rows[current]
        row["last_at"] = parse_at(event["at"])
        row["state"] = "done" if int(event.get("code") or 0) == 0 else "failed"
        current = None
    elif kind in _PROGRESS and current is not None:
        _progress(rows[current], event)
    elif kind == "run_stop":
        stopped = True
        if current is not None:
            rows[current]["state"] = "stopped"
            rows[current]["last_at"] = parse_at(event["at"])
            current = None
    return current, stopped


def finish(row: dict, now: datetime, run_stopped: bool) -> dict:
    if row["state"] == "running" and run_stopped:
        row["state"] = "stopped"
    end = now if row["state"] == "running" else row["last_at"]
    rate = _rate(row, end)
    row["rate_per_hour"] = rate
    row["time_left_hours"] = _time_left(row, rate)
    row.pop("unit_times")
    row.pop("started")
    return row


def _progress(row: dict, event: dict) -> None:
    row["last_at"] = parse_at(event["at"])
    kind = event["kind"]
    if kind == "start":
        row["to_pull"] = int(event.get("to_pull") or 0)
        row["units_done"] = 0
    elif kind == "unit":
        row["units_done"] = int(event.get("n") or 0)
        if event.get("to_pull") is not None:
            row["to_pull"] = int(event["to_pull"])
        row["unit_times"].append(row["last_at"])
        _add(row["received"], event.get("received") or {})
        _add(row["written"], event.get("written") or {})
    elif kind == "end":
        if event.get("received"):
            row["received"] = dict(event["received"])
        if event.get("written"):
            row["written"] = dict(event["written"])
        if row["to_pull"] is not None:
            row["units_done"] = row["to_pull"]


def _add(totals: dict, counts: dict) -> None:
    for name, count in counts.items():
        totals[name] = totals.get(name, 0) + int(count)


def _rate(row: dict, end) -> float | None:
    if row["started"] is None or end is None:
        return None
    window = timedelta(minutes=config.DOWNLOAD_RATE_MINUTES)
    start = row["started"]
    if end - start > window:
        start = end - window
    hours = (end - start).total_seconds() / 3600
    if hours <= 0:
        return None
    count = 0
    for when in row["unit_times"]:
        if start <= when <= end:
            count += 1
    return count / hours


def _time_left(row: dict, rate) -> float | None:
    left = None
    if row["to_pull"] is not None:
        left = row["to_pull"] - row["units_done"]
        if left < 0:
            left = 0
    if row["state"] in ("stopped", "failed") and left is not None and left > 0:
        return None
    if row["state"] != "running":
        if row["state"] in ("done", "failed", "stopped") and row["to_pull"] is not None:
            return 0.0
        return None
    if left is None or rate is None or rate <= 0:
        return None
    return left / rate
