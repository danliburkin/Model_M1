"""job_log status for one download unit, and whether a rerun skips it."""

from __future__ import annotations

from v2 import config


def log(con, job: str, args: str, started, finished, rows_written: int, status: str, note) -> None:
    """Insert one job_log row. The table has no primary key."""
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [job, args, started, finished, rows_written, status, note],
    )


def row_status(rows_written: int) -> str:
    """ok when at least one row was written; empty when a 200 wrote none."""
    if rows_written > 0:
        return config.JOB_OK
    return config.JOB_EMPTY


def done(con, job: str, args: str) -> bool:
    """True when the latest row for this unit is ok with rows and is not a 404."""
    row = con.execute(
        """
        SELECT status, rows_written, note
        FROM job_log
        WHERE job = ? AND args = ?
        ORDER BY finished_at DESC, started_at DESC, rowid DESC
        LIMIT 1
        """,
        [job, args],
    ).fetchone()
    if row is None:
        return False
    status, rows_written, note = row
    if status != config.JOB_OK:
        return False
    if rows_written is None or int(rows_written) <= 0:
        return False
    if note == config.SEC_404_NOTE:
        return False
    return True


def finish(failed: int, job: str) -> None:
    """Raise after the job has tried the other units, so the process exits non-zero."""
    if failed:
        raise RuntimeError(f"{failed} {job} units failed")
