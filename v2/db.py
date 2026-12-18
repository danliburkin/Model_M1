"""Open a DuckDB file and run a SQL script."""

from __future__ import annotations

from pathlib import Path

import duckdb

from v2 import config


def connect(name: str, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    if name == ":memory:":
        return duckdb.connect(":memory:")
    path = _path(name)
    if not read_only:
        path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def run_sql_file(con: duckdb.DuckDBPyConnection, path: str | Path) -> None:
    script = Path(path).read_text(encoding="utf-8")
    con.execute(script)


def _path(name: str) -> Path:
    if name == "raw":
        return config.RAW_DB
    if name == "research":
        return config.RESEARCH_DB
    return Path(name)
