"""Replace one CIK's SEC rows, or one document, and write job_log."""

from __future__ import annotations

from datetime import date

from v2 import config, db, job_units

JOB = "pull_sec"
FILING_COLUMNS = (
    "accession",
    "cik",
    "form",
    "items",
    "filing_date",
    "report_date",
    "acceptance_json",
    "primary_document",
)
FACT_COLUMNS = (
    "cik",
    "tag",
    "unit",
    "start_date",
    "end_date",
    "accession",
    "value",
    "fy",
    "fp",
    "form",
    "filed",
)
DOCUMENT_COLUMNS = (
    "accession",
    "acceptance_header",
    "exhibit_type",
    "release_date",
    "exhibit_head",
    "parse_status",
)


def replace_filings(con, cik: int, filings: list[tuple], periodic: list[tuple]) -> int:
    """Upsert this CIK's filings, then drop accessions the response no longer has."""
    filing_counts(con, cik, filings, periodic)
    return len(filings) + len(periodic)


def filing_counts(con, cik: int, filings: list[tuple], periodic: list[tuple]) -> tuple:
    """(written sum, filing deletes, periodic deletes, filings written, periodic written)."""
    db.upsert_keep(con, "sec_filing", FILING_COLUMNS, ("accession",), filings)
    db.upsert_keep(
        con,
        "sec_periodic",
        ("cik", "accession", "form", "filing_date"),
        ("cik", "accession"),
        periodic,
    )
    deleted_f = _drop_missing(con, "sec_filing", cik, [row[0] for row in filings])
    deleted_p = _drop_missing(con, "sec_periodic", cik, [row[1] for row in periodic])
    written_f = len({row[0] for row in filings})
    written_p = len({(row[0], row[1]) for row in periodic})
    return written_f + written_p, deleted_f, deleted_p, written_f, written_p


def replace_facts(con, cik: int, rows: list[tuple]) -> int:
    """Upsert this CIK's facts, then drop keys the response no longer has."""
    fact_counts(con, cik, rows)
    return len(rows)


def fact_counts(con, cik: int, rows: list[tuple]) -> tuple[int, int]:
    """(facts written after duplicate keys, facts deleted)."""
    db.upsert_keep(
        con,
        "sec_fact",
        FACT_COLUMNS,
        ("cik", "tag", "unit", "start_date", "end_date", "accession"),
        rows,
    )
    deleted = _drop_missing_facts(con, cik, rows)
    written = len({(row[1], row[2], row[3], row[4], row[5]) for row in rows})
    return written, deleted


def write_document(con, accession: str, parsed: tuple) -> int:
    """Store the document, or 0 rows when its acceptance date is after the last included day."""
    header, exhibit, released, status, head = parsed
    if _after_last_included(header):
        return 0
    db.upsert_keep(
        con,
        "sec_document",
        DOCUMENT_COLUMNS,
        ("accession",),
        [(accession, header, exhibit, released, head, status)],
        replace=("parse_status",),
    )
    return 1


def document_note(header) -> str | None:
    """holdout when the header date is after the last included day."""
    if _after_last_included(header):
        return config.SEC_HOLDOUT_NOTE
    return None


def _drop_missing(con, table: str, cik: int, accessions: list[str]) -> int:
    if not accessions:
        deleted = int(
            con.execute(f"SELECT COUNT(*) FROM {table} WHERE cik = ?", [cik]).fetchone()[0]
        )
        con.execute(f"DELETE FROM {table} WHERE cik = ?", [cik])
        return deleted
    marks = ", ".join(["?"] * len(accessions))
    params = [cik, *accessions]
    deleted = int(
        con.execute(
            f"SELECT COUNT(*) FROM {table} WHERE cik = ? AND accession NOT IN ({marks})",
            params,
        ).fetchone()[0]
    )
    con.execute(
        f"DELETE FROM {table} WHERE cik = ? AND accession NOT IN ({marks})",
        params,
    )
    return deleted


def _drop_missing_facts(con, cik: int, rows: list[tuple]) -> int:
    if not rows:
        deleted = int(
            con.execute("SELECT COUNT(*) FROM sec_fact WHERE cik = ?", [cik]).fetchone()[0]
        )
        con.execute("DELETE FROM sec_fact WHERE cik = ?", [cik])
        return deleted
    wanted = {(row[1], row[2], row[3], row[4], row[5]) for row in rows}
    found = con.execute(
        """
        SELECT tag, unit, start_date, end_date, accession
        FROM sec_fact
        WHERE cik = ?
        """,
        [cik],
    ).fetchall()
    drop = [item for item in found if tuple(item) not in wanted]
    if drop:
        con.executemany(
            """
            DELETE FROM sec_fact
            WHERE cik = ? AND tag = ? AND unit = ?
              AND start_date = ? AND end_date = ? AND accession = ?
            """,
            [(cik, *item) for item in drop],
        )
    return len(drop)


def _after_last_included(header) -> bool:
    day = _header_day(header)
    return day is not None and day > config.LAST_INCLUDED_DATE


def _header_day(header) -> date | None:
    if header is None:
        return None
    text = str(header).strip()
    if len(text) < 8 or not text[:8].isdigit():
        return None
    try:
        return date(int(text[0:4]), int(text[4:6]), int(text[6:8]))
    except ValueError:
        return None


def done(con, args: str) -> bool:
    return job_units.done(con, JOB, args)


def log(con, args, started, finished, rows_written, status, note) -> None:
    job_units.log(con, JOB, args, started, finished, rows_written, status, note)
