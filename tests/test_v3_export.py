"""Export queries stop before the holdout, finished files are kept, a changed commit stops the export."""

import os
import stat
import sys
from pathlib import Path

import pytest

from v3 import config, export


def _fake_dolt(folder: Path, commit: str) -> Path:
    bindir = folder / "bin"
    bindir.mkdir()
    script = bindir / "dolt"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "query = sys.argv[sys.argv.index('-q') + 1]\n"
        "if 'dolt_commit' in query or 'commit_hash' in query:\n"
        f"    print('commit_hash')\n    print('{commit}')\n"
        "else:\n"
        "    print('date,act_symbol')\n"
        "    print('2024-01-02,AAA')\n",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return bindir


def test_second_export_keeps_files_and_changed_commit_stops(tmp_path, monkeypatch):
    data = tmp_path / "data"
    root = tmp_path / "dolt"
    for name in ("options", "stocks", "earnings"):
        (root / name).mkdir(parents=True)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "DOLT_ROOT", root)
    monkeypatch.setattr(config, "OPTION_FIRST_MONTH", __import__("datetime").date(2024, 1, 1))
    monkeypatch.setattr(config, "OPTION_LAST_MONTH", __import__("datetime").date(2024, 1, 1))
    bindir = _fake_dolt(tmp_path, "aaa")
    old_path = os.environ["PATH"]
    os.environ["PATH"] = str(bindir) + os.pathsep + old_path
    monkeypatch.setattr(sys, "argv", ["v3"])
    try:
        export.main()
        kept = data / "ohlcv.csv.gz"
        before = kept.read_bytes()
        export.main()
        assert kept.read_bytes() == before

        bindir.joinpath("dolt").write_text(
            bindir.joinpath("dolt").read_text(encoding="utf-8").replace("aaa", "bbb"),
            encoding="utf-8",
        )
        with pytest.raises(RuntimeError, match="Dolt clone changed"):
            export.main()
    finally:
        os.environ["PATH"] = old_path


def test_export_queries_stop_before_holdout():
    for name in ("option_month.sql", "ohlcv.sql", "earnings_calendar.sql", "eps_estimate.sql"):
        assert "AND date < '2026-05-01'" in export.read_sql(name)
    for name in ("split.sql", "dividend.sql"):
        assert "AND ex_date < '2026-05-01'" in export.read_sql(name)
    assert "AND c.date < '2026-05-01'" in export.read_sql("eps_history.sql")
