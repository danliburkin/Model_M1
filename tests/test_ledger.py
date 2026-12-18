"""A ledger line has the commits, the snapshot and the results, and only grows."""

import json
import os
import subprocess
from pathlib import Path

import numpy as np
import pytest

from v2 import config, db, ledger


def _git(*args: str) -> str:
    env = os.environ.copy()
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    env["GIT_CONFIG_SYSTEM"] = "/dev/null"
    result = subprocess.run(
        ["git", *args],
        cwd=config.ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_record_has_the_commits_the_snapshot_and_the_results() -> None:
    con = db.connect(":memory:")
    con.execute("CREATE TABLE session (date DATE, prev_date DATE)")
    con.execute(
        """
        INSERT INTO session VALUES
            (DATE '2024-01-03', DATE '2024-01-02'),
            (DATE '2024-01-02', DATE '2024-01-01')
        """
    )
    con.execute(
        """
        CREATE TABLE sec_filing (
            accession VARCHAR,
            filing_date DATE,
            report_date DATE
        )
        """
    )
    con.execute(
        """
        INSERT INTO sec_filing VALUES
            ('a', DATE '2024-02-01', DATE '2024-05-15')
        """
    )
    con.execute("CREATE TABLE http_log (called_at TIMESTAMP, source VARCHAR)")
    con.execute(
        """
        INSERT INTO http_log VALUES
            (TIMESTAMP '2024-03-01 23:59:59', 'sec'),
            (TIMESTAMP '2024-03-02 00:01:00', 'sec')
        """
    )
    con.execute("CREATE TABLE marked (date DATE, called_at TIMESTAMP)")
    con.execute(
        """
        INSERT INTO marked VALUES
            (DATE '2024-01-03', TIMESTAMP '2024-01-04 00:30:00')
        """
    )
    con.execute("CREATE TABLE surprise (accession VARCHAR, sue DOUBLE)")
    con.execute("INSERT INTO surprise VALUES ('0001', 0.2)")
    con.execute("CREATE TABLE bare (date DATE)")
    con.execute("CREATE TABLE blank (date DATE)")
    con.execute("INSERT INTO blank VALUES (NULL)")
    con.execute("CREATE VIEW stock_day AS SELECT date FROM session")

    results = {"study": "H-V", "p": 0.04}
    line = ledger.record(con, results, {"no_bracket": 3})

    assert line["protocol_commit"] == _git(
        "log", "-1", "--format=%H", "--", "docs/protocol_v2.md"
    )
    assert line["code_commit"] == _git("rev-parse", "HEAD")
    assert line["results"] is results
    assert line["drop_counts"] == {"no_bracket": 3}
    assert line["snapshot"]["session"] == {"rows": 2, "last_date": "2024-01-03"}
    assert line["snapshot"]["sec_filing"] == {"rows": 1, "last_date": "2024-05-15"}
    assert line["snapshot"]["http_log"] == {"rows": 2, "last_date": "2024-03-02"}
    assert line["snapshot"]["marked"] == {"rows": 1, "last_date": "2024-01-04"}
    assert line["snapshot"]["surprise"] == {"rows": 1, "last_date": None}
    assert line["snapshot"]["bare"] == {"rows": 0, "last_date": None}
    assert line["snapshot"]["blank"] == {"rows": 1, "last_date": None}
    assert "stock_day" not in line["snapshot"]


def test_record_uses_an_empty_drop_count_when_none_are_given() -> None:
    con = db.connect(":memory:")
    line = ledger.record(con, {"p": 1})
    assert line["drop_counts"] == {}
    assert line["snapshot"] == {}


def test_append_never_rewrites_earlier_lines(tmp_path: Path) -> None:
    path = tmp_path / "research" / "ledger.jsonl"
    original = b'{"git_commit":"abc","stage":"stage0"}\n'
    path.parent.mkdir()
    path.write_bytes(original)

    ledger.append(path, {"results": {"p": 1}})
    after_first = path.read_bytes()
    assert after_first.startswith(original)

    ledger.append(path, {"results": {"p": 2}, "drop_counts": {"thin": 4}})
    after_second = path.read_bytes()
    assert after_second.startswith(after_first)

    lines = after_second.decode("utf-8").splitlines()
    assert lines[0] == original.decode("utf-8").rstrip("\n")
    assert json.loads(lines[1])["results"] == {"p": 1}
    assert json.loads(lines[2]) == {"drop_counts": {"thin": 4}, "results": {"p": 2}}
    assert len(lines) == 3


def test_append_stores_numpy_numbers_and_rejects_other_objects(tmp_path: Path) -> None:
    path = tmp_path / "fits.jsonl"
    ledger.append(
        path,
        {"n": np.int64(3), "r2": np.float64(0.5), "t": float("nan"), "day": None},
    )
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "day": None,
        "n": 3,
        "r2": 0.5,
        "t": None,
    }
    with pytest.raises(TypeError):
        ledger.append(path, {"bad": {1, 2}})
    assert path.read_text(encoding="utf-8").count("\n") == 1
