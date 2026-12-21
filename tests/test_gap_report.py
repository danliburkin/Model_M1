"""gaps.md: members with missing stock or option bars during membership."""

import sys

import pytest

from tests.gap_db import empty_members, raw, three_option_gaps

from v2 import checks, config, db, gap_report


def test_missing_stock_and_option_bars_are_listed() -> None:
    con = raw()
    text = gap_report.gaps_text(con)
    assert "| BBB | 1 | 0 | 1 | 2024-01-02 | 2024-01-02 |" in text
    alpaca = text.split("## Alpaca stock bars")[1].split("## Tiingo")[0]
    tiingo = text.split("## Tiingo stock bars")[1].split("## Option")[0]
    option = text.split("## Option bars")[1]
    assert "| AAA |" not in alpaca
    assert "| CCC |" not in alpaca
    assert "| QQQ | 3 | 0 | 3 | 2023-01-03 | 2024-01-03 |" in alpaca
    assert "| SPY | 3 | 0 | 3 | 2023-01-03 | 2024-01-03 |" in alpaca
    assert "| BBB |" not in tiingo
    assert "| AAA |" not in tiingo
    assert "| QQQ | 4 | 0 | 4 | 2012-01-03 | 2024-01-03 |" in tiingo
    assert "| CCC | 2 | 0 | 2 | 2 | 2024-01-02 | 2024-01-03 |" in option
    assert "| AAA | 2 | 1 | 1 | 1 | 2024-01-03 | 2024-01-03 |" in option
    assert "| BBB |" not in option
    assert "| QQQ | 2 | 0 | 2 | 2 | 2024-01-02 | 2024-01-03 |" in option
    con.close()


def test_an_option_bar_on_one_of_two_member_days_lists_one_missing() -> None:
    con = raw()
    option = gap_report.gaps_text(con).split("## Option bars")[1]
    assert "| AAA | 2 | 1 | 1 | 1 | 2024-01-03 | 2024-01-03 |" in option
    con.close()


def test_a_run_of_three_missing_option_sessions_is_reported_as_3() -> None:
    con = three_option_gaps()
    option = gap_report.gaps_text(con).split("## Option bars")[1]
    assert "| DDD | 3 | 0 | 3 | 3 | 2024-01-02 | 2024-01-04 |" in option
    con.close()


def test_a_complete_name_is_absent(tmp_path) -> None:
    con = raw()
    path = gap_report.write_gaps(con, tmp_path / "gaps.md")
    text = path.read_text(encoding="utf-8")
    assert text == gap_report.gaps_text(con)
    assert "No missing bars." not in text.split("## Alpaca stock bars")[1].split("##")[0]
    con.close()


def test_rewrite_keeps_an_owner_note(tmp_path) -> None:
    con = raw()
    path = tmp_path / "gaps.md"
    gap_report.write_gaps(con, path)
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(
            "## Alpaca stock bars\n",
            "## Alpaca stock bars\n\nEXPLAIN (owner: alias later)\n",
            1,
        ),
        encoding="utf-8",
    )
    gap_report.write_gaps(con, path)
    rewritten = path.read_text(encoding="utf-8")
    assert rewritten.count("EXPLAIN (owner: alias later)") == 1
    assert rewritten.index("## Alpaca stock bars") < rewritten.index(
        "EXPLAIN (owner: alias later)"
    )
    con.close()


def test_empty_and_error_units_are_listed() -> None:
    con = raw()
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES
            ('pull_stocks', 'ticker=BBB raw', '2024-02-01', '2024-02-01', 0, 'empty', NULL),
            ('pull_sec', 'filings cik=1', '2024-02-01', '2024-02-01', 0, 'error', 'HTTP 500')
        """
    )
    text = gap_report.gaps_text(con)
    section = text.split("## Empty and error units")[1]
    assert "| pull_stocks | ticker=BBB raw | empty |" in section
    assert "| pull_sec | filings cik=1 | error | HTTP 500 |" in section
    con.close()


def test_empty_membership_raises() -> None:
    con = empty_members()
    with pytest.raises(RuntimeError, match="no membership rows"):
        gap_report.gaps_text(con)
    con.close()


def test_main_writes_gaps(tmp_path, monkeypatch) -> None:
    con = raw()

    def connect(name, read_only=False):
        assert name == "raw"
        assert read_only is True
        return con

    monkeypatch.setattr(config, "CHECKS_DIR", tmp_path)
    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(sys, "argv", ["v2.checks", "gaps"])
    checks.main()
    text = (tmp_path / "gaps.md").read_text(encoding="utf-8")
    assert "| BBB | 1 | 0 | 1 | 2024-01-02 | 2024-01-02 |" in text
