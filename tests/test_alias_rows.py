"""ticker_alias rows and the date segments a stock pull requests."""

from datetime import date

import pytest

from v2 import alias_rows, config, db


HEADER = ",".join(config.ALIAS_COLUMNS) + "\n"


def _csv(tmp_path, body: str):
    path = tmp_path / "ticker_alias.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def test_blank_valid_to_is_open_and_symbols_are_normalized(tmp_path) -> None:
    path = _csv(tmp_path, "fb,Alpaca,2023-06-03,meta,,rename\n")
    rows = alias_rows.read_aliases(path)
    assert rows == [("FB", "alpaca", date(2023, 6, 3), "META", None, "rename")]


def test_header_only_file_has_no_rows(tmp_path) -> None:
    assert alias_rows.read_aliases(_csv(tmp_path, "")) == []


def test_segments_leave_gaps_on_the_member_symbol() -> None:
    rows = [("FB", "alpaca", date(2023, 6, 1), "META", date(2023, 6, 2), "mid")]
    parts = alias_rows.segments(rows, "FB", "alpaca", date(2023, 5, 30), date(2023, 6, 5))
    assert parts == [
        ("FB", date(2023, 5, 30), date(2023, 5, 31)),
        ("META", date(2023, 6, 1), date(2023, 6, 2)),
        ("FB", date(2023, 6, 3), date(2023, 6, 5)),
    ]


def test_open_alias_runs_through_the_window() -> None:
    rows = [("FB", "alpaca", date(2023, 6, 3), "META", None, None)]
    parts = alias_rows.segments(rows, "FB", "alpaca", date(2023, 6, 1), date(2023, 6, 5))
    assert parts == [
        ("FB", date(2023, 6, 1), date(2023, 6, 2)),
        ("META", date(2023, 6, 3), date(2023, 6, 5)),
    ]


def test_other_source_and_a_range_outside_the_window_are_ignored() -> None:
    rows = [
        ("FB", "tiingo", date(2023, 1, 1), "ZZZ", None, None),
        ("FB", "alpaca", date(2020, 1, 1), "META", date(2020, 12, 31), None),
    ]
    parts = alias_rows.segments(rows, "FB", "alpaca", date(2023, 6, 1), date(2023, 6, 5))
    assert parts == [("FB", date(2023, 6, 1), date(2023, 6, 5))]


def test_overlapping_rows_raise(tmp_path) -> None:
    path = _csv(
        tmp_path,
        "AA,alpaca,2023-01-01,BB,2023-06-01,one\n"
        "AA,alpaca,2023-06-01,CC,,two\n",
    )
    with pytest.raises(RuntimeError, match="overlap"):
        alias_rows.read_aliases(path)


def test_write_replaces_the_table(tmp_path) -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    first = _csv(tmp_path, "OLD,alpaca,2020-01-01,ZZ,,gone\n")
    alias_rows.write_aliases(con, alias_rows.read_aliases(first))
    second = _csv(tmp_path, "FB,alpaca,2023-06-03,META,,rename\n")
    alias_rows.write_aliases(con, alias_rows.read_aliases(second))
    found = con.execute(
        """
        SELECT member_symbol, source, valid_from, query_symbol, valid_to, note
        FROM ticker_alias
        """
    ).fetchall()
    assert found == [("FB", "alpaca", date(2023, 6, 3), "META", None, "rename")]
