"""A CIK replace drops the old rows, and an ok job_log row is done."""

from datetime import date, datetime

from v2 import db, config, sec_store


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def test_replace_filings_drops_the_previous_rows_for_that_cik() -> None:
    con = _con()
    first = [
        (
            "A-1",
            1,
            "8-K",
            "2.02",
            date(2024, 2, 1),
            date(2024, 2, 1),
            "2024-02-01T16:30:55.000Z",
            "a.htm",
        )
    ]
    sec_store.replace_filings(con, 1, first, [(1, "P-1", "10-Q", date(2024, 2, 2))])
    second = [
        (
            "A-2",
            1,
            "8-K/A",
            "2.02",
            date(2024, 3, 1),
            None,
            "2024-03-01T12:00:00.000Z",
            "b.htm",
        )
    ]
    sec_store.replace_filings(con, 1, second, [])
    filings = con.execute("SELECT accession FROM sec_filing ORDER BY accession").fetchall()
    periodic = con.execute("SELECT accession FROM sec_periodic").fetchall()
    assert filings == [("A-2",)]
    assert periodic == []


def test_ok_job_log_row_is_done() -> None:
    con = _con()
    started = datetime(2026, 4, 30, 12, 0, 0)
    assert not sec_store.done(con, "filings cik=1")
    sec_store.log(con, "filings cik=1", started, started, 2, "ok", None)
    assert sec_store.done(con, "filings cik=1")
    assert not sec_store.done(con, "facts cik=1")


def test_a_document_refetch_with_a_null_field_keeps_the_stored_value() -> None:
    con = _con()
    first = ("20240201163055", "EX-99.1", date(2024, 2, 1), None, "February 1, 2024")
    sec_store.write_document(con, "A-1", first)
    blank = (None, None, None, "unreadable", None)
    sec_store.write_document(con, "A-1", blank)
    row = con.execute(
        """
        SELECT acceptance_header, exhibit_type, release_date, exhibit_head, parse_status
        FROM sec_document
        """
    ).fetchone()
    assert row == (
        "20240201163055",
        "EX-99.1",
        date(2024, 2, 1),
        "February 1, 2024",
        "unreadable",
    )
