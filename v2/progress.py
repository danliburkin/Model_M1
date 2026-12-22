"""Flushed progress lines for download jobs.

Each line is counts, unit names, times and job_log notes. Keys and
response values are not printed. The same events are appended to
data/progress.jsonl. The job clock stamps the finish time.
"""

from __future__ import annotations

import json
from pathlib import Path

from v2 import config


def say(text: str) -> None:
    """Print one line and flush it, so a piped log shows it at once."""
    print(text, flush=True)


def iso_utc(when) -> str:
    """UTC ISO time. A naive clock value is treated as UTC."""
    text = when.isoformat()
    if when.tzinfo is None:
        return text + "Z"
    return text


def write(event: dict) -> None:
    """Append one JSON event and flush it. Earlier lines stay as they are."""
    path = Path(config.PROGRESS_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, separators=(",", ":"), allow_nan=False)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.flush()


def begin(job: str, planned: int, already: int, clock) -> dict:
    """Print planned, done and to-pull counts, then return the running totals."""
    to_pull = planned - already
    started = clock()
    say(f"{job} planned={planned} done={already} to_pull={to_pull}")
    write(
        {
            "job": job,
            "kind": "start",
            "at": iso_utc(started),
            "planned": planned,
            "done": already,
            "to_pull": to_pull,
        }
    )
    return {
        "job": job,
        "to_pull": to_pull,
        "n": 0,
        "started": started,
        "ok": 0,
        "empty": 0,
        "error": 0,
        "received": {},
        "written": {},
        "deleted": {},
        "holdout": 0,
    }


def pulled(
    state: dict,
    finished,
    started,
    args: str,
    status: str,
    received: list,
    written: list,
    deleted: list,
    holdout: int,
    note,
) -> None:
    """Print one pulled unit and add its counts to the job totals."""
    state["n"] += 1
    state[status] = state.get(status, 0) + 1
    _add(state["received"], received)
    _add(state["written"], written)
    _add(state["deleted"], deleted)
    state["holdout"] += holdout
    seconds = round((finished - started).total_seconds(), 1)
    say(_unit_line(state, finished, args, status, received, written, deleted, holdout, note, seconds))
    write(
        {
            "job": state["job"],
            "kind": "unit",
            "at": iso_utc(finished),
            "n": state["n"],
            "to_pull": state["to_pull"],
            "args": args,
            "status": status,
            "received": _pairs(received),
            "written": _pairs(written),
            "deleted": _pairs(deleted),
            "holdout": holdout,
            "seconds": seconds,
            "note": note,
        }
    )


def _unit_line(
    state, finished, args, status, received, written, deleted, holdout, note, seconds
) -> str:
    line = (
        f"{finished.strftime('%H:%M:%S')} UTC {state['job']} "
        f"{state['n']}/{state['to_pull']} {args}: {status}, "
        f"received {_named(received)}; wrote {_tables(written)}"
    )
    if _any(deleted):
        line += "; deleted " + _tables(deleted)
    if holdout:
        line += f"; dropped {holdout} holdout"
    if note:
        line += f"; note {note}"
    return line + f"; {seconds:.1f} s"


def end(state: dict, clock) -> None:
    """Print units by status, the totals and the minutes."""
    finished = clock()
    minutes = (finished - state["started"]).total_seconds() / 60
    say(
        f"{state['job']} end ok={state['ok']} empty={state['empty']} "
        f"error={state['error']}; received {_named_map(state['received'])}; "
        f"wrote {_tables_map(state['written'])}; {minutes:.1f} min"
    )
    write(
        {
            "job": state["job"],
            "kind": "end",
            "at": iso_utc(finished),
            "ok": state["ok"],
            "empty": state["empty"],
            "error": state["error"],
            "received": dict(state["received"]),
            "written": dict(state["written"]),
            "minutes": round(minutes, 1),
        }
    )


def _add(totals: dict, pairs: list) -> None:
    for name, count in pairs:
        totals[name] = totals.get(name, 0) + int(count)


def _any(pairs: list) -> bool:
    return any(int(count) for _name, count in pairs)


def _pairs(pairs: list) -> dict:
    return {name: int(count) for name, count in pairs}


def _named(pairs: list) -> str:
    if not pairs:
        return "0"
    return ", ".join(f"{int(count)} {name}" for name, count in pairs)


def _tables(pairs: list) -> str:
    if not pairs:
        return "0"
    return ", ".join(f"{name} {int(count)}" for name, count in pairs)


def _named_map(totals: dict) -> str:
    if not totals:
        return "0"
    return ", ".join(f"{totals[name]} {name}" for name in totals)


def _tables_map(totals: dict) -> str:
    if not totals:
        return "0"
    return ", ".join(f"{name} {totals[name]}" for name in totals)
