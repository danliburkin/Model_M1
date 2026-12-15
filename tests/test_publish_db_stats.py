"""Statistics publisher: counts only, and git push stays on a clean main."""

from __future__ import annotations

import subprocess
from pathlib import Path

import duckdb
import pytest

import scripts.publish_db_stats as publisher
import settings


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=cwd, check=True, text=True, capture_output=True
    )
    return result.stdout


def init_pair(tmp_path: Path) -> tuple[Path, Path]:
    origin = tmp_path / "origin.git"
    local = tmp_path / "local"
    origin.mkdir()
    local.mkdir()
    git(origin, "init", "--bare", "-b", "main")
    git(local, "init", "-b", "main")
    git(local, "config", "user.email", "test@example.com")
    git(local, "config", "user.name", "Test")
    (local / "README.md").write_text("seed\n")
    git(local, "add", "README.md")
    git(local, "commit", "-m", "seed")
    git(local, "remote", "add", "origin", str(origin))
    git(local, "push", "-u", "origin", "main")
    return origin, local


def test_format_bytes_uses_megabytes():
    assert publisher.format_bytes(15 * 2**20) == "15.0 MB (15,728,640 bytes)"


def test_report_counts_structure_without_row_values(tmp_path, monkeypatch):
    db_path = tmp_path / "db.duckdb"
    con = duckdb.connect(str(db_path))
    con.execute(
        """
        CREATE TABLE market_daily (
            date DATE PRIMARY KEY,
            vix DOUBLE
        );
        INSERT INTO market_daily VALUES ('2024-01-02', 15.0), ('2024-01-03', NULL);
        CREATE VIEW market_view AS SELECT date, vix FROM market_daily;
        CREATE INDEX idx_vix ON market_daily(vix);
        """
    )
    con.close()
    monkeypatch.setattr(settings, "DB_PATH", db_path)

    read = duckdb.connect(str(db_path), read_only=True)
    with pytest.raises(duckdb.Error):
        read.execute("CREATE TABLE should_fail(x INTEGER)")
    first = publisher.build_report(read)
    second = publisher.build_report(read)
    read.close()

    assert first == second
    assert "Generated" not in first
    assert "2024-01-02" not in first
    assert "15.0" not in first
    assert "main.market_daily" in first
    assert "main.market_view" in first
    assert "Primary key: date" in first
    assert "idx_vix" in first
    assert "| vix | DOUBLE | yes | 1 |" in first
    assert "Total table rows: 2" in first
    assert "MB (" in first


def test_require_main_in_sync_accepts_matching_main(tmp_path, monkeypatch):
    _, local = init_pair(tmp_path)
    monkeypatch.setattr(publisher, "ROOT", local)
    publisher.require_main_in_sync()


def test_require_main_in_sync_refuses_unpushed_commit(tmp_path, monkeypatch):
    origin, local = init_pair(tmp_path)
    (local / "WIP.txt").write_text("wip\n")
    git(local, "add", "WIP.txt")
    git(local, "commit", "-m", "WIP")
    monkeypatch.setattr(publisher, "ROOT", local)
    with pytest.raises(SystemExit, match="main differs from origin/main"):
        publisher.require_main_in_sync()
    assert "WIP" not in git(origin, "log", "--oneline")


def test_require_main_in_sync_refuses_other_branch(tmp_path, monkeypatch):
    _, local = init_pair(tmp_path)
    git(local, "checkout", "-b", "feature")
    monkeypatch.setattr(publisher, "ROOT", local)
    with pytest.raises(SystemExit, match="switch to main first"):
        publisher.require_main_in_sync()


def test_require_main_in_sync_refuses_when_origin_is_ahead(tmp_path, monkeypatch):
    origin, local = init_pair(tmp_path)
    other = tmp_path / "other"
    subprocess.run(
        ["git", "clone", str(origin), str(other)], cwd=tmp_path, check=True, text=True
    )
    git(other, "config", "user.email", "test@example.com")
    git(other, "config", "user.name", "Test")
    (other / "README.md").write_text("github moved\n")
    git(other, "add", "README.md")
    git(other, "commit", "-m", "remote move")
    git(other, "push", "origin", "main")
    monkeypatch.setattr(publisher, "ROOT", local)
    with pytest.raises(SystemExit, match="main differs from origin/main"):
        publisher.require_main_in_sync()


def test_publish_commits_only_the_stats_file_and_skips_unchanged(tmp_path, monkeypatch):
    origin, local = init_pair(tmp_path)
    stats = local / "data" / "db_statistics.md"
    stats.parent.mkdir()
    stats.write_text("# Database statistics\n\nstable\n")
    (local / "README.md").write_text("staged but not for this commit\n")
    git(local, "add", "README.md")
    monkeypatch.setattr(publisher, "ROOT", local)
    monkeypatch.setattr(publisher, "STATS_PATH", stats)

    publisher.publish()

    committed = git(local, "show", "--name-only", "--format=", "HEAD").split()
    assert committed == ["data/db_statistics.md"]
    remote = git(origin, "show", "HEAD:README.md")
    assert "staged but not for this commit" not in remote
    assert "Publish database statistics" in git(origin, "log", "--format=%s")

    before = git(local, "rev-parse", "HEAD")
    publisher.publish()
    assert git(local, "rev-parse", "HEAD") == before


def test_main_reads_only_publishes_once_and_refuses_unsynced(tmp_path, monkeypatch):
    origin, local = init_pair(tmp_path)
    (local / "data").mkdir()
    db_path = tmp_path / "db.duckdb"
    connect = duckdb.connect
    con = connect(str(db_path))
    con.execute("CREATE TABLE t (x INTEGER); INSERT INTO t VALUES (1)")
    con.close()
    modes = []

    def recording_connect(path, **kwargs):
        modes.append(kwargs)
        return connect(path, **kwargs)

    monkeypatch.setattr(duckdb, "connect", recording_connect)
    monkeypatch.setattr(settings, "DB_PATH", db_path)
    monkeypatch.setattr(publisher, "ROOT", local)
    monkeypatch.setattr(publisher, "STATS_PATH", local / "data" / "db_statistics.md")

    publisher.main()
    publisher.main()
    assert git(origin, "log", "--format=%s").count("Publish database statistics") == 1
    assert modes == [{"read_only": True}] * 2

    # changed data: without the guard, this run would commit and push the WIP
    con = connect(str(db_path))
    con.execute("INSERT INTO t VALUES (2)")
    con.close()
    (local / "WIP.txt").write_text("wip\n")
    git(local, "add", "WIP.txt")
    git(local, "commit", "-m", "WIP")
    with pytest.raises(SystemExit, match="main differs"):
        publisher.main()
    assert "WIP" not in git(origin, "log", "--oneline")
