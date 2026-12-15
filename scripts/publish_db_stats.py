#!/usr/bin/env python3
"""
Write structure and row counts for the local DuckDB file, then publish that file.

The report lists schemas, tables, views, columns, primary keys, indexes, and
counts. It does not select or write any row values. The database is opened
read-only. The commit contains only data/db_statistics.md; git push then sends
the current branch.

Usage: python scripts/publish_db_stats.py
"""

from __future__ import annotations

import logging
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

import duckdb

import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("publish_db_stats")

STATS_PATH = ROOT / "data" / "db_statistics.md"
SYSTEM_SCHEMAS = ("information_schema", "pg_catalog")


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def md_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def format_bytes(size: int) -> str:
    amount = float(size)
    for unit in ("bytes", "KB", "MB", "GB"):
        if unit == "bytes" or amount < 1024:
            if unit == "bytes":
                return f"{size} bytes"
            return f"{amount:.1f} {unit} ({size} bytes)"
        amount /= 1024
    return f"{size} bytes"


def format_names(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(part) for part in value)
    return str(value)


def is_nullable(value: object) -> bool:
    if isinstance(value, str):
        return value.strip().upper() in {"YES", "TRUE", "1"}
    return bool(value)


def git(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise SystemExit(f"git {' '.join(args)} failed: {detail}")
    return result


def catalog_rows(
    con: duckdb.DuckDBPyConnection, function: str, name_column: str
) -> list[tuple[str, str]]:
    if function not in {"duckdb_tables", "duckdb_views"}:
        raise ValueError(function)
    if name_column not in {"table_name", "view_name"}:
        raise ValueError(name_column)
    described = con.execute(f"DESCRIBE SELECT * FROM {function}()").fetchall()
    fields = {row[0] for row in described}
    filters = ["schema_name NOT IN ('information_schema', 'pg_catalog')"]
    if "internal" in fields:
        filters.append("NOT COALESCE(internal, false)")
    if "temporary" in fields:
        filters.append("NOT COALESCE(temporary, false)")
    sql = (
        f"SELECT schema_name, {name_column} FROM {function}() "
        f"WHERE {' AND '.join(filters)} ORDER BY 1, 2"
    )
    return [(str(row[0]), str(row[1])) for row in con.execute(sql).fetchall()]


def columns_for(
    con: duckdb.DuckDBPyConnection, schema: str, table: str
) -> list[tuple[str, str, bool]]:
    rows = con.execute(
        """
        SELECT column_name, data_type, is_nullable
        FROM duckdb_columns()
        WHERE schema_name = ? AND table_name = ?
          AND schema_name NOT IN ('information_schema', 'pg_catalog')
        ORDER BY column_index
        """,
        [schema, table],
    ).fetchall()
    return [(str(row[0]), str(row[1]), is_nullable(row[2])) for row in rows]


def counts_for(
    con: duckdb.DuckDBPyConnection, schema: str, table: str, columns: list[str]
) -> tuple[int, list[int]]:
    pieces = ["COUNT(*)"]
    pieces.extend(f"COUNT(*) - COUNT({quote_ident(column)})" for column in columns)
    relation = f"{quote_ident(schema)}.{quote_ident(table)}"
    row = con.execute(f"SELECT {', '.join(pieces)} FROM {relation}").fetchone()
    if row is None:
        return 0, [0 for _ in columns]
    return int(row[0]), [int(value) for value in row[1:]]


def primary_keys(con: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], str]:
    try:
        rows = con.execute(
            """
            SELECT schema_name, table_name, constraint_column_names
            FROM duckdb_constraints()
            WHERE constraint_type = 'PRIMARY KEY'
            """
        ).fetchall()
    except duckdb.Error as exc:
        log.info("Primary keys unavailable: %s", exc)
        return {}
    found: dict[tuple[str, str], list[str]] = {}
    for schema, table, names in rows:
        label = format_names(names)
        if label:
            found.setdefault((str(schema), str(table)), []).append(label)
    return {key: "; ".join(labels) for key, labels in found.items()}


def indexes(con: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], list[str]]:
    try:
        rows = con.execute(
            """
            SELECT schema_name, table_name, index_name, is_unique
            FROM duckdb_indexes()
            """
        ).fetchall()
    except duckdb.Error as exc:
        log.info("Indexes unavailable: %s", exc)
        return {}
    found: dict[tuple[str, str], list[str]] = {}
    for schema, table, name, unique in rows:
        label = str(name) + (" (unique)" if unique else "")
        found.setdefault((str(schema), str(table)), []).append(label)
    return found


def build_report(con: duckdb.DuckDBPyConnection) -> str:
    tables = [
        (schema, name, "table")
        for schema, name in catalog_rows(con, "duckdb_tables", "table_name")
    ]
    views = [
        (schema, name, "view")
        for schema, name in catalog_rows(con, "duckdb_views", "view_name")
    ]
    objects = sorted([*tables, *views], key=lambda item: (item[0], item[1]))
    keys = primary_keys(con)
    index_map = indexes(con)

    described: list[dict[str, object]] = []
    for schema, name, kind in objects:
        if schema in SYSTEM_SCHEMAS:
            continue
        columns = columns_for(con, schema, name)
        row_count, null_counts = counts_for(con, schema, name, [column[0] for column in columns])
        described.append(
            {
                "schema": schema,
                "name": name,
                "kind": kind,
                "columns": columns,
                "rows": row_count,
                "nulls": null_counts,
                "primary_key": keys.get((schema, name), ""),
                "indexes": index_map.get((schema, name), []),
            }
        )

    table_rows = sum(int(item["rows"]) for item in described if item["kind"] == "table")
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    file_size = settings.DB_PATH.stat().st_size
    lines = [
        "# Database statistics",
        "",
        "Structure and counts only. This file contains no row values.",
        "",
        f"- Database file: `data/{settings.DB_PATH.name}`",
        f"- File size: {format_bytes(file_size)}",
        f"- Generated (UTC): {generated}",
        f"- Tables: {sum(item['kind'] == 'table' for item in described)}",
        f"- Views: {sum(item['kind'] == 'view' for item in described)}",
        f"- Total table rows: {table_rows:,}",
        "",
        "View row counts are listed below and are not included in the total,",
        "because a view repeats rows that already sit in a table.",
        "",
        "## Summary",
        "",
        "| Object | Kind | Rows | Columns |",
        "| --- | --- | ---: | ---: |",
    ]
    if not described:
        lines.append("| (none) | | 0 | 0 |")
    for item in described:
        columns = item["columns"]
        assert isinstance(columns, list)
        lines.append(
            "| {object} | {kind} | {rows} | {column_count} |".format(
                object=md_cell(f"{item['schema']}.{item['name']}"),
                kind=md_cell(item["kind"]),
                rows=f"{int(item['rows']):,}",
                column_count=len(columns),
            )
        )

    for item in described:
        columns = item["columns"]
        nulls = item["nulls"]
        indexes_for_item = item["indexes"]
        assert isinstance(columns, list)
        assert isinstance(nulls, list)
        assert isinstance(indexes_for_item, list)
        lines.extend(
            [
                "",
                f"## {item['schema']}.{item['name']}",
                "",
                f"- Kind: {item['kind']}",
                f"- Rows: {int(item['rows']):,}",
            ]
        )
        if item["primary_key"]:
            lines.append(f"- Primary key: {item['primary_key']}")
        if indexes_for_item:
            lines.append("- Indexes: " + ", ".join(indexes_for_item))
        lines.extend(
            [
                "",
                "| Column | Type | Nullable | Null count |",
                "| --- | --- | --- | ---: |",
            ]
        )
        if not columns:
            lines.append("| (none) | | | 0 |")
        for (column_name, data_type, nullable), null_count in zip(columns, nulls):
            lines.append(
                "| {name} | {data_type} | {nullable} | {null_count} |".format(
                    name=md_cell(column_name),
                    data_type=md_cell(data_type),
                    nullable="yes" if nullable else "no",
                    null_count=f"{null_count:,}",
                )
            )

    lines.append("")
    return "\n".join(lines)


def write_report(report: str) -> None:
    STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATS_PATH.with_suffix(".md.tmp")
    temporary.write_text(report, encoding="utf-8")
    temporary.replace(STATS_PATH)


def publish() -> None:
    rel = STATS_PATH.relative_to(ROOT).as_posix()
    ignored = git(["check-ignore", "-q", "--", rel], check=False)
    if ignored.returncode == 0:
        raise SystemExit(f"{rel} is gitignored, so it cannot be published")
    if ignored.returncode != 1:
        detail = (ignored.stderr or ignored.stdout or "").strip()
        raise SystemExit(detail or "git check-ignore failed")

    git(["add", "--", rel])
    staged = git(["diff", "--cached", "--quiet", "--", rel], check=False)
    if staged.returncode == 0:
        log.info("No change in %s; nothing to publish", rel)
        return
    if staged.returncode != 1:
        detail = (staged.stderr or staged.stdout or "").strip()
        raise SystemExit(detail or "git diff failed")

    git(["commit", "-m", "Publish database statistics", "--", rel])
    git(["push"])
    log.info("Published %s", rel)


def main() -> None:
    if not settings.DB_PATH.is_file():
        raise SystemExit(f"Database not found: data/{settings.DB_PATH.name}")

    con = duckdb.connect(str(settings.DB_PATH), read_only=True)
    try:
        report = build_report(con)
    finally:
        con.close()

    write_report(report)
    log.info("Wrote %s", STATS_PATH.relative_to(ROOT).as_posix())
    publish()


if __name__ == "__main__":
    main()
