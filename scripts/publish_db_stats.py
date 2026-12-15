#!/usr/bin/env python3
"""
Write structure and row counts for the local DuckDB file, then publish that file.

The report lists schemas, tables, views, columns, primary keys, indexes, and
counts. It does not select or write any row values. The database is opened
read-only.

Refuses to run unless the current branch is main and matches origin/main.
The commit contains only data/db_statistics.md, then pushes that commit to
origin main.

Usage: python scripts/publish_db_stats.py
"""

from __future__ import annotations

import logging
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import duckdb

import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("publish_db_stats")

STATS_PATH = ROOT / "data" / "db_statistics.md"


@dataclass
class Relation:
    schema: str
    name: str
    kind: str
    columns: list[tuple[str, str, bool]]
    rows: int
    nulls: list[int]
    primary_key: str
    indexes: list[str]


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def md_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def format_bytes(size: int) -> str:
    return f"{size / 2**20:,.1f} MB ({size:,} bytes)"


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


def require_main_in_sync() -> None:
    git(["fetch", "--quiet", "origin"])
    branch = git(["branch", "--show-current"]).stdout.strip()
    if branch != "main":
        raise SystemExit(f"On branch {branch!r}; switch to main first")
    ahead_behind = git(["rev-list", "--count", "HEAD...origin/main"]).stdout.strip()
    if ahead_behind != "0":
        raise SystemExit("main differs from origin/main; pull or push first")


def catalog_rows(
    con: duckdb.DuckDBPyConnection, function: str, name_column: str
) -> list[tuple[str, str]]:
    rows = con.execute(
        f"""
        SELECT schema_name, {name_column}
        FROM {function}()
        WHERE NOT internal
        ORDER BY 1, 2
        """
    ).fetchall()
    return [(str(row[0]), str(row[1])) for row in rows]


def columns_by_relation(
    con: duckdb.DuckDBPyConnection,
) -> dict[tuple[str, str], list[tuple[str, str, bool]]]:
    rows = con.execute(
        """
        SELECT schema_name, table_name, column_name, data_type, is_nullable
        FROM duckdb_columns()
        ORDER BY schema_name, table_name, column_index
        """
    ).fetchall()
    found: dict[tuple[str, str], list[tuple[str, str, bool]]] = {}
    for schema, table, name, data_type, nullable in rows:
        found.setdefault((str(schema), str(table)), []).append(
            (str(name), str(data_type), bool(nullable))
        )
    return found


def counts_for(
    con: duckdb.DuckDBPyConnection,
    schema: str,
    table: str,
    columns: list[tuple[str, str, bool]],
) -> tuple[int, list[int]]:
    """Row count, plus null counts. NOT NULL columns are 0 and are not read."""
    nullable = [name for name, _, is_nullable in columns if is_nullable]
    pieces = ["COUNT(*)"]
    pieces.extend(f"COUNT(*) - COUNT({quote_ident(name)})" for name in nullable)
    relation = f"{quote_ident(schema)}.{quote_ident(table)}"
    row = con.execute(f"SELECT {', '.join(pieces)} FROM {relation}").fetchone()
    nulls = {name: int(value) for name, value in zip(nullable, row[1:])}
    return int(row[0]), [nulls.get(name, 0) for name, _, _ in columns]


def primary_keys(con: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], str]:
    rows = con.execute(
        """
        SELECT schema_name, table_name, constraint_column_names
        FROM duckdb_constraints()
        WHERE constraint_type = 'PRIMARY KEY'
        """
    ).fetchall()
    return {
        (str(schema), str(table)): ", ".join(str(name) for name in names)
        for schema, table, names in rows
        if names
    }


def indexes(con: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], list[str]]:
    rows = con.execute(
        """
        SELECT schema_name, table_name, index_name, is_unique
        FROM duckdb_indexes()
        """
    ).fetchall()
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
    column_map = columns_by_relation(con)

    described: list[Relation] = []
    for schema, name, kind in objects:
        columns = column_map.get((schema, name), [])
        row_count, null_counts = counts_for(con, schema, name, columns)
        described.append(
            Relation(
                schema=schema,
                name=name,
                kind=kind,
                columns=columns,
                rows=row_count,
                nulls=null_counts,
                primary_key=keys.get((schema, name), ""),
                indexes=index_map.get((schema, name), []),
            )
        )

    table_rows = sum(item.rows for item in described if item.kind == "table")
    file_size = settings.DB_PATH.stat().st_size
    lines = [
        "# Database statistics",
        "",
        "Structure and counts only. This file contains no row values.",
        "",
        f"- Database file: `data/{settings.DB_PATH.name}`",
        f"- File size: {format_bytes(file_size)}",
        f"- Tables: {sum(item.kind == 'table' for item in described)}",
        f"- Views: {sum(item.kind == 'view' for item in described)}",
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
        lines.append(
            "| {object} | {kind} | {rows} | {column_count} |".format(
                object=md_cell(f"{item.schema}.{item.name}"),
                kind=md_cell(item.kind),
                rows=f"{item.rows:,}",
                column_count=len(item.columns),
            )
        )

    for item in described:
        lines.extend(
            [
                "",
                f"## {item.schema}.{item.name}",
                "",
                f"- Kind: {item.kind}",
                f"- Rows: {item.rows:,}",
            ]
        )
        if item.primary_key:
            lines.append(f"- Primary key: {item.primary_key}")
        if item.indexes:
            lines.append("- Indexes: " + ", ".join(item.indexes))
        lines.extend(
            [
                "",
                "| Column | Type | Nullable | Null count |",
                "| --- | --- | --- | ---: |",
            ]
        )
        if not item.columns:
            lines.append("| (none) | | | 0 |")
        for (column_name, data_type, nullable), null_count in zip(item.columns, item.nulls):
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
    STATS_PATH.write_text(report, encoding="utf-8")


def publish() -> None:
    rel = STATS_PATH.relative_to(ROOT).as_posix()
    git(["add", "--", rel])
    staged = git(["diff", "--cached", "--quiet", "--", rel], check=False)
    if staged.returncode == 0:
        log.info("No change in %s; nothing to publish", rel)
        return
    if staged.returncode != 1:
        detail = (staged.stderr or staged.stdout or "").strip()
        raise SystemExit(detail or "git diff failed")

    git(["commit", "-m", "Publish database statistics", "--", rel])
    git(["push", "origin", "main"])
    log.info("Published %s", rel)


def main() -> None:
    require_main_in_sync()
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
