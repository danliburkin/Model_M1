"""Open a DuckDB file, run a SQL script, and bulk-insert rows."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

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


def replace_rows(
    con: duckdb.DuckDBPyConnection,
    table: str,
    columns: tuple[str, ...],
    rows: list,
    dates: tuple[str, ...] = (),
    texts: tuple[str, ...] = (),
) -> None:
    """INSERT OR REPLACE every row from a DataFrame. Empty rows write nothing."""
    if not rows:
        return
    frame = pd.DataFrame(rows, columns=list(columns))
    for name in dates:
        frame[name] = pd.to_datetime(frame[name])
    for name in texts:
        text = frame[name].astype("string")
        # StringDtype missing values become the text '<NA>' in DuckDB 1.1.3.
        frame[name] = text.astype(object).where(text.notna(), None)
    registered = f"_{table}_frame"
    names = ", ".join(columns)
    con.register(registered, frame)
    con.execute(
        f"INSERT OR REPLACE INTO {table} ({names}) SELECT {names} FROM {registered}"
    )
    con.unregister(registered)


def upsert_keep(
    con: duckdb.DuckDBPyConnection,
    table: str,
    columns: tuple[str, ...],
    keys: tuple[str, ...],
    rows: list,
    replace: tuple[str, ...] = (),
) -> None:
    """Insert rows. On a key clash, a NULL does not replace a stored value.

    Columns named in replace are written even when the new value is NULL.
    Empty rows write nothing.
    """
    if not rows:
        return
    names = ", ".join(columns)
    marks = ", ".join(["?"] * len(columns))
    conflict = ", ".join(keys)
    updates = _keep_updates(table, columns, keys, replace)
    sql = (
        f"INSERT INTO {table} ({names}) VALUES ({marks}) "
        f"ON CONFLICT ({conflict}) DO UPDATE SET {updates}"
    )
    con.executemany(sql, rows)


def _keep_updates(
    table: str,
    columns: tuple[str, ...],
    keys: tuple[str, ...],
    replace: tuple[str, ...],
) -> str:
    parts = []
    for name in columns:
        if name in keys:
            continue
        if name in replace:
            parts.append(f"{name} = excluded.{name}")
        else:
            parts.append(f"{name} = COALESCE(excluded.{name}, {table}.{name})")
    if not parts:
        raise RuntimeError(f"{table} upsert has no columns to update")
    return ", ".join(parts)


def _path(name: str) -> Path:
    if name == "raw":
        return config.RAW_DB
    if name == "research":
        return config.RESEARCH_DB
    return Path(name)
