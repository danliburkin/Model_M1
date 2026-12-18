"""SEC ticker rows and the manual file: the manual dates win on overlap."""

from datetime import date

import pytest

from v2 import cik_rows, config

HEADER = "ticker,valid_from,valid_to,cik,company,note\n"
AAPL = {
    "cik_str": "320193",
    "ticker": "aapl",
    "title": "Apple Inc.",
}
MSFT = {
    "cik_str": 789019,
    "ticker": "MSFT",
    "title": "Microsoft Corporation",
}


def _write(path, body: str) -> None:
    path.write_text(HEADER + body, encoding="utf-8")


def _sec() -> list[tuple]:
    # The later AAPL row wins. "aapl" and "AAPL" are the same ticker.
    payload = {
        "0": {"cik_str": 1, "ticker": "AAPL", "title": "Wrong"},
        "1": AAPL,
        "2": MSFT,
        "3": {"cik_str": 1, "ticker": "OLD", "title": "Old SEC"},
        "4": {"cik_str": 2, "ticker": "FULL", "title": "Full SEC"},
    }
    return cik_rows.parse_sec(payload)


def _rows(tmp_path, body: str) -> list[tuple]:
    path = tmp_path / "cik_manual.csv"
    _write(path, body)
    return cik_rows.resolve(_sec(), cik_rows.read_manual(path))


def _ticker(rows, ticker: str) -> list[tuple]:
    return [row for row in rows if row[0] == ticker]


def test_manual_file_overrides_overlapping_dates(tmp_path) -> None:
    rows = _rows(
        tmp_path,
        "AAPL,2018-01-01,2018-12-31,111111,Apple Manual,overlap\n"
        "OLD,2015-01-01,,222222,Old Manual,open end\n"
        "FULL,2011-01-03,,333333,Full Manual,replaces the sec row\n"
        "FB,2012-05-18,2022-06-08,1326801,Meta Platforms Inc.,not in the sec file\n",
    )
    assert _ticker(rows, "AAPL") == [
        ("AAPL", config.MEMBER_START, date(2017, 12, 31), 320193, "Apple Inc.", "sec_tickers"),
        ("AAPL", date(2018, 1, 1), date(2018, 12, 31), 111111, "Apple Manual", "manual"),
        ("AAPL", date(2019, 1, 1), None, 320193, "Apple Inc.", "sec_tickers"),
    ]
    assert _ticker(rows, "OLD") == [
        ("OLD", config.MEMBER_START, date(2014, 12, 31), 1, "Old SEC", "sec_tickers"),
        ("OLD", date(2015, 1, 1), None, 222222, "Old Manual", "manual"),
    ]
    assert _ticker(rows, "FULL") == [
        ("FULL", config.MEMBER_START, None, 333333, "Full Manual", "manual"),
    ]
    assert _ticker(rows, "FB") == [
        ("FB", date(2012, 5, 18), date(2022, 6, 8), 1326801, "Meta Platforms Inc.", "manual"),
    ]
    assert _ticker(rows, "MSFT") == [
        ("MSFT", config.MEMBER_START, None, 789019, "Microsoft Corporation", "sec_tickers"),
    ]


def test_header_only_manual_leaves_the_sec_row(tmp_path) -> None:
    path = tmp_path / "cik_manual.csv"
    _write(path, "")
    rows = cik_rows.resolve(
        cik_rows.parse_sec({"0": AAPL}),
        cik_rows.read_manual(path),
    )
    assert rows == [
        ("AAPL", config.MEMBER_START, None, 320193, "Apple Inc.", "sec_tickers"),
    ]


def test_overlapping_manual_rows_raise(tmp_path) -> None:
    path = tmp_path / "cik_manual.csv"
    _write(
        path,
        "AAPL,2018-01-01,2018-12-31,1,One,a\n"
        "AAPL,2018-06-01,2019-01-01,2,Two,b\n",
    )
    with pytest.raises(RuntimeError, match="overlap for AAPL"):
        cik_rows.resolve([], cik_rows.read_manual(path))


def test_manual_file_must_have_the_named_columns(tmp_path) -> None:
    path = tmp_path / "cik_manual.csv"
    path.write_text("ticker,cik\nAAPL,1\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="valid_from"):
        cik_rows.read_manual(path)
