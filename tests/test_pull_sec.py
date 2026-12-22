"""SEC pull on fixtures: paging, Item 2.02 documents, facts, resume."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from v2 import config, db, http, pull_sec

AGENT = "Example Research research@example.com"
FIXTURES = Path(__file__).parent / "fixtures"
CIK = 320193


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 12, 0, 0)
        self.slept = []

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now = self.now + timedelta(seconds=seconds)


class Response:
    def __init__(self, payload, status_code: int = 200) -> None:
        self.status_code = status_code
        self.payload = payload
        self.text = payload if isinstance(payload, str) else ""

    def json(self):
        if isinstance(self.payload, str):
            raise ValueError("not json")
        return self.payload


class FakeGet:
    def __init__(self, pages: dict) -> None:
        self.pages = pages
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "timeout": timeout})
        if url not in self.pages:
            raise AssertionError(f"unexpected SEC request {url}")
        return Response(self.pages[url])


class Boom:
    def __call__(self, url, params=None, headers=None, timeout=None):
        raise AssertionError("a finished SEC request was sent again")


class StatusGet:
    def __init__(self, pages: dict, missing: set[str]) -> None:
        self.pages = pages
        self.missing = missing
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "timeout": timeout})
        if url in self.missing:
            return Response({"message": "missing"}, status_code=404)
        if url not in self.pages:
            raise AssertionError(f"unexpected SEC request {url}")
        return Response(self.pages[url])


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def _load_json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _load_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES ('AAPL', '2011-01-03', NULL, ?, 'Apple Inc.', 'sec_tickers')
        """,
        [CIK],
    )
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [("2015-01-27", "AAPL"), ("2024-02-01", "AAPL")],
    )
    return con


def _pages() -> dict:
    return {
        "https://data.sec.gov/submissions/CIK0000320193.json": _load_json(
            "sec_submissions_recent.json"
        ),
        "https://data.sec.gov/submissions/CIK0000320193-submissions-001.json": _load_json(
            "sec_submissions_001.json"
        ),
        (
            "https://www.sec.gov/Archives/edgar/data/320193/"
            "000032019324000006/0000320193-24-000006.txt"
        ): _load_text("sec_submission.txt"),
        (
            "https://www.sec.gov/Archives/edgar/data/320193/"
            "000032019315000001/0000320193-15-000001.txt"
        ): _load_text("sec_submission.txt"),
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json": _load_json(
            "sec_companyfacts.json"
        ),
    }


def _run(con, get, part, clock=None):
    if clock is None:
        clock = Clock()
    return pull_sec.run(con, get, AGENT, part, clock=clock, sleep=clock.sleep)


def test_filings_files_paging_stores_recent_and_older_rows() -> None:
    con = _con()
    fake = FakeGet(_pages())
    written = _run(con, fake, "filings")
    filings = con.execute(
        "SELECT accession, form, items FROM sec_filing ORDER BY accession"
    ).fetchall()
    periodic = con.execute(
        "SELECT accession, form, filing_date FROM sec_periodic ORDER BY accession"
    ).fetchall()
    urls = [call["url"] for call in fake.calls]
    assert urls == [
        "https://data.sec.gov/submissions/CIK0000320193.json",
        "https://data.sec.gov/submissions/CIK0000320193-submissions-001.json",
    ]
    assert fake.calls[0]["headers"]["User-Agent"] == AGENT
    assert filings == [
        ("0000320193-15-000001", "8-K", "2.02,9.01"),
        ("0000320193-24-000006", "8-K", "2.02,9.01"),
        ("0000320193-24-000008", "8-K", "9.01"),
    ]
    assert periodic == [
        ("0000320193-15-000002", "10-K", date(2015, 1, 28)),
        ("0000320193-24-000007", "10-Q", date(2024, 2, 2)),
    ]
    assert written == 5


def test_documents_fetch_only_item_2_02_and_parse_the_exhibit() -> None:
    con = _con()
    _run(con, FakeGet(_pages()), "filings")
    fake = FakeGet(_pages())
    written = _run(con, fake, "documents")
    rows = con.execute(
        """
        SELECT accession, acceptance_header, exhibit_type, release_date,
               parse_status, exhibit_head
        FROM sec_document
        ORDER BY accession
        """
    ).fetchall()
    urls = [call["url"] for call in fake.calls]
    assert urls == [
        (
            "https://www.sec.gov/Archives/edgar/data/320193/"
            "000032019315000001/0000320193-15-000001.txt"
        ),
        (
            "https://www.sec.gov/Archives/edgar/data/320193/"
            "000032019324000006/0000320193-24-000006.txt"
        ),
    ]
    assert rows[0][:5] == (
        "0000320193-15-000001",
        "20240201163055",
        "EX-99.1",
        date(2024, 2, 1),
        None,
    )
    assert rows[1][:5] == (
        "0000320193-24-000006",
        "20240201163055",
        "EX-99.1",
        date(2024, 2, 1),
        None,
    )
    assert "February 1, 2024" in rows[0][5]
    assert "February 1, 2024" in rows[1][5]
    assert written == 2


def test_facts_store_companyfacts_units() -> None:
    con = _con()
    fake = FakeGet(_pages())
    written = _run(con, fake, "facts")
    units = con.execute(
        "SELECT tag, unit FROM sec_fact ORDER BY tag, unit, accession"
    ).fetchall()
    assert ("EarningsPerShareDiluted", "USD/shares") in units
    assert ("EarningsPerShareDiluted", "pure") in units
    assert ("Revenues", "USD") in units
    assert ("WeightedAverageNumberOfDilutedSharesOutstanding", "shares") in units
    assert written == 4
    assert fake.calls[0]["url"].endswith("CIK0000320193.json")


def test_rerun_skips_an_ok_cik_and_accession() -> None:
    con = _con()
    clock = Clock()
    _run(con, FakeGet(_pages()), "filings", clock)
    _run(con, FakeGet(_pages()), "documents", clock)
    _run(con, FakeGet(_pages()), "facts", clock)
    assert _run(con, Boom(), "filings", clock) == 0
    assert _run(con, Boom(), "documents", clock) == 0
    assert _run(con, Boom(), "facts", clock) == 0


def test_second_sec_call_waits_the_pace() -> None:
    con = _con()
    clock = Clock()
    _run(con, FakeGet(_pages()), "filings", clock)
    assert clock.slept == [config.SEC_PACE_S]


def test_empty_user_agent_raises_before_a_request() -> None:
    con = _con()
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT"):
        pull_sec.run(con, Boom(), "  ", "filings")


def test_empty_cik_map_raises() -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    with pytest.raises(RuntimeError, match="cik_map"):
        pull_sec.run(con, Boom(), AGENT, "filings")


def test_empty_member_day_raises() -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES ('AAPL', '2011-01-03', NULL, ?, 'Apple Inc.', 'sec_tickers')
        """,
        [CIK],
    )
    with pytest.raises(RuntimeError, match="member"):
        pull_sec.run(con, Boom(), AGENT, "filings")


def test_non_member_cik_is_not_requested(capsys) -> None:
    con = _con()
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES ('ZZZZ', '2011-01-03', NULL, 999999, 'Not a member', 'sec_tickers')
        """
    )
    fake = FakeGet(_pages())
    _run(con, fake, "filings")
    urls = [call["url"] for call in fake.calls]
    assert all("0000999999" not in url for url in urls)
    assert urls[0] == "https://data.sec.gov/submissions/CIK0000320193.json"
    assert "filings ciks=1" in capsys.readouterr().out
    fake_facts = FakeGet(_pages())
    _run(con, fake_facts, "facts")
    fact_urls = [call["url"] for call in fake_facts.calls]
    assert fact_urls == [
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"
    ]
    assert "facts ciks=1" in capsys.readouterr().out


def test_document_outside_the_window_is_not_requested(capsys) -> None:
    con = _con()
    _run(con, FakeGet(_pages()), "filings")
    con.executemany(
        """
        INSERT INTO sec_filing (
            accession, cik, form, items, filing_date, report_date,
            acceptance_json, primary_document
        )
        VALUES (?, ?, '8-K', '2.02', ?, ?, ?, 'x.htm')
        """,
        [
            (
                "0000320193-11-000001",
                CIK,
                date(2011, 11, 30),
                date(2011, 11, 30),
                "2011-11-30T16:00:00.000Z",
            ),
            (
                "0000999999-24-000001",
                999999,
                date(2024, 2, 1),
                date(2024, 2, 1),
                "2024-02-01T16:00:00.000Z",
            ),
            (
                "0000320193-20-000001",
                CIK,
                date(2020, 6, 1),
                date(2020, 6, 1),
                "2020-06-01T16:00:00.000Z",
            ),
        ],
    )
    fake = FakeGet(_pages())
    written = _run(con, fake, "documents")
    urls = [call["url"] for call in fake.calls]
    assert written == 2
    assert len(urls) == 2
    assert all("0000320193-11-000001" not in url for url in urls)
    assert all("0000999999-24-000001" not in url for url in urls)
    assert all("0000320193-20-000001" not in url for url in urls)
    assert "documents=2" in capsys.readouterr().out


OTHER = 789019


def _two_members(con) -> None:
    con.execute(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES ('MSFT', '2011-01-03', NULL, ?, 'Microsoft', 'sec_tickers')
        """,
        [OTHER],
    )
    con.execute("INSERT INTO member_day (date, ticker) VALUES ('2024-02-01', 'MSFT')")


def test_filings_404_writes_no_rows_and_the_job_goes_on() -> None:
    con = _con()
    _two_members(con)
    pages = _pages()
    pages["https://data.sec.gov/submissions/CIK0000789019.json"] = _load_json(
        "sec_submissions_recent.json"
    )
    gone = "https://data.sec.gov/submissions/CIK0000320193.json"
    fake = StatusGet(pages, {gone})
    written = _run(con, fake, "filings")
    urls = [call["url"] for call in fake.calls]
    assert gone in urls
    assert "https://data.sec.gov/submissions/CIK0000789019.json" in urls
    assert con.execute("SELECT COUNT(*) FROM sec_filing WHERE cik = ?", [CIK]).fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM sec_filing WHERE cik = ?", [OTHER]).fetchone()[0] > 0
    status, note, rows = con.execute(
        "SELECT status, note, rows_written FROM job_log WHERE args = ?",
        [f"filings cik={CIK}"],
    ).fetchone()
    assert (status, note, rows) == ("empty", "404 no data", 0)
    assert written > 0
    again = StatusGet(pages, {gone})
    assert _run(con, again, "filings") == 0
    assert gone in [call["url"] for call in again.calls]


def test_facts_404_writes_no_rows_and_the_job_goes_on() -> None:
    con = _con()
    _two_members(con)
    pages = _pages()
    pages["https://data.sec.gov/api/xbrl/companyfacts/CIK0000789019.json"] = _load_json(
        "sec_companyfacts.json"
    )
    gone = "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"
    fake = StatusGet(pages, {gone})
    written = _run(con, fake, "facts")
    urls = [call["url"] for call in fake.calls]
    assert urls == [
        gone,
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0000789019.json",
    ]
    assert con.execute("SELECT COUNT(*) FROM sec_fact WHERE cik = ?", [CIK]).fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM sec_fact WHERE cik = ?", [OTHER]).fetchone()[0] == 4
    status, note = con.execute(
        "SELECT status, note FROM job_log WHERE args = ?",
        [f"facts cik={CIK}"],
    ).fetchone()
    assert (status, note) == ("empty", "404 no data")
    assert written == 4


def _holdout_pages() -> dict:
    pages = _pages()
    pages[
        "https://data.sec.gov/submissions/CIK0000320193.json"
    ] = {
        "filings": {
            "recent": {
                "accessionNumber": ["KEEP-F", "LATE-F"],
                "filingDate": ["2026-04-30", "2026-05-04"],
                "reportDate": ["2026-03-31", "2026-05-04"],
                "acceptanceDateTime": [
                    "2026-04-30T16:00:00.000Z",
                    "2026-05-04T12:00:00.000Z",
                ],
                "form": ["8-K", "8-K"],
                "items": ["2.02", "2.02"],
                "primaryDocument": ["keep.htm", "late.htm"],
            },
            "files": [],
        }
    }
    pages["https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"] = {
        "facts": {
            "us-gaap": {
                "EarningsPerShareDiluted": {
                    "units": {
                        "USD/shares": [
                            {
                                "start": "2026-01-01",
                                "end": "2026-03-28",
                                "val": 1.4,
                                "accn": "KEEP-FACT",
                                "fy": 2026,
                                "fp": "Q1",
                                "form": "10-Q",
                                "filed": "2026-04-30",
                            },
                            {
                                "start": "2026-01-01",
                                "end": "2026-03-28",
                                "val": 1.5,
                                "accn": "LATE-FACT",
                                "fy": 2026,
                                "fp": "Q1",
                                "form": "10-Q",
                                "filed": "2026-05-04",
                            },
                        ]
                    }
                }
            }
        }
    }
    pages[
        "https://www.sec.gov/Archives/edgar/data/320193/KEEPF/KEEP-F.txt"
    ] = (
        "<ACCEPTANCE-DATETIME>20260430160000\n"
        "<DOCUMENT>\n<TYPE>EX-99.1\n<TEXT>\nApril 30, 2026\n</TEXT>\n</DOCUMENT>\n"
    )
    pages[
        "https://www.sec.gov/Archives/edgar/data/320193/LATEF/LATE-F.txt"
    ] = (
        "<ACCEPTANCE-DATETIME>20260504120000\n"
        "<DOCUMENT>\n<TYPE>EX-99.1\n<TEXT>\nMay 4, 2026\n</TEXT>\n</DOCUMENT>\n"
    )
    return pages


def _holdout_con():
    con = _con()
    con.execute("INSERT INTO member_day (date, ticker) VALUES ('2026-04-30', 'AAPL')")
    return con


def test_holdout_filing_and_fact_are_not_stored() -> None:
    con = _holdout_con()
    pages = _holdout_pages()
    _run(con, FakeGet(pages), "filings")
    filings = con.execute(
        "SELECT accession, filing_date FROM sec_filing ORDER BY accession"
    ).fetchall()
    assert filings == [("KEEP-F", date(2026, 4, 30))]
    _run(con, FakeGet(pages), "facts")
    facts = con.execute(
        "SELECT accession, filed FROM sec_fact ORDER BY accession"
    ).fetchall()
    assert facts == [("KEEP-FACT", date(2026, 4, 30))]


def test_holdout_document_is_not_stored_and_the_last_included_day_is() -> None:
    con = _holdout_con()
    pages = _holdout_pages()
    con.executemany(
        """
        INSERT INTO sec_filing (
            accession, cik, form, items, filing_date, report_date,
            acceptance_json, primary_document
        )
        VALUES (?, ?, '8-K', '2.02', ?, ?, ?, 'x.htm')
        """,
        [
            (
                "KEEP-F",
                CIK,
                date(2026, 4, 30),
                date(2026, 3, 31),
                "2026-04-30T16:00:00.000Z",
            ),
            (
                "LATE-F",
                CIK,
                date(2026, 4, 30),
                date(2026, 3, 31),
                "2026-04-30T16:00:00.000Z",
            ),
        ],
    )
    written = _run(con, FakeGet(pages), "documents")
    rows = con.execute(
        "SELECT accession, acceptance_header FROM sec_document ORDER BY accession"
    ).fetchall()
    assert rows == [("KEEP-F", "20260430160000")]
    assert written == 1
    late = con.execute(
        "SELECT rows_written, status, note FROM job_log WHERE args = ?",
        ["documents accession=LATE-F"],
    ).fetchone()
    assert late == (0, "empty", "holdout")


def test_a_document_with_no_acceptance_header_is_stored() -> None:
    con = _holdout_con()
    pages = _holdout_pages()
    pages[
        "https://www.sec.gov/Archives/edgar/data/320193/NOHEAD/NOHEAD.txt"
    ] = (
        "<DOCUMENT>\n<TYPE>EX-99.1\n<TEXT>\nApril 30, 2026\n</TEXT>\n</DOCUMENT>\n"
    )
    con.execute(
        """
        INSERT INTO sec_filing (
            accession, cik, form, items, filing_date, report_date,
            acceptance_json, primary_document
        )
        VALUES ('NOHEAD', ?, '8-K', '2.02', '2026-04-30', '2026-03-31',
                '2026-04-30T16:00:00.000Z', 'x.htm')
        """,
        [CIK],
    )
    written = _run(con, FakeGet(pages), "documents")
    row = con.execute(
        """
        SELECT accession, acceptance_header, release_date, parse_status
        FROM sec_document
        """
    ).fetchone()
    assert written == 1
    assert row == ("NOHEAD", None, date(2026, 4, 30), "no_header")
    logged = con.execute(
        "SELECT rows_written, status, note FROM job_log WHERE args = ?",
        ["documents accession=NOHEAD"],
    ).fetchone()
    assert logged == (1, "ok", None)


def test_a_500_logs_error_and_the_job_tries_the_next_cik() -> None:
    con = _con()
    _two_members(con)

    class ErrorGet:
        def __init__(self) -> None:
            self.calls = []

        def __call__(self, url, params=None, headers=None, timeout=None):
            self.calls.append(url)
            return Response({"message": "down"}, status_code=500)

    bad = ErrorGet()
    with pytest.raises(RuntimeError, match="units failed"):
        _run(con, bad, "facts")
    urls = bad.calls
    assert any("CIK0000320193" in url for url in urls)
    assert any("CIK0000789019" in url for url in urls)
    logged = con.execute(
        "SELECT args, status FROM job_log ORDER BY args"
    ).fetchall()
    assert logged == [
        ("facts cik=320193", "error"),
        ("facts cik=789019", "error"),
    ]


def test_document_404_writes_no_row_and_the_job_goes_on() -> None:
    con = _con()
    _run(con, FakeGet(_pages()), "filings")
    gone = (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019315000001/0000320193-15-000001.txt"
    )
    kept = (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019324000006/0000320193-24-000006.txt"
    )
    fake = StatusGet(_pages(), {gone})
    written = _run(con, fake, "documents")
    urls = [call["url"] for call in fake.calls]
    assert urls == [gone, kept]
    stored = con.execute("SELECT accession FROM sec_document ORDER BY accession").fetchall()
    assert stored == [("0000320193-24-000006",)]
    status, note, rows = con.execute(
        "SELECT status, note, rows_written FROM job_log WHERE args = ?",
        ["documents accession=0000320193-15-000001"],
    ).fetchone()
    assert (status, note, rows) == ("empty", "404 no data", 0)
    assert written == 1


def test_progress_lines_match_stored_sec_rows(capsys) -> None:
    con = _con()
    _run(con, FakeGet(_pages()), "filings")
    filing_lines = capsys.readouterr().out.splitlines()
    assert filing_lines[0] == "pull_sec planned=1 done=0 to_pull=1"
    assert "filings ciks=1" in filing_lines
    unit = [line for line in filing_lines if " UTC pull_sec " in line][0]
    assert "received 6 filings" in unit
    assert "wrote sec_filing 3, sec_periodic 2" in unit
    assert "dropped 1 holdout" in unit
    assert con.execute("SELECT COUNT(*) FROM sec_filing").fetchone()[0] == 3
    assert con.execute("SELECT COUNT(*) FROM sec_periodic").fetchone()[0] == 2
    assert filing_lines[-1].startswith("pull_sec end ok=1 empty=0 error=0")
    _run(con, FakeGet(_pages()), "facts")
    fact_lines = capsys.readouterr().out.splitlines()
    assert "facts ciks=1" in fact_lines
    fact_unit = [line for line in fact_lines if " UTC pull_sec " in line][0]
    assert "received 6 facts" in fact_unit
    assert "wrote sec_fact 4" in fact_unit
    assert "dropped 1 holdout" in fact_unit
    assert con.execute("SELECT COUNT(*) FROM sec_fact").fetchone()[0] == 4
    _run(con, FakeGet(_pages()), "documents")
    doc_lines = capsys.readouterr().out.splitlines()
    assert "documents=2" in doc_lines
    doc_units = [line for line in doc_lines if " UTC pull_sec " in line]
    assert len(doc_units) == 2
    assert all("received 1 documents" in line for line in doc_units)
    assert all("wrote sec_document 1" in line for line in doc_units)
    assert con.execute("SELECT COUNT(*) FROM sec_document").fetchone()[0] == 2
    assert doc_lines[-1].startswith("pull_sec end ok=2 empty=0 error=0")


def test_progress_deleted_count_matches_sec_rows_removed(capsys) -> None:
    con = _con()
    _run(con, FakeGet(_pages()), "filings")
    capsys.readouterr()
    con.execute(
        """
        INSERT INTO sec_filing (accession, cik, form)
        VALUES ('EXTRA-FILING', ?, '8-K')
        """,
        [CIK],
    )
    con.execute(
        """
        INSERT INTO sec_periodic (cik, accession, form, filing_date)
        VALUES (?, 'EXTRA-PERIODIC', '10-Q', '2024-02-02')
        """,
        [CIK],
    )
    before_f = {row[0] for row in con.execute("SELECT accession FROM sec_filing").fetchall()}
    before_p = {
        row for row in con.execute("SELECT cik, accession FROM sec_periodic").fetchall()
    }
    con.execute("DELETE FROM job_log")
    _run(con, FakeGet(_pages()), "filings")
    after_f = {row[0] for row in con.execute("SELECT accession FROM sec_filing").fetchall()}
    after_p = {
        row for row in con.execute("SELECT cik, accession FROM sec_periodic").fetchall()
    }
    gone_f = len(before_f - after_f)
    gone_p = len(before_p - after_p)
    filing_unit = [
        line for line in capsys.readouterr().out.splitlines() if " UTC pull_sec " in line
    ][0]
    assert f"deleted sec_filing {gone_f}, sec_periodic {gone_p}" in filing_unit
    assert gone_f == 1
    assert gone_p == 1

    _run(con, FakeGet(_pages()), "facts")
    capsys.readouterr()
    con.execute(
        """
        INSERT INTO sec_fact (
            cik, tag, unit, start_date, end_date, accession, value, filed
        ) VALUES (?, 'Revenues', 'USD', '2020-01-01', '2020-03-31', 'EXTRA-FACT', 1, '2020-04-01')
        """,
        [CIK],
    )
    before = {
        row
        for row in con.execute(
            "SELECT cik, tag, unit, start_date, end_date, accession FROM sec_fact"
        ).fetchall()
    }
    con.execute("DELETE FROM job_log")
    _run(con, FakeGet(_pages()), "facts")
    after = {
        row
        for row in con.execute(
            "SELECT cik, tag, unit, start_date, end_date, accession FROM sec_fact"
        ).fetchall()
    }
    gone = len(before - after)
    fact_unit = [
        line for line in capsys.readouterr().out.splitlines() if " UTC pull_sec " in line
    ][0]
    assert f"deleted sec_fact {gone}" in fact_unit
    assert gone == 1


def test_progress_empty_and_error_sec_units(capsys) -> None:
    con = _con()
    gone = "https://data.sec.gov/submissions/CIK0000320193.json"
    _run(con, StatusGet(_pages(), {gone}), "filings")
    empty_lines = capsys.readouterr().out.splitlines()
    assert any(": empty," in line and "404 no data" in line for line in empty_lines)
    assert empty_lines[-1].startswith("pull_sec end ok=0 empty=1 error=0")

    class ErrorGet:
        def __call__(self, url, params=None, headers=None, timeout=None):
            return Response({"message": "down"}, status_code=500)

    with pytest.raises(RuntimeError, match="units failed"):
        _run(_con(), ErrorGet(), "facts")
    error_lines = capsys.readouterr().out.splitlines()
    assert any(": error," in line and "note " in line for line in error_lines)
    assert error_lines[-1].startswith("pull_sec end ok=0 empty=0 error=1")
