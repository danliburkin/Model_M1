"""Membership spot-check: 15 changes, one per year, announcement column empty."""

import sys
from datetime import date

from v2 import checks, config

# First package change of each year. The owner compares these with Nasdaq.
EXPECTED = (
    (2012, date(2012, 1, 9), ("MNST",), ("HANS",)),
    (2013, date(2013, 1, 15), ("STRZA",), ("LMCA",)),
    (2014, date(2014, 4, 3), ("GOOGL",), ()),
    (2015, date(2015, 3, 23), ("WBA",), ("EQIX",)),
    (2016, date(2016, 2, 22), ("CSX",), ("KLAC",)),
    (2017, date(2017, 2, 7), ("JBHT",), ("NXPI",)),
    (2018, date(2018, 2, 27), ("BKNG",), ("PCLN",)),
    (2019, date(2019, 11, 5), ("NLOK", "TCOM"), ("CTRP", "SYMC")),
    (2020, date(2020, 4, 20), ("DXCM",), ("AAL",)),
    (2021, date(2021, 7, 21), ("HON",), ("ALXN",)),
    (2022, date(2022, 1, 24), ("ODFL",), ("PTON",)),
    (2023, date(2023, 6, 7), ("GEHC",), ("FISV",)),
    (2024, date(2024, 3, 18), ("LIN",), ("SPLK",)),
    (2025, date(2025, 5, 19), ("SHOP",), ("MDB",)),
    (2026, date(2026, 1, 5), ("VSNT",), ()),
)


def test_one_change_per_year() -> None:
    rows = checks.spot_checks()
    assert len(rows) == config.MEMBERSHIP_SPOT_CHECKS == 15
    assert [row.year for row in rows] == list(range(2012, 2027))
    assert [
        (row.year, row.effective, row.added, row.removed) for row in rows
    ] == list(EXPECTED)


def test_announcement_column_is_empty(tmp_path) -> None:
    path = checks.write_membership(tmp_path / "membership.md")
    text = path.read_text(encoding="utf-8")
    notes = checks.saved_notes(text)
    assert "Nasdaq announcement" in text
    assert len(notes) == 15
    assert set(notes.values()) == {""}
    assert "| 2012 | 2012-01-09 | MNST | HANS |  |" in text
    assert "| 2026 | 2026-01-05 | VSNT |  |  |" in text


def test_rerun_keeps_a_filled_announcement(tmp_path) -> None:
    path = checks.write_membership(tmp_path / "membership.md")
    text = path.read_text(encoding="utf-8")
    filled = text.replace(
        "| 2012 | 2012-01-09 | MNST | HANS |  |",
        "| 2012 | 2012-01-09 | MNST | HANS | filled by owner |",
    )
    path.write_text(filled, encoding="utf-8")
    checks.write_membership(path)
    notes = checks.saved_notes(path.read_text(encoding="utf-8"))
    assert notes[("2012", "2012-01-09")] == "filled by owner"
    assert notes[("2026", "2026-01-05")] == ""


def test_main_writes_membership(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "CHECKS_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["v2.checks", "membership"])
    checks.main()
    text = (tmp_path / "membership.md").read_text(encoding="utf-8")
    assert len(checks.saved_notes(text)) == 15
