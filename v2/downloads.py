"""Run the Stage 3 download jobs in order and record the run.

Each job is a subprocess. A failed job does not stop the next one.
Events go to data/progress.jsonl. A run is the lines between run_start
and run_end or run_stop. Running the command again resumes each job.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone

from v2 import config, progress

JOB = "downloads"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def run_module(module: str, args: tuple[str, ...]) -> int:
    """Run one job with this Python and pass its output through."""
    result = subprocess.run(
        [sys.executable, "-m", module, *args],
        check=False,
    )
    return int(result.returncode)


def run(jobs=None, clock=_utc_now, start_job=None) -> int:
    """Write the run events, start each job, and return 0 only when all exit 0."""
    if jobs is None:
        jobs = config.DOWNLOAD_JOBS
    if start_job is None:
        start_job = run_module
    _run_event("run_start", clock(), jobs=jobs)
    failed = 0
    try:
        for name, module, args in jobs:
            code = _one(name, module, args, clock, start_job)
            if code != 0:
                failed += 1
    except KeyboardInterrupt:
        _run_event("run_stop", clock())
        return 130
    _run_event("run_end", clock(), failed=failed)
    if failed:
        return 1
    return 0


def _run_event(kind: str, when, jobs=None, failed=None) -> None:
    event = {"job": JOB, "kind": kind, "at": progress.iso_utc(when)}
    if kind == "run_start":
        event["run_id"] = when.strftime("%Y%m%dT%H%M%SZ")
        event["jobs"] = [name for name, _module, _args in jobs]
    if failed is not None:
        event["failed"] = failed
    progress.write(event)


def _one(name: str, module: str, args: tuple[str, ...], clock, start_job) -> int:
    started = clock()
    progress.say(f"=== {started.strftime('%H:%M:%S')} UTC start {name}")
    progress.write(
        {
            "job": name,
            "kind": "job_start",
            "at": progress.iso_utc(started),
            "module": module,
            "args": list(args),
        }
    )
    code = start_job(module, args)
    finished = clock()
    progress.say(f"=== {finished.strftime('%H:%M:%S')} UTC exit {code}")
    progress.write(
        {
            "job": name,
            "kind": "job_exit",
            "at": progress.iso_utc(finished),
            "code": int(code),
        }
    )
    return int(code)


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
