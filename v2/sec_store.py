"""Replace one CIK's SEC rows, or one document, and write job_log."""

from __future__ import annotations

from datetime import date

from v2 import config

JOB = "pull_sec"


def replace_filings(con, cik: int, filings: list[tuple], periodic: list[tuple]) -> int:
    """Delete this CIK's filings, then insert the new rows."""
    con.execute("DELETE FROM sec_filing WHERE cik = ?", [cik])
    con.execute("DELETE FROM sec_periodic WHERE cik = ?", [cik])
    if filings:
        con.executemany(
            """
            INSERT OR REPLACE INTO sec_filing (
                accession, cik, form, items, filing_date, report_date,
                acceptance_json, primary_document
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            filings,
        )
    if periodic:
        con.executemany(
            """
            INSERT OR REPLACE INTO sec_periodic (cik, accession, form, filing_date)
            VALUES (?, ?, ?, ?)
            """,
            periodic,
        )
    return len(filings) + len(periodic)


def replace_facts(con, cik: int, rows: list[tuple]) -> int:
    """Delete this CIK's facts, then insert the new rows."""
    con.execute("DELETE FROM sec_fact WHERE cik = ?", [cik])
    if rows:
        con.executemany(
            """
            INSERT OR REPLACE INTO sec_fact (
                cik, tag, unit, start_date, end_date, accession,
                value, fy, fp, form, filed
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
    return len(rows)


def write_document(con, accession: str, parsed: tuple) -> int:
    """Store the document, or 0 rows when its acceptance date is after the last included day."""
    header, exhibit, released, status, head = parsed
    if _after_last_included(header):
        return 0
    con.execute(
        """
        INSERT OR REPLACE INTO sec_document (
            accession, acceptance_header, exhibit_type, release_date,
            exhibit_head, parse_status
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [accession, header, exhibit, released, head, status],
    )
    return 1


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
    found = con.execute(
        """
        SELECT 1 FROM job_log
        WHERE job = ? AND status = 'ok' AND args = ?
        LIMIT 1
        """,
        [JOB, args],
    ).fetchone()
    return found is not None


def log(con, args, started, finished, rows_written, status, note) -> None:
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [JOB, args, started, finished, rows_written, status, note],
    )
