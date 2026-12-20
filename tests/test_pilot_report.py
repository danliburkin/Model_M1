"""pilot.md: the median member, coverage, smiles and the filter counts."""

import sys

from tests.pilot_db import research

from v2 import checks, config, db, pilot_report


def test_report_names_the_median_and_the_counts(tmp_path) -> None:
    con = research()
    text = pilot_report.pilot_text(con)
    assert "Median member CCC, index 1 of 3 members on 2025-01-31" in text
    assert "That member's January dollar volume is 20.00." in text
    assert "Tickers: AAPL, MSFT, NVDA, QQQ, SPY, CCC." in text
    assert "| AAPL | 3 | 0 | 0.000 |" in text
    assert "| CCC | 3 | 2 | 0.667 |" in text
    assert (
        "| CCC | 2025-03-21 | 2 | 13 | 1 | 1 | 0 | 0 | 1 | 1 |" in text
    )
    assert "| CCC | 2025-04-17 | 1 | 4 | 0 | 0 | 1 | 0 | 0 | 0 |" in text
    assert "| CCC | 2025-05-16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |" in text
    assert "Expiries with a dividend in the window: CCC 2025-03-21." in text
    assert "| CCC | kept | 2 |" in text
    assert "| CCC | no_bracket | 1 |" in text
    assert "| CCC | 2025-02-06 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |" in text
    assert "| CCC | 2025-03-21 | 0 | 1 | 0 | 1 | 1 | 1 | 1 |" in text
    assert "| CCC | 2025-02-10 | root_symbol | 1 |" in text
    assert "2025-02-09" not in text
    assert "2025-06-29" not in text
    assert "ZZZ" not in text
    path = pilot_report.write_pilot(con, tmp_path / "pilot.md")
    assert path.read_text(encoding="utf-8") == text
    con.close()


def test_rewrite_keeps_an_owner_note(tmp_path) -> None:
    con = research()
    path = tmp_path / "pilot.md"
    pilot_report.write_pilot(con, path)
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace(
            "## Usable share\n",
            "## Usable share\n\nEXPLAIN (owner: thin)\n",
            1,
        ),
        encoding="utf-8",
    )
    pilot_report.write_pilot(con, path)
    rewritten = path.read_text(encoding="utf-8")
    assert rewritten.count("EXPLAIN (owner: thin)") == 1
    assert rewritten.index("## Usable share") < rewritten.index("EXPLAIN (owner: thin)")
    assert rewritten.index("EXPLAIN (owner: thin)") < rewritten.index("Usable means")
    con.close()


def test_main_writes_pilot(tmp_path, monkeypatch) -> None:
    con = research()

    def connect(name, read_only=False):
        assert name == "research"
        assert read_only is True
        return con

    monkeypatch.setattr(config, "CHECKS_DIR", tmp_path)
    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(sys, "argv", ["v2.checks", "pilot"])
    checks.main()
    text = (tmp_path / "pilot.md").read_text(encoding="utf-8")
    assert "Median member CCC, index 1 of 3" in text
