"""reused.md: member years whose mapped CIK filed no periodic report."""

import sys

import pytest

from v2 import checks, config, db, reused_report


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [
            ("2023-06-01", "AAA"),
            ("2024-06-03", "AAA"),
            ("2024-06-03", "BBB"),
            ("2024-06-03", "CCC"),
        ],
    )
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES
            ('AAA', '2011-01-03', NULL, 1, 'AAA Inc', 'manual'),
            ('BBB', '2011-01-03', NULL, 2, 'BBB NV', 'manual')
        """
    )
    return con


def _periodic(con, cik, accession, form, filing_date) -> None:
    con.execute(
        """
        INSERT INTO sec_periodic (cik, accession, form, filing_date)
        VALUES (?, ?, ?, ?)
        """,
        [cik, accession, form, filing_date],
    )


def test_a_year_with_no_periodic_filing_is_listed() -> None:
    con = _con()
    _periodic(con, 1, "0001-23-000001", "10-K", "2023-02-15")
    _periodic(con, 2, "0002-24-000001", "20-F", "2024-03-20")
    rows = reused_report.reused_rows(con)
    assert [(row.ticker, row.year, row.cik) for row in rows] == [("AAA", 2024, 1)]
    text = reused_report.reused_text(con)
    assert "| AAA | 2024 | 1 | 1 |" in text
    assert "| BBB |" not in text.split("## Years with no periodic filing")[1]
    con.close()


def test_a_20f_filer_with_one_filing_a_year_is_not_listed() -> None:
    con = _con()
    _periodic(con, 1, "0001-23-000001", "10-K", "2023-02-15")
    _periodic(con, 1, "0001-24-000001", "10-Q", "2024-05-01")
    _periodic(con, 2, "0002-24-000001", "20-F", "2024-03-20")
    rows = reused_report.reused_rows(con)
    assert rows == []
    text = reused_report.reused_text(con)
    assert "No reused or wrongly mapped ticker-year." in text
    con.close()


def test_the_cik_is_the_one_mapped_on_the_membership_day() -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [("2013-01-02", "LMCA"), ("2013-06-03", "LMCA")],
    )
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES
            ('LMCA', '2011-01-03', '2013-01-11', 10, 'Old Liberty', 'manual'),
            ('LMCA', '2013-01-14', NULL, 11, 'New Liberty', 'manual')
        """
    )
    _periodic(con, 10, "0010-13-000001", "10-K", "2013-02-28")
    rows = reused_report.reused_rows(con)
    assert [(row.ticker, row.year, row.cik, row.days) for row in rows] == [
        ("LMCA", 2013, 11, 1)
    ]
    con.close()


def test_known_tickers_are_listed_even_when_they_do_not_fail() -> None:
    con = _con()
    _periodic(con, 1, "0001-23-000001", "10-K", "2023-02-15")
    _periodic(con, 1, "0001-24-000001", "10-Q", "2024-05-01")
    _periodic(con, 2, "0002-24-000001", "20-F", "2024-03-20")
    text = reused_report.reused_text(con)
    known = text.split("## Known cases")[1].split("## Years")[0]
    for ticker in config.REUSED_TICKERS:
        assert f"| {ticker} | none |" in known
    con.close()


def test_unmapped_member_is_not_listed() -> None:
    con = _con()
    _periodic(con, 1, "0001-23-000001", "10-K", "2023-02-15")
    _periodic(con, 1, "0001-24-000001", "10-Q", "2024-05-01")
    _periodic(con, 2, "0002-24-000001", "20-F", "2024-03-20")
    text = reused_report.reused_text(con)
    assert "CCC" not in text
    con.close()


def test_rewrite_keeps_an_owner_note(tmp_path) -> None:
    con = _con()
    path = tmp_path / "reused.md"
    reused_report.write_reused(con, path)
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(
            "## Known cases\n",
            "## Known cases\n\nEXPLAIN (owner: LMCA dates)\n",
            1,
        ),
        encoding="utf-8",
    )
    reused_report.write_reused(con, path)
    rewritten = path.read_text(encoding="utf-8")
    assert rewritten.count("EXPLAIN (owner: LMCA dates)") == 1
    con.close()


def test_empty_membership_raises() -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    with pytest.raises(RuntimeError, match="no membership rows"):
        reused_report.reused_text(con)
    con.close()


def test_empty_cik_map_raises() -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute("INSERT INTO member_day (date, ticker) VALUES ('2024-06-03', 'AAA')")
    with pytest.raises(RuntimeError, match="no cik_map rows"):
        reused_report.reused_text(con)
    con.close()


def test_main_writes_reused(tmp_path, monkeypatch) -> None:
    con = _con()
    _periodic(con, 1, "0001-23-000001", "10-K", "2023-02-15")
    _periodic(con, 2, "0002-24-000001", "20-F", "2024-03-20")

    def connect(name, read_only=False):
        assert name == "raw"
        assert read_only is True
        return con

    monkeypatch.setattr(config, "CHECKS_DIR", tmp_path)
    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(sys, "argv", ["v2.checks", "reused"])
    checks.main()
    text = (tmp_path / "reused.md").read_text(encoding="utf-8")
    assert "| AAA | 2024 | 1 | 1 |" in text
    assert "| LMCA | none |" in text
