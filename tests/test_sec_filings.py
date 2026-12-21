"""Submissions JSON: files paging, forms, Item 2.02 tokens, holdout dates."""

import json
from datetime import date
from pathlib import Path

from v2 import sec_filings

FIXTURES = Path(__file__).parent / "fixtures"
CIK = 320193


def _load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_recent_keeps_8k_and_periodic_and_lists_older_files() -> None:
    payload = _load("sec_submissions_recent.json")
    filings, periodic = sec_filings.rows_from(payload, CIK)
    accessions = [row[0] for row in filings]
    assert accessions == ["0000320193-24-000006", "0000320193-24-000008"]
    assert filings[0][2] == "8-K"
    assert filings[0][3] == "2.02,9.01"
    assert filings[0][4] == date(2024, 2, 1)
    assert filings[0][6] == "2024-02-01T16:30:55.000Z"
    assert periodic == [(CIK, "0000320193-24-000007", "10-Q", date(2024, 2, 2))]
    assert sec_filings.file_names(payload) == ["CIK0000320193-submissions-001.json"]


def test_older_file_arrays_sit_at_the_top_level() -> None:
    filings, periodic = sec_filings.rows_from(_load("sec_submissions_001.json"), CIK)
    assert [row[0] for row in filings] == ["0000320193-15-000001"]
    assert periodic == [(CIK, "0000320193-15-000002", "10-K", date(2015, 1, 28))]
    assert sec_filings.file_names(_load("sec_submissions_001.json")) == []


def test_item_2_02_is_a_token_not_a_substring() -> None:
    assert sec_filings.has_item("2.02,9.01", "2.02")
    assert sec_filings.has_item("2.02", "2.02")
    assert sec_filings.has_item("9.01, 2.02", "2.02")
    assert not sec_filings.has_item("9.01", "2.02")
    assert not sec_filings.has_item("12.02", "2.02")
    assert not sec_filings.has_item("", "2.02")
    assert not sec_filings.has_item(None, "2.02")


def test_holdout_filing_date_is_not_kept() -> None:
    filings, _periodic = sec_filings.rows_from(_load("sec_submissions_recent.json"), CIK)
    assert "0000320193-26-000099" not in [row[0] for row in filings]


def test_filing_on_the_last_included_day_is_kept_and_2026_05_04_is_not() -> None:
    payload = {
        "accessionNumber": ["KEEP", "LATE-FILE", "LATE-ACCEPT"],
        "form": ["8-K", "8-K", "8-K"],
        "items": ["2.02", "2.02", "2.02"],
        "filingDate": ["2026-04-30", "2026-05-04", "2026-04-30"],
        "reportDate": ["2026-04-30", "2026-05-04", "2026-04-30"],
        "acceptanceDateTime": [
            "2026-04-30T16:00:00.000Z",
            "2026-05-04T12:00:00.000Z",
            "2026-05-04T00:30:00.000Z",
        ],
        "primaryDocument": ["a.htm", "b.htm", "c.htm"],
    }
    filings, _periodic = sec_filings.rows_from(payload, CIK)
    assert [row[0] for row in filings] == ["KEEP"]
    assert filings[0][4] == date(2026, 4, 30)


def test_holdout_acceptance_date_is_not_kept() -> None:
    payload = {
        "accessionNumber": ["H-1", "H-2", "P-1"],
        "form": ["8-K", "8-K", "10-K"],
        "items": ["2.02", "2.02", ""],
        "filingDate": ["2026-04-30", "2026-04-30", "2026-04-30"],
        "reportDate": ["2026-04-30", "2026-04-30", "2026-04-30"],
        "acceptanceDateTime": [
            "2026-05-01T00:30:00.000Z",
            "2026-04-30T16:00:00.000Z",
            "2026-05-01T00:30:00.000Z",
        ],
        "primaryDocument": ["a.htm", "b.htm", "c.htm"],
    }
    filings, periodic = sec_filings.rows_from(payload, CIK)
    assert [row[0] for row in filings] == ["H-2"]
    assert periodic == []


def test_urls_pad_the_cik_and_keep_the_file_name() -> None:
    assert sec_filings.submissions_url(CIK) == (
        "https://data.sec.gov/submissions/CIK0000320193.json"
    )
    assert sec_filings.submissions_file_url("CIK0000320193-submissions-001.json") == (
        "https://data.sec.gov/submissions/CIK0000320193-submissions-001.json"
    )
