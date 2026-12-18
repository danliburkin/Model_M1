"""Read data/ticker_alias.csv into ticker_alias rows and date segments.

The CSV is the whole table: every source, not only Alpaca. A blank
valid_to has no end date. On days with no row, the query symbol is the
member symbol. Overlapping ranges for one member and source are an error.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

from v2 import config


def read_aliases(path: Path) -> list[tuple]:
    """Rows are (member, source, valid_from, query, valid_to, note)."""
    if not path.is_file():
        raise RuntimeError(f"ticker alias file is missing: {path.name}")
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        _check_header(reader.fieldnames)
        rows = [_row(line) for line in reader if _filled(line)]
    _unique(rows)
    _no_overlap(rows)
    return rows


def write_aliases(con, rows: list[tuple]) -> int:
    """Replace ticker_alias. A symbol that left the file does not linger.

    DuckDB 1.1.3 still enforces a primary key deleted in the same
    transaction, so DELETE and INSERT are separate statements.
    """
    con.execute("DELETE FROM ticker_alias")
    if rows:
        con.executemany(
            """
            INSERT INTO ticker_alias (
                member_symbol, source, valid_from, query_symbol, valid_to, note
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
    return len(rows)


def segments(
    rows: list[tuple],
    member: str,
    source: str,
    start: date,
    end: date,
) -> list[tuple]:
    """(query_symbol, seg_start, seg_end) covering start through end."""
    chosen = [row for row in rows if row[0] == member and row[1] == source]
    ordered = sorted(chosen, key=lambda row: row[2])
    if _overlaps(ordered):
        raise RuntimeError(f"ticker alias rows overlap for {member} {source}")
    clipped = [piece for piece in (_clip(row, start, end) for row in ordered) if piece]
    return _cover(member, clipped, start, end)


def _check_header(fieldnames) -> None:
    names = list(fieldnames or [])
    missing = [name for name in config.ALIAS_COLUMNS if name not in names]
    if missing:
        raise RuntimeError("ticker alias file is missing columns: " + ", ".join(missing))


def _filled(line: dict) -> bool:
    return any((value or "").strip() for value in line.values())


def _row(line: dict) -> tuple:
    member = (line.get("member_symbol") or "").strip().upper()
    source = (line.get("source") or "").strip().lower()
    query = (line.get("query_symbol") or "").strip().upper()
    if not member or not source or not query:
        raise RuntimeError("ticker alias file needs member_symbol, source and query_symbol")
    valid_from = _date(line.get("valid_from"), member, "valid_from", True)
    valid_to = _date(line.get("valid_to"), member, "valid_to", False)
    if valid_to is not None and valid_to < valid_from:
        raise RuntimeError(f"ticker alias valid_to is before valid_from for {member}")
    note = (line.get("note") or "").strip() or None
    return (member, source, valid_from, query, valid_to, note)


def _date(value, member: str, column: str, required: bool):
    text = (value or "").strip()
    if not text:
        if required:
            raise RuntimeError(f"ticker alias file has no {column} for {member}")
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise RuntimeError(
            f"ticker alias {column} is not YYYY-MM-DD for {member}"
        ) from None


def _unique(rows: list[tuple]) -> None:
    seen = set()
    for row in rows:
        key = (row[0], row[1], row[2])
        if key in seen:
            raise RuntimeError(
                f"ticker alias repeats {row[0]} {row[1]} {row[2].isoformat()}"
            )
        seen.add(key)


def _no_overlap(rows: list[tuple]) -> None:
    grouped = {}
    for row in rows:
        grouped.setdefault((row[0], row[1]), []).append(row)
    for (member, source), group in grouped.items():
        ordered = sorted(group, key=lambda row: row[2])
        if _overlaps(ordered):
            raise RuntimeError(f"ticker alias rows overlap for {member} {source}")


def _overlaps(rows: list[tuple]) -> bool:
    previous_end = None
    for index, row in enumerate(rows):
        start, end = row[2], row[4]
        if index and (previous_end is None or start <= previous_end):
            return True
        previous_end = end
    return False


def _clip(row: tuple, start: date, end: date):
    seg_from = max(row[2], start)
    seg_to = end if row[4] is None else min(row[4], end)
    if seg_from > seg_to:
        return None
    return (row[3], seg_from, seg_to)


def _cover(member: str, clipped: list[tuple], start: date, end: date) -> list[tuple]:
    pieces = []
    cursor = start
    for query, seg_from, seg_to in clipped:
        if cursor < seg_from:
            pieces.append((member, cursor, seg_from - timedelta(days=1)))
        pieces.append((query, seg_from, seg_to))
        cursor = seg_to + timedelta(days=1)
    if cursor <= end:
        pieces.append((member, cursor, end))
    return pieces
