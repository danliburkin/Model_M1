"""Header parse, EX-99 text with tags removed, and the release date."""

from datetime import date
from pathlib import Path

from v2 import config, sec_documents

FIXTURES = Path(__file__).parent / "fixtures"


def _text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _exhibit(body: str) -> str:
    return (
        "<ACCEPTANCE-DATETIME>20240201163055\n"
        "<DOCUMENT>\n<TYPE>EX-99.1\n<TEXT>\n"
        + body
        + "\n</TEXT>\n</DOCUMENT>\n"
    )


def test_header_and_release_date_come_from_the_ex99_exhibit() -> None:
    header, exhibit, released, status, head = sec_documents.parse_submission(
        _text("sec_submission.txt")
    )
    assert header == "20240201163055"
    assert exhibit == "EX-99.1"
    assert released == date(2024, 2, 1)
    assert status is None
    assert "February 1, 2024" in head
    assert "  " not in head


def test_cover_date_is_ignored_because_the_first_ex99_is_used() -> None:
    _header, _exhibit_type, released, _status, _head = sec_documents.parse_submission(
        _text("sec_submission.txt")
    )
    assert released != date(2024, 1, 15)


def test_missing_month_date_is_unreadable() -> None:
    header, exhibit, released, status, head = sec_documents.parse_submission(
        _text("sec_submission_unreadable.txt")
    )
    assert header == "20240301120000"
    assert exhibit == "EX-99.1"
    assert released is None
    assert status == config.PARSE_UNREADABLE
    assert head is not None
    assert "No calendar date" in head


def test_date_after_the_opening_window_is_unreadable() -> None:
    body = "x" * config.RELEASE_TEXT_CHARS + " February 1, 2024"
    _header, exhibit, released, status, _head = sec_documents.parse_submission(
        _exhibit(body)
    )
    assert exhibit == "EX-99.1"
    assert released is None
    assert status == config.PARSE_UNREADABLE


def test_spaces_are_collapsed_before_the_opening_window() -> None:
    body = "x" + (" " * 4000) + "February 1, 2024"
    _header, _exhibit_type, released, status, head = sec_documents.parse_submission(
        _exhibit(body)
    )
    assert released == date(2024, 2, 1)
    assert status is None
    assert head == "x February 1, 2024"


def test_no_acceptance_header_is_stored_with_that_status() -> None:
    text = (
        "<DOCUMENT>\n<TYPE>EX-99.1\n<TEXT>\nFebruary 1, 2024\n</TEXT>\n</DOCUMENT>\n"
    )
    header, exhibit, released, status, head = sec_documents.parse_submission(text)
    assert header is None
    assert exhibit == "EX-99.1"
    assert released == date(2024, 2, 1)
    assert status == config.PARSE_NO_HEADER
    assert "February 1, 2024" in head


def test_no_ex99_is_unreadable() -> None:
    text = (
        "<ACCEPTANCE-DATETIME>20240201163055\n"
        "<DOCUMENT>\n<TYPE>8-K\n<TEXT>February 1, 2024</TEXT>\n</DOCUMENT>\n"
    )
    header, exhibit, released, status, head = sec_documents.parse_submission(text)
    assert header == "20240201163055"
    assert exhibit is None
    assert released is None
    assert status == config.PARSE_UNREADABLE
    assert head is None


def test_nvidia_abbreviated_date_skips_the_quarter_end() -> None:
    body = (
        "SANTA CLARA, Calif.—Feb. 21, 2024―NVIDIA (NASDAQ: NVDA) today reported "
        "revenue for the fourth quarter ended January 28, 2024"
    )
    _header, _exhibit_type, released, status, _head = sec_documents.parse_submission(
        _exhibit(body)
    )
    assert released == date(2024, 2, 21)
    assert status is None


def test_ended_date_is_skipped_and_the_next_date_is_kept() -> None:
    body = "quarter ended December 30, 2023. February 1, 2024."
    _header, _exhibit_type, released, status, _head = sec_documents.parse_submission(
        _exhibit(body)
    )
    assert released == date(2024, 2, 1)
    assert status is None


def test_september_abbreviation_with_a_period() -> None:
    _header, _exhibit_type, released, status, _head = sec_documents.parse_submission(
        _exhibit("Sept. 5, 2024")
    )
    assert released == date(2024, 9, 5)
    assert status is None


def test_abbreviated_month_without_a_period() -> None:
    _header, _exhibit_type, released, _status, _head = sec_documents.parse_submission(
        _exhibit("Feb 21, 2024")
    )
    assert released == date(2024, 2, 21)


def test_a_16_character_gap_after_ended_is_skipped() -> None:
    body = "ended" + ("." * 15) + " January 28, 2024. February 1, 2024."
    _header, _exhibit_type, released, status, _head = sec_documents.parse_submission(
        _exhibit(body)
    )
    assert released == date(2024, 2, 1)
    assert status is None


def test_as_of_and_ending_dates_are_skipped() -> None:
    body = "as of March 1, 2024. quarter ending April 2, 2024. May 3, 2024."
    _header, _exhibit_type, released, status, _head = sec_documents.parse_submission(
        _exhibit(body)
    )
    assert released == date(2024, 5, 3)
    assert status is None


def test_exhibit_head_keeps_the_first_5000_collapsed_characters() -> None:
    body = "February 1, 2024 " + ("y" * 6000)
    _header, _exhibit_type, released, _status, head = sec_documents.parse_submission(
        _exhibit(body)
    )
    assert released == date(2024, 2, 1)
    assert len(head) == config.EXHIBIT_HEAD_CHARS
    assert head.startswith("February 1, 2024 ")


def test_document_url_drops_cik_padding_and_accession_dashes() -> None:
    url = sec_documents.document_url(320193, "0000320193-24-000006")
    assert url == (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019324000006/0000320193-24-000006.txt"
    )
