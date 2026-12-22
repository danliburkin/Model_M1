"""A CIK replace drops the old rows, and an ok job_log row is done."""

from datetime import date, datetime

from v2 import db, config, sec_store


class Recorded:
    """Records SQL text so a test can see each statement the store sends."""

    def __init__(self, con):
        self._con = con
        self.statements = []

    def execute(self, sql, params=None):
        self.statements.append(sql)
        if params is None:
            return self._con.execute(sql)
        return self._con.execute(sql, params)

    def executemany(self, sql, rows):
        self.statements.append(sql)
        return self._con.executemany(sql, rows)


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


def test_drop_missing_facts_does_not_bind_one_group_per_stored_row() -> None:
    con = _con()
    rows = [
        (1, "Revenues", "USD", date(2020, 1, 1), date(2020, 3, 31), "A-1", 1.0, 2020, "Q1", "10-Q", date(2020, 4, 1)),
        (1, "Revenues", "USD", date(2020, 4, 1), date(2020, 6, 30), "A-2", 2.0, 2020, "Q2", "10-Q", date(2020, 7, 1)),
        (1, "Revenues", "USD", date(2020, 7, 1), date(2020, 9, 30), "A-3", 3.0, 2020, "Q3", "10-Q", date(2020, 10, 1)),
        (1, "Assets", "USD", date(2020, 1, 1), date(2020, 3, 31), "A-1", 4.0, 2020, "Q1", "10-Q", date(2020, 4, 1)),
        (1, "Assets", "USD", date(2020, 4, 1), date(2020, 6, 30), "A-2", 5.0, 2020, "Q2", "10-Q", date(2020, 7, 1)),
    ]
    sec_store.replace_facts(con, 1, rows)
    recorded = Recorded(con)
    deleted = sec_store._drop_missing_facts(recorded, 1, rows)
    assert deleted == 0
    assert recorded.statements
    for sql in recorded.statements:
        assert sql.count("(?, ?, ?, ?, ?)") != len(rows)
    left = con.execute("SELECT COUNT(*) FROM sec_fact").fetchone()[0]
    assert left == 5
