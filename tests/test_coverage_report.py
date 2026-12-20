"""coverage.md: usable and eligible counts per ticker and month."""

import sys

import pytest

from tests.coverage_db import empty_window, research

from v2 import checks, config, coverage_report, db


def test_counts_are_per_ticker_and_month(tmp_path) -> None:
    con = research()
    text = coverage_report.coverage_text(con)
    assert "Sessions 2024-01-02 through 2026-04-30." in text
    assert "Eligible means usable on at least 36 of the previous 60 sessions." in text
    assert "| AAA | 2025-01 | 1 | 1 | 1 |" in text
    assert "| AAA | 2025-02 | 2 | 1 | 2 |" in text
    assert "| AAA | 2025-03 | 1 | 1 | 0 |" in text
    assert "| BBB | 2025-02 | 1 | 0 | 0 |" in text
    assert "| QQQ | 2025-01 | 1 | 0 | 0 |" in text
    assert "| QQQ | 2025-02 | 2 | 1 | 1 |" in text
    assert "| QQQ | 2025-03 | 1 | 0 | 0 |" in text
    assert "| SPY | 2025-02 | 2 | 0 | 0 |" in text
    assert "| AAA | 4 | 3 | 3 |" in text
    assert "| BBB | 1 | 0 | 0 |" in text
    assert "| QQQ | 4 | 1 | 1 |" in text
    assert "| SPY | 4 | 0 | 0 |" in text
    assert (
        "| Ticker | days | market | no_dividend_data | trades | vwap | strike | "
        "otm | dividend_in_window |"
    ) in text
    assert "| AAA | 1 | 1 | 2 | 3 | 0 | 0 | 1 | 3 |" in text
    assert "| BBB | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |" in text
    assert "| QQQ | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 0 |" in text
    assert "| SPY | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |" in text
    assert "ZZZ" not in text
    assert "2023-12" not in text
    assert "2026-05" not in text
    assert "ZZZ" not in text
    path = coverage_report.write_coverage(con, tmp_path / "coverage.md")
    assert path.read_text(encoding="utf-8") == text
    con.close()


def test_rewrite_keeps_an_owner_note(tmp_path) -> None:
    con = research()
    path = tmp_path / "coverage.md"
    coverage_report.write_coverage(con, path)
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(
            "## Counts\n",
            "## Counts\n\nEXPLAIN (owner: thin names)\n",
            1,
        ),
        encoding="utf-8",
    )
    coverage_report.write_coverage(con, path)
    rewritten = path.read_text(encoding="utf-8")
    assert rewritten.count("EXPLAIN (owner: thin names)") == 1
    assert rewritten.index("## Counts") < rewritten.index("EXPLAIN (owner: thin names)")
    assert rewritten.index("EXPLAIN (owner: thin names)") < rewritten.index(
        "One row per ticker"
    )
    con.close()


def test_empty_window_raises() -> None:
    con = empty_window()
    with pytest.raises(RuntimeError, match="no sessions from 2024-01-02"):
        coverage_report.coverage_text(con)
    con.close()


def test_main_writes_coverage(tmp_path, monkeypatch) -> None:
    con = research()

    def connect(name, read_only=False):
        assert name == "research"
        assert read_only is True
        return con

    monkeypatch.setattr(config, "CHECKS_DIR", tmp_path)
    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(sys, "argv", ["v2.checks", "coverage"])
    checks.main()
    text = (tmp_path / "coverage.md").read_text(encoding="utf-8")
    assert "| AAA | 2025-02 | 2 | 1 | 2 |" in text
