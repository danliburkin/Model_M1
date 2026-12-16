"""Open the panel database and read or write meta."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
PANEL_DB = ROOT / "data" / "panel.duckdb"
RESEARCH_DB = ROOT / "data" / "research.duckdb"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
MEMBERS_PATH = ROOT / "data" / "ndx_members.json"
DOCS_DIR = ROOT / "docs"
EXPORTS_PIT = ROOT / "exports" / "pit"


def run_script(con: duckdb.DuckDBPyConnection, sql: str) -> None:
    for statement in sql.split(";"):
        text = statement.strip()
        if text:
            con.execute(text)


def connect(path: Path | None = None) -> duckdb.DuckDBPyConnection:
    path = path or PANEL_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    # TIMESTAMP stores the session wall time. Pin it so an aware UTC value
    # is not rewritten in the machine's zone.
    con.execute("SET TimeZone = 'UTC'")
    run_script(con, SCHEMA_PATH.read_text())
    return con


def meta_get(con: duckdb.DuckDBPyConnection, key: str) -> str | None:
    row = con.execute("SELECT value FROM meta WHERE key = ?", [key]).fetchone()
    return None if row is None else row[0]


def meta_set_once(con: duckdb.DuckDBPyConnection, key: str, value: str) -> None:
    if meta_get(con, key) is None:
        con.execute("INSERT INTO meta VALUES (?, ?)", [key, value])


def meta_set(con: duckdb.DuckDBPyConnection, key: str, value: str) -> None:
    con.execute(
        """
        INSERT INTO meta VALUES (?, ?)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
        """,
        [key, value],
    )


def log_call(
    con: duckdb.DuckDBPyConnection | None,
    source: str,
    url: str,
    status_code: int | None,
    elapsed_ms: float,
) -> None:
    if con is None:
        return
    con.execute(
        "INSERT INTO api_call VALUES (?, ?, ?, ?, ?)",
        [datetime.now(timezone.utc), source, url, status_code, elapsed_ms],
    )
