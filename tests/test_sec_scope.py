"""Member CIKs and Item 2.02 document filings for the SEC pull."""

from datetime import date

from v2 import config, db, sec_scope

CIK = 320193
OTHER = 999999


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES
            ('AAPL', '2011-01-03', NULL, ?, 'Apple Inc.', 'sec_tickers'),
            ('ZZZZ', '2011-01-03', NULL, ?, 'Not a member', 'sec_tickers')
        """,
        [CIK, OTHER],
    )
    con.execute("INSERT INTO member_day (date, ticker) VALUES ('2024-02-01', 'AAPL')")
    return con


def _filing(con, accession, cik, filing_date, items="2.02") -> None:
    con.execute(
        """
        INSERT INTO sec_filing (
            accession, cik, form, items, filing_date, report_date,
            acceptance_json, primary_document
        )
        VALUES (?, ?, '8-K', ?, ?, ?, '2024-02-01T16:00:00.000Z', 'a.htm')
        """,
        [accession, cik, items, filing_date, filing_date],
    )


def test_member_cik_is_listed_and_non_member_is_not() -> None:
    con = _con()
    assert sec_scope.member_ciks(con) == [CIK]
    con.close()


def test_map_dates_must_cover_the_membership_day() -> None:
    con = _con()
    con.execute("DELETE FROM cik_map WHERE ticker = 'AAPL'")
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES ('AAPL', '2011-01-03', '2020-12-31', ?, 'Apple Inc.', 'manual')
        """,
        [CIK],
    )
    assert sec_scope.member_ciks(con) == []
    con.close()


def test_document_on_the_window_edge_is_kept() -> None:
    con = _con()
    _filing(con, "EDGE-START", CIK, date(2011, 12, 1))
    _filing(con, "EDGE-END", CIK, date(2026, 4, 30))
    con.execute("INSERT INTO member_day (date, ticker) VALUES ('2011-12-01', 'AAPL')")
    con.execute("INSERT INTO member_day (date, ticker) VALUES ('2026-04-30', 'AAPL')")
    accessions = [row[1] for row in sec_scope.document_filings(con)]
    assert "EDGE-START" in accessions
    assert "EDGE-END" in accessions
    con.close()


def test_document_outside_window_or_seven_days_is_left_out() -> None:
    con = _con()
    _filing(con, "TOO-EARLY", CIK, date(2011, 11, 30))
    _filing(con, "FAR-MEMBER", CIK, date(2024, 2, 10))
    _filing(con, "NEAR-MEMBER", CIK, date(2024, 2, 8))
    _filing(con, "OTHER-CIK", OTHER, date(2024, 2, 1))
    _filing(con, "NOT-202", CIK, date(2024, 2, 1), items="9.01")
    accessions = [row[1] for row in sec_scope.document_filings(con)]
    assert accessions == ["NEAR-MEMBER"]
    con.close()
