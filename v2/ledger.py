"""Append-only study ledger: commits, a data snapshot, results."""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import date, datetime
from pathlib import Path

import duckdb
import numpy as np

from v2 import config

_HASH = re.compile(r"^[0-9a-f]{40}$")
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def protocol_commit(path: str = "docs/protocol_v2.md") -> str:
    """Full hash of the last commit that changed the protocol file."""
    return _git("log", "-1", "--format=%H", "--", path)


def code_commit() -> str:
    """Full hash of HEAD, the code this run used."""
    return _git("rev-parse", "HEAD")


def snapshot(con: duckdb.DuckDBPyConnection) -> dict[str, dict[str, object]]:
    """Row count and last date of every base table in schema main.

    The last date is the latest calendar date among DATE and TIMESTAMP
    columns. A table with none of those columns, or only nulls, has a
    null last date. Views are left out.
    """
    return {name: _table_snapshot(con, name) for name in _tables(con)}


def record(
    con: duckdb.DuckDBPyConnection,
    results: dict,
    drop_counts: dict | None = None,
) -> dict[str, object]:
    """One protocol line: commits, snapshot, results, and drop counts."""
    return {
        "protocol_commit": protocol_commit(),
        "code_commit": code_commit(),
        "snapshot": snapshot(con),
        "results": results,
        "drop_counts": {} if drop_counts is None else drop_counts,
    }


def append(path: str | Path, record: dict) -> None:
    """Add one JSON line. Bytes already in the file stay as they are."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(
        _jsonable(record),
        separators=(",", ":"),
        sort_keys=True,
        allow_nan=False,
    )
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def _git(*args: str) -> str:
    env = os.environ.copy()
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    env["GIT_CONFIG_SYSTEM"] = "/dev/null"
    result = subprocess.run(
        ["git", *args],
        cwd=config.ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        message = result.stderr.strip() or "git failed"
        raise RuntimeError(message)
    text = result.stdout.strip()
    if not _HASH.fullmatch(text):
        raise RuntimeError("git did not return a commit hash")
    return text


def _tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    rows = con.execute(
        """
        SELECT table_name
        FROM duckdb_tables()
        WHERE schema_name = 'main'
          AND NOT internal
        ORDER BY table_name
        """
    ).fetchall()
    return [row[0] for row in rows]


def _table_snapshot(con: duckdb.DuckDBPyConnection, table: str) -> dict[str, object]:
    return {
        "rows": _count(con, table),
        "last_date": _last_date(con, table, _clock_columns(con, table)),
    }


def _clock_columns(con: duckdb.DuckDBPyConnection, table: str) -> list[str]:
    rows = con.execute(
        """
        SELECT column_name, data_type
        FROM duckdb_columns()
        WHERE schema_name = 'main'
          AND table_name = ?
          AND NOT internal
        ORDER BY column_index
        """,
        [table],
    ).fetchall()
    names = []
    for name, data_type in rows:
        if data_type == "DATE" or data_type.startswith("TIMESTAMP"):
            names.append(name)
    return names


def _count(con: duckdb.DuckDBPyConnection, table: str) -> int:
    row = con.execute(f"SELECT COUNT(*) FROM {_quote(table)}").fetchone()
    return int(row[0])


def _last_date(con: duckdb.DuckDBPyConnection, table: str, columns: list[str]) -> str | None:
    if not columns:
        return None
    quoted = _quote(table)
    parts = [
        f"SELECT MAX(CAST({_quote(column)} AS DATE)) AS d FROM {quoted}"
        for column in columns
    ]
    sql = "SELECT MAX(d) FROM (" + " UNION ALL ".join(parts) + ") AS t"
    value = con.execute(sql).fetchone()[0]
    if value is None:
        return None
    return _date_text(value)


def _date_text(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _quote(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise RuntimeError(f"unexpected SQL name: {name}")
    return '"' + name + '"'


def _jsonable(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        number = float(value)
        return number if np.isfinite(number) else None
    raise TypeError(f"ledger value cannot be stored: {type(value).__name__}")
