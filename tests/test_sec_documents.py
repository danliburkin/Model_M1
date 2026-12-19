"""Header parse, EX-99 text with tags removed, and the release date."""

from datetime import date
from pathlib import Path

from v2 import config, sec_documents

FIXTURES = Path(__file__).parent / "fixtures"


def _text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_header_and_release_date_come_from_the_ex99_exhibit() -> None:
    header, exhibit, released, status = sec_documents.parse_submission(
        _text("sec_submission.txt")
    )
    assert header == "20240201163055"
    assert exhibit == "EX-99.1"
    assert released == date(2024, 2, 1)
    assert status is None


def test_cover_date_is_ignored_because_the_first_ex99_is_used() -> None:
    _header, _exhibit, released, _status = sec_documents.parse_submission(
        _text("sec_submission.txt")
    )
    assert released != date(2024, 1, 15)


def test_missing_month_date_is_unreadable() -> None:
    header, exhibit, released, status = sec_documents.parse_submission(
        _text("sec_submission_unreadable.txt")
    )
    assert header == "20240301120000"
    assert exhibit == "EX-99.1"
    assert released is None
    assert status == config.PARSE_UNREADABLE


def test_date_after_the_opening_window_is_unreadable() -> None:
    body = "x" * config.RELEASE_TEXT_CHARS + " February 1, 2024"
    text = (
        "<ACCEPTANCE-DATETIME>20240201163055\n"
        "<DOCUMENT>\n<TYPE>EX-99.1\n<TEXT>\n"
        + body
        + "\n</TEXT>\n</DOCUMENT>\n"
    )
    _header, exhibit, released, status = sec_documents.parse_submission(text)
    assert exhibit == "EX-99.1"
    assert released is None
    assert status == config.PARSE_UNREADABLE


def test_no_ex99_is_unreadable() -> None:
    text = (
        "<ACCEPTANCE-DATETIME>20240201163055\n"
        "<DOCUMENT>\n<TYPE>8-K\n<TEXT>February 1, 2024</TEXT>\n</DOCUMENT>\n"
    )
    header, exhibit, released, status = sec_documents.parse_submission(text)
    assert header == "20240201163055"
    assert exhibit is None
    assert released is None
    assert status == config.PARSE_UNREADABLE


def test_document_url_drops_cik_padding_and_accession_dashes() -> None:
    url = sec_documents.document_url(320193, "0000320193-24-000006")
    assert url == (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019324000006/0000320193-24-000006.txt"
    )
