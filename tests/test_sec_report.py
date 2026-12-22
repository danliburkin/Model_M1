"""sec.md: acceptance header vs JSON, missing documents, and CIK gaps."""

import sys

import pytest

from v2 import checks, config, db, sec_report


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute("INSERT INTO session (date) VALUES ('2024-02-01')")
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [("2024-02-01", "AAA"), ("2024-02-01", "BBB")],
    )
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES ('AAA', '2011-01-03', NULL, 1, 'AAA Inc', 'manual')
        """
    )
    return con


def _filing(con, accession, items, acceptance, cik=1) -> None:
    con.execute(
        """
        INSERT INTO sec_filing (
            accession, cik, form, items, filing_date, report_date,
            acceptance_json, primary_document
        )
        VALUES (?, ?, '8-K', ?, '2024-02-01', '2024-02-01', ?, 'a.htm')
        """,
        [accession, cik, items, acceptance],
    )


def _document(con, accession, header) -> None:
    con.execute(
        """
        INSERT INTO sec_document (
            accession, acceptance_header, exhibit_type, release_date, parse_status
        )
        VALUES (?, ?, 'EX-99.1', '2024-02-01', NULL)
        """,
        [accession, header],
    )


def test_matching_clocks_are_not_listed() -> None:
    con = _con()
    _filing(con, "0001-24-000001", "2.02,9.01", "2024-02-01T21:30:55.000Z")
    _document(con, "0001-24-000001", "20240201163055")
    text = sec_report.sec_text(con)
    section = text.split("## Acceptance")[1].split("## Missing documents")[0]
    assert "Compared 1, equal 1, different 0, unreadable 0." in section
    assert "No acceptance disagreements." in section
    assert "0001-24-000001" not in section
    assert "converted to America/New_York" in text
    con.close()


def test_disagreeing_header_is_listed() -> None:
    con = _con()
    _filing(con, "0001-24-000001", "2.02", "2024-02-01T21:30:55.000Z")
    _document(con, "0001-24-000001", "20240201120000")
    rows = sec_report.accept_gaps(con)
    assert len(rows) == 1
    assert rows[0].reason == "disagree"
    text = sec_report.sec_text(con)
    section = text.split("## Acceptance")[1].split("## Missing documents")[0]
    assert "Compared 1, equal 0, different 1, unreadable 0." in section
    assert "| 0001-24-000001 | 1 | 2024-02-01T21:30:55.000Z | 20240201120000 | disagree |" in section
    con.close()


def test_item_without_202_is_not_compared() -> None:
    con = _con()
    _filing(con, "0001-24-000002", "9.01", "2024-02-01T16:30:55.000Z")
    _document(con, "0001-24-000002", "20240201120000")
    assert sec_report.accept_gaps(con) == []
    counts = sec_report.accept_counts(con)
    assert counts.compared == 0
    con.close()


def test_unreadable_clock_is_counted_and_listed() -> None:
    con = _con()
    _filing(con, "0001-24-000005", "2.02", "not a time")
    _document(con, "0001-24-000005", "20190129161900")
    rows = sec_report.accept_gaps(con)
    assert len(rows) == 1
    assert rows[0].reason == "json unreadable"
    text = sec_report.sec_text(con)
    section = text.split("## Acceptance")[1].split("## Missing documents")[0]
    assert "Compared 1, equal 0, different 0, unreadable 1." in section
    assert "0001-24-000005" in section
    con.close()


def test_missing_document_and_cik_gap_are_listed() -> None:
    con = _con()
    _filing(con, "0001-24-000003", "2.02", "2024-02-01T16:30:55.000Z")
    text = sec_report.sec_text(con)
    assert "| 0001-24-000003 | 1 |" in text
    assert "- BBB" in text
    assert "- AAA" not in text
    con.close()


def test_missing_documents_follow_the_f72_window() -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute("INSERT INTO member_day (date, ticker) VALUES ('2024-02-01', 'AAPL')")
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES ('AAPL', '2011-01-03', NULL, 320193, 'Apple Inc.', 'sec_tickers')
        """
    )
    for accession, filing_date in (
        ("OLD-1", "2011-11-30"),
        ("FAR-1", "2020-06-01"),
        ("NEAR-1", "2024-02-01"),
    ):
        con.execute(
            """
            INSERT INTO sec_filing (
                accession, cik, form, items, filing_date, report_date,
                acceptance_json, primary_document
            )
            VALUES (?, 320193, '8-K', '2.02', ?, ?, '2024-02-01T16:00:00.000Z', 'a.htm')
            """,
            [accession, filing_date, filing_date],
        )
    missing = sec_report.missing_documents(con)
    assert missing == [("NEAR-1", 320193)]
    text = sec_report.sec_text(con)
    section = text.split("## Missing documents")[1].split("## ")[0]
    assert "NEAR-1" in section
    assert "OLD-1" not in section
    assert "FAR-1" not in section
    _document(con, "NEAR-1", "20240201160000")
    assert sec_report.missing_documents(con) == []
    stored = sec_report.sec_text(con)
    stored_section = stored.split("## Missing documents")[1].split("## ")[0]
    assert "NEAR-1" not in stored_section
    assert "No Item 2.02 filing is missing a document." in stored_section
    con.close()


def test_a_holdout_document_drop_is_not_listed_as_missing() -> None:
    con = _con()
    _filing(con, "0001-24-000003", "2.02", "2024-02-01T16:30:55.000Z")
    _filing(con, "0001-24-000004", "2.02", "2024-02-01T16:30:55.000Z")
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (
            'pull_sec', 'documents accession=0001-24-000003',
            '2024-02-01', '2024-02-01', 0, 'empty', 'holdout'
        )
        """
    )
    missing = sec_report.missing_documents(con)
    assert missing == [("0001-24-000004", 1)]
    text = sec_report.sec_text(con)
    section = text.split("## Missing documents")[1].split("## ")[0]
    assert "0001-24-000003" not in section
    assert "0001-24-000004" in section
    con.close()


def test_winter_and_summer_clocks_are_equal() -> None:
    con = _con()
    _filing(con, "0000002488-19-000004", "2.02", "2019-01-29T21:19:00.000Z")
    _document(con, "0000002488-19-000004", "20190129161900")
    _filing(con, "0000002488-19-000043", "2.02", "2019-04-30T20:21:37.000Z")
    _document(con, "0000002488-19-000043", "20190430162137")
    assert sec_report.accept_gaps(con) == []
    counts = sec_report.accept_counts(con)
    assert counts.compared == 2
    assert counts.equal == 2
    text = sec_report.sec_text(con)
    section = text.split("## Acceptance")[1].split("## Missing documents")[0]
    assert "Compared 2, equal 2, different 0, unreadable 0." in section
    assert "0000002488-19-000004" not in section
    assert "0000002488-19-000043" not in section
    con.close()


def test_one_second_difference_is_listed() -> None:
    con = _con()
    _filing(con, "0000002488-19-000004", "2.02", "2019-01-29T21:19:00.000Z")
    _document(con, "0000002488-19-000004", "20190129161901")
    rows = sec_report.accept_gaps(con)
    assert len(rows) == 1
    assert rows[0].reason == "disagree"
    text = sec_report.sec_text(con)
    section = text.split("## Acceptance")[1].split("## Missing documents")[0]
    assert "Compared 1, equal 0, different 1, unreadable 0." in section
    assert "0000002488-19-000004" in section
    con.close()


def test_json_after_midnight_utc_matches_the_evening_before() -> None:
    con = _con()
    _filing(con, "0001-24-000010", "2.02", "2019-01-30T02:19:00.000Z")
    _document(con, "0001-24-000010", "20190129211900")
    assert sec_report.accept_gaps(con) == []
    text = sec_report.sec_text(con)
    section = text.split("## Acceptance")[1].split("## Missing documents")[0]
    assert "Compared 1, equal 1, different 0, unreadable 0." in section
    assert "0001-24-000010" not in section
    con.close()


def test_json_clock_converts_utc_to_new_york() -> None:
    assert sec_report.json_clock("2019-01-29T21:19:00.000Z") == "20190129161900"
    assert sec_report.json_clock("2019-04-30T20:21:37.000Z") == "20190430162137"
    assert sec_report.header_clock("20240201163055") == "20240201163055"
    assert sec_report.json_clock("not a time") is None


def test_rewrite_keeps_an_owner_note(tmp_path) -> None:
    con = _con()
    path = tmp_path / "sec.md"
    sec_report.write_sec(con, path)
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(
            "## CIK gaps\n",
            "## CIK gaps\n\nEXPLAIN (owner: fill manual)\n",
            1,
        ),
        encoding="utf-8",
    )
    sec_report.write_sec(con, path)
    rewritten = path.read_text(encoding="utf-8")
    assert rewritten.count("EXPLAIN (owner: fill manual)") == 1
    con.close()


def test_member_cik_with_404_is_listed() -> None:
    con = _con()
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES ('ZZZZ', '2011-01-03', NULL, 9, 'Not a member', 'sec_tickers')
        """
    )
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES
            ('pull_sec', 'facts cik=1', '2024-02-01', '2024-02-01', 0, 'empty', '404 no data'),
            ('pull_sec', 'facts cik=9', '2024-02-01', '2024-02-01', 0, 'empty', '404 no data')
        """
    )
    text = sec_report.sec_text(con)
    section = text.split("## 404 no data")[1]
    assert "- 1" in section
    assert "- 9" not in section
    con.execute("DELETE FROM job_log")
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES ('pull_sec', 'facts cik=1', '2024-02-01', '2024-02-01', 0, 'ok', '404 no data')
        """
    )
    older = sec_report.sec_text(con).split("## 404 no data")[1]
    assert "- 1" in older
    con.close()


def test_empty_membership_raises() -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    with pytest.raises(RuntimeError, match="no membership rows"):
        sec_report.sec_text(con)
    con.close()


def test_main_writes_sec(tmp_path, monkeypatch) -> None:
    con = _con()
    _filing(con, "0001-24-000001", "2.02", "2024-02-01T21:30:55.000Z")
    _document(con, "0001-24-000001", "20240201120000")

    def connect(name, read_only=False):
        assert name == "raw"
        assert read_only is True
        return con

    monkeypatch.setattr(config, "CHECKS_DIR", tmp_path)
    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(sys, "argv", ["v2.checks", "sec"])
    checks.main()
    text = (tmp_path / "sec.md").read_text(encoding="utf-8")
    assert "disagree" in text
    assert "- BBB" in text
