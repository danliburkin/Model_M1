"""Pull jobs. A job that finished ok or empty is not run again."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import NamedTuple

import duckdb

MAX_JOB_TRIES = 4
KIND_RANK = {"stock": 0, "actions": 1, "listing": 2, "bars": 3}


class Job(NamedTuple):
    job_id: str
    kind: str
    underlying: str | None
    expiry: date | None
    contracts_json: str | None
    span_start: date | None
    span_end: date | None
    source: str | None
    status: str
    tries: int


def make_id(
    kind: str,
    underlying: str | None,
    expiry: date | None,
    span_start: date | None,
    span_end: date | None,
    payload: str,
    source: str,
) -> str:
    parts = [
        kind,
        underlying or "",
        expiry.isoformat() if expiry else "",
        span_start.isoformat() if span_start else "",
        span_end.isoformat() if span_end else "",
        payload,
        source,
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]


def ensure(
    con: duckdb.DuckDBPyConnection,
    *,
    kind: str,
    underlying: str | None,
    expiry: date | None,
    payload: str,
    span_start: date | None,
    span_end: date | None,
    source: str,
) -> str:
    job_id = make_id(kind, underlying, expiry, span_start, span_end, payload, source)
    existing = con.execute("SELECT 1 FROM pull_job WHERE job_id = ?", [job_id]).fetchone()
    if existing is None:
        con.execute(
            """
            INSERT INTO pull_job VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'todo', 0, NULL, ?)
            """,
            [
                job_id,
                kind,
                underlying,
                expiry,
                payload,
                span_start,
                span_end,
                source,
                datetime.now(timezone.utc),
            ],
        )
    return job_id


def runnable(con: duckdb.DuckDBPyConnection, kind: str | None = None) -> list[Job]:
    sql = """
        SELECT job_id, kind, underlying, expiry, contracts_json, span_start, span_end,
               source, status, tries
        FROM pull_job
        WHERE (status = 'todo' OR (status = 'error' AND tries < ?))
    """
    params: list = [MAX_JOB_TRIES]
    if kind is not None:
        sql += " AND kind = ?"
        params.append(kind)
    rows = [Job(*row) for row in con.execute(sql, params).fetchall()]
    rows.sort(key=lambda job: (KIND_RANK.get(job.kind, 9), job.span_start or date.min, job.job_id))
    return rows


def mark(
    con: duckdb.DuckDBPyConnection, job_id: str, status: str, error: str | None = None
) -> None:
    now = datetime.now(timezone.utc)
    if status in ("ok", "empty"):
        con.execute(
            """
            UPDATE pull_job
            SET status = ?, last_error = NULL, updated_at = ?
            WHERE job_id = ?
            """,
            [status, now, job_id],
        )
        return
    con.execute(
        """
        UPDATE pull_job
        SET status = 'error', tries = tries + 1, last_error = ?, updated_at = ?
        WHERE job_id = ?
        """,
        [(error or "")[:300], now, job_id],
    )


def payload_of(raw: str | None):
    if not raw:
        return None
    return json.loads(raw)
