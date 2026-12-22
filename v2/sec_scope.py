"""Member CIKs and Item 2.02 filings that pull_sec may request."""

from __future__ import annotations

from v2 import config, sec_filings


def require_ready(con) -> None:
    """cik_map and member_day must both have rows."""
    mapped = con.execute("SELECT COUNT(*) FROM cik_map").fetchone()[0]
    if int(mapped) == 0:
        raise RuntimeError("no cik_map rows; run ciks first")
    members = con.execute("SELECT COUNT(*) FROM member_day").fetchone()[0]
    if int(members) == 0:
        raise RuntimeError("no membership rows; run members first")


def member_ciks(con) -> list[int]:
    """Distinct CIKs mapped to a member ticker on at least one membership day."""
    require_ready(con)
    rows = con.execute(config.SEC_MEMBER_CIKS_SQL.read_text(encoding="utf-8")).fetchall()
    return [int(row[0]) for row in rows]


def not_found_ciks(con) -> list[int]:
    """Member CIKs whose latest pull_sec request was logged 404 no data."""
    rows = con.execute(config.SEC_404_CIKS_SQL.read_text(encoding="utf-8")).fetchall()
    return [int(row[0]) for row in rows]


def holdout_documents(con) -> set[str]:
    """Accessions whose latest documents row is empty with note holdout."""
    rows = con.execute(
        config.SEC_HOLDOUT_DOCUMENTS_SQL.read_text(encoding="utf-8")
    ).fetchall()
    return {row[0] for row in rows}


def document_filings(con) -> list[tuple]:
    """(cik, accession) for Item 2.02 filings in the F7.2 window."""
    require_ready(con)
    rows = con.execute(_document_sql()).fetchall()
    kept = []
    for cik, accession, items in rows:
        if sec_filings.has_item(items, config.EARNINGS_ITEM):
            kept.append((int(cik), accession))
    return kept


def _document_sql() -> str:
    text = config.SEC_DOCUMENT_FILINGS_SQL.read_text(encoding="utf-8")
    text = text.replace("__DOCUMENT_START__", config.DOCUMENT_START.isoformat())
    text = text.replace("__DOCUMENT_END__", config.DOCUMENT_END.isoformat())
    text = text.replace("__DOCUMENT_MEMBER_DAYS__", str(config.DOCUMENT_MEMBER_DAYS))
    if "__" in text:
        raise RuntimeError("placeholder left in sec_document_filings.sql")
    return text
