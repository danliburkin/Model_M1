"""Parquet deltas round-trip without a network."""

import json
import os
import shutil
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb

from panel.db import connect, log_call
from panel.jobs import ensure, mark
from panel.sync import SIZE_WARN_BYTES, main

SENTINEL = "ROWVALUE-SHOULD-NOT-PRINT"


def _close(con) -> None:
    con.execute("CHECKPOINT")
    con.close()


def _copy_db(src: Path, dest: Path) -> None:
    con = duckdb.connect(str(src))
    _close(con)
    shutil.copy(src, dest)


def _names(con) -> list[str]:
    return [
        row[0]
        for row in con.execute(
            """
            SELECT table_name FROM duckdb_tables()
            WHERE database_name = current_database()
              AND schema_name = 'main'
              AND internal = false
            ORDER BY 1
            """
        ).fetchall()
    ]


def _same(live: Path, laptop: Path) -> None:
    con = duckdb.connect(str(live), read_only=True)
    con.execute(f"ATTACH '{str(laptop).replace(chr(39), chr(39)+chr(39))}' AS lap (READ_ONLY)")
    for name in _names(con):
        left = con.execute(
            f'SELECT COUNT(*) FROM (SELECT * FROM main."{name}" EXCEPT ALL SELECT * FROM lap.main."{name}")'
        ).fetchone()[0]
        right = con.execute(
            f'SELECT COUNT(*) FROM (SELECT * FROM lap.main."{name}" EXCEPT ALL SELECT * FROM main."{name}")'
        ).fetchone()[0]
        assert left == 0 and right == 0, name
    con.close()


def _stock(con, ticker: str, day: str) -> None:
    con.execute(
        "INSERT INTO stock_bar VALUES (?, ?, 1, 1, 1, 1, 1, 1)",
        [ticker, date.fromisoformat(day)],
    )


def _call(con, url: str, when: datetime) -> None:
    con.execute(
        "INSERT INTO api_call VALUES (?, 'massive', ?, 200, 1.5)",
        [when, url],
    )


def _job(con, job_id: str, status: str = "todo") -> None:
    con.execute(
        """
        INSERT INTO pull_job VALUES (?, 'bars', 'NVDA', DATE '2025-06-20', '["O:NVDA"]',
            DATE '2025-03-12', DATE '2025-06-19', 'massive', ?, 0, NULL, TIMESTAMP '2025-06-01')
        """,
        [job_id, status],
    )


def _export(data: Path, db: Path, base: Path, status: Path | None = None) -> int:
    argv = [
        "export",
        "--data-dir",
        str(data),
        "--db",
        str(db),
        "--base",
        str(base),
        "--collector-outcome",
        "success",
    ]
    if status is not None:
        status.write_text(json.dumps({"stop_reason": "done", "jobs_done": 1, "jobs_left": 0, "calls": 1}))
        argv.extend(["--status-file", str(status)])
    return main(argv)


def test_round_trip_matches_changed_job_and_duplicate_call(tmp_path):
    live = tmp_path / "live.duckdb"
    base = tmp_path / "base.duckdb"
    laptop = tmp_path / "laptop.duckdb"
    when = datetime(2025, 6, 2, tzinfo=timezone.utc)
    con = connect(live)
    _stock(con, "AAA", "2025-06-02")
    _job(con, "job-1")
    _call(con, "https://api.example/contracts", when)
    _close(con)
    _copy_db(live, base)
    con = connect(live)
    _stock(con, "BBB", "2025-06-03")
    con.execute("UPDATE pull_job SET status = 'ok' WHERE job_id = 'job-1'")
    _call(con, "https://api.example/contracts", when)
    _call(con, "https://api.example/aggs", when)
    _close(con)
    assert _export(tmp_path / "data", live, base, tmp_path / "status.json") == 0
    _copy_db(base, laptop)
    assert main(["ingest", "--data-dir", str(tmp_path / "data"), "--db", str(laptop)]) == 0
    _same(live, laptop)


def test_second_ingest_and_export_on_the_same_database_apply_nothing(tmp_path):
    live = tmp_path / "live.duckdb"
    base = tmp_path / "base.duckdb"
    laptop = tmp_path / "laptop.duckdb"
    when = datetime(2025, 6, 2, tzinfo=timezone.utc)
    con = connect(live)
    _call(con, "https://api.example/contracts", when)
    _close(con)
    _copy_db(live, base)
    con = connect(live)
    _call(con, "https://api.example/contracts", when)
    _close(con)
    data = tmp_path / "data"
    assert _export(data, live, base) == 0
    _copy_db(base, laptop)
    assert main(["ingest", "--data-dir", str(data), "--db", str(laptop)]) == 0
    lap = duckdb.connect(str(laptop), read_only=True)
    count = lap.execute("SELECT COUNT(*) FROM api_call").fetchone()[0]
    lap.close()
    assert count == 2
    assert main(["ingest", "--data-dir", str(data), "--db", str(laptop)]) == 0
    lap = duckdb.connect(str(laptop), read_only=True)
    assert lap.execute("SELECT COUNT(*) FROM api_call").fetchone()[0] == count
    lap.close()
    live_con = duckdb.connect(str(live), read_only=True)
    live_count = live_con.execute("SELECT COUNT(*) FROM api_call").fetchone()[0]
    live_con.close()
    assert main(["ingest", "--data-dir", str(data), "--db", str(live)]) == 0
    live_con = duckdb.connect(str(live), read_only=True)
    assert live_con.execute("SELECT COUNT(*) FROM api_call").fetchone()[0] == live_count
    live_con.close()
    # A run that changed nothing still writes a delta.
    _copy_db(live, tmp_path / "base2.duckdb")
    before = list((data / "deltas").iterdir())
    assert _export(data, live, tmp_path / "base2.duckdb") == 0
    created = [path for path in (data / "deltas").iterdir() if path not in before and path.is_dir()]
    assert len(created) == 1
    manifest = json.loads((created[0] / "manifest.json").read_text())
    assert manifest["tables"] == {}
    assert manifest["kind"] == "run"
    assert main(["ingest", "--data-dir", str(data), "--db", str(live)]) == 0
    live_con = duckdb.connect(str(live), read_only=True)
    assert live_con.execute("SELECT COUNT(*) FROM api_call").fetchone()[0] == live_count
    live_con.close()


def _rows(path: Path, table: str):
    con = duckdb.connect(str(path), read_only=True)
    try:
        found = con.execute(
            "SELECT 1 FROM duckdb_tables() WHERE table_name = ? AND schema_name = 'main'",
            [table],
        ).fetchone()
        if found is None:
            return None
        return con.execute(f'SELECT * FROM "{table}" ORDER BY ALL').fetchall()
    finally:
        con.close()


def test_wrong_base_or_checksum_leaves_the_database_unchanged(tmp_path):
    live = tmp_path / "live.duckdb"
    base = tmp_path / "base.duckdb"
    con = connect(live)
    _stock(con, "AAA", "2025-06-02")
    _close(con)
    _copy_db(live, base)
    con = connect(live)
    _stock(con, "BBB", "2025-06-03")
    _close(con)
    data = tmp_path / "data"
    assert _export(data, live, base) == 0
    delta = next(path for path in (data / "deltas").iterdir() if path.is_dir() and not path.name.startswith("."))
    victim = tmp_path / "victim.duckdb"
    _copy_db(base, victim)
    before = _rows(victim, "stock_bar")

    def ingest_copy(name: str, edit) -> int:
        folder = tmp_path / name
        shutil.copytree(data, folder)
        manifest_path = folder / "deltas" / delta.name / "manifest.json"
        payload = json.loads(manifest_path.read_text())
        edit(payload)
        manifest_path.write_text(json.dumps(payload))
        target = tmp_path / f"{name}.duckdb"
        shutil.copy(victim, target)
        code = main(["ingest", "--data-dir", str(folder), "--db", str(target)])
        assert _rows(target, "stock_bar") == before
        logged = _rows(target, "sync_log")
        assert logged in (None, [])
        return code

    assert ingest_copy("bad-base", lambda payload: payload.__setitem__("base_delta_id", "other")) == 4
    assert ingest_copy("bad-sha", lambda payload: payload["tables"]["stock_bar"].__setitem__("sha256", "0" * 64)) == 3
    assert ingest_copy("bad-rows", lambda payload: payload["tables"]["stock_bar"].__setitem__("rows", 999)) == 3

    corrupt = tmp_path / "corrupt"
    shutil.copytree(data, corrupt)
    parquet = corrupt / "deltas" / delta.name / "stock_bar.parquet"
    parquet.write_bytes(parquet.read_bytes() + b"x")
    target = tmp_path / "corrupt.duckdb"
    shutil.copy(victim, target)
    assert main(["ingest", "--data-dir", str(corrupt), "--db", str(target)]) == 3
    assert _rows(target, "stock_bar") == before
    assert _rows(target, "sync_log") in (None, [])


def test_export_failure_before_rename_leaves_no_delta(tmp_path, monkeypatch):
    live = tmp_path / "live.duckdb"
    base = tmp_path / "base.duckdb"
    con = connect(live)
    _stock(con, "AAA", "2025-06-02")
    _close(con)
    _copy_db(live, base)
    real = os.replace

    def boom(src, dst):
        if Path(src).name.startswith(".tmp-"):
            raise OSError("boom")
        return real(src, dst)

    monkeypatch.setattr(os, "replace", boom)
    data = tmp_path / "data"
    try:
        _export(data, live, base)
        raised = False
    except OSError:
        raised = True
    assert raised
    root = data / "deltas"
    assert root.is_dir()
    assert all(path.name.startswith(".tmp-") for path in root.iterdir())
    assert _rows(live, "sync_log") in (None, [])


def test_seed_reproduces_the_source_and_refuses_a_second_time(tmp_path):
    source = tmp_path / "source.duckdb"
    data = tmp_path / "data"
    con = connect(source)
    _stock(con, "AAA", "2025-06-02")
    _close(con)
    empty = tmp_path / "empty-dir"
    assert main(["ingest", "--data-dir", str(empty), "--db", str(source)]) == 5
    assert main(["seed", "--data-dir", str(data), "--db", str(source)]) == 0
    assert (data / ".gitignore").read_text() == "deltas/.tmp-*\n"
    deltas = [path for path in (data / "deltas").iterdir() if path.is_dir()]
    assert len(deltas) == 1
    assert deltas[0].name.endswith("-seed")
    logged = duckdb.connect(str(source), read_only=True)
    assert logged.execute("SELECT delta_id FROM sync_log").fetchone()[0] == deltas[0].name
    logged.close()
    assert main(["seed", "--data-dir", str(data), "--db", str(source)]) == 6
    replica = tmp_path / "replica.duckdb"
    connect(replica).close()
    assert main(["ingest", "--data-dir", str(data), "--db", str(replica)]) == 0
    _same(source, replica)


def test_export_exits_when_the_database_is_behind(tmp_path):
    source = tmp_path / "source.duckdb"
    data = tmp_path / "data"
    con = connect(source)
    _stock(con, "AAA", "2025-06-02")
    _close(con)
    assert main(["seed", "--data-dir", str(data), "--db", str(source)]) == 0
    before = sorted(path.name for path in (data / "deltas").iterdir() if path.is_dir())
    con = duckdb.connect(str(source))
    con.execute("DELETE FROM sync_log")
    _close(con)
    base = tmp_path / "base.duckdb"
    shutil.copy(source, base)
    assert _export(data, source, base) == 2
    after = sorted(path.name for path in (data / "deltas").iterdir() if not path.name.startswith(".tmp-"))
    assert after == before


def test_calls_and_jobs_store_utc_wall_time(tmp_path, capsys):
    previous = os.environ.get("TZ")
    os.environ["TZ"] = "Asia/Jerusalem"
    time.tzset()
    try:
        db = tmp_path / "panel.duckdb"
        con = connect(db)
        before = datetime.now(timezone.utc).replace(tzinfo=None)
        log_call(con, "massive", "https://example.test/bar", 200, 1.0)
        job_id = ensure(
            con,
            kind="bars",
            underlying="NVDA",
            expiry=date(2025, 6, 20),
            payload='["O:NVDA"]',
            span_start=date(2025, 3, 12),
            span_end=date(2025, 6, 19),
            source="massive",
        )
        mark(con, job_id, "ok")
        after = datetime.now(timezone.utc).replace(tzinfo=None)
        called_at, updated_at = con.execute(
            "SELECT called_at, (SELECT updated_at FROM pull_job WHERE job_id = ?) FROM api_call",
            [job_id],
        ).fetchone()
        con.close()
        for stored in (called_at, updated_at):
            assert before <= stored <= after
            assert abs((stored - datetime.now().replace(tzinfo=None)).total_seconds()) > 3600
        data = tmp_path / "data"
        assert main(["seed", "--data-dir", str(data), "--db", str(db)]) == 0
        manifest_path = next((data / "deltas").glob("*/manifest.json"))
        payload = json.loads(manifest_path.read_text())
        payload["created_at"] = (after + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        manifest_path.write_text(json.dumps(payload))
        assert main(["status", "--data-dir", str(data), "--db", str(db)]) == 0
        assert "warning: api_call rows are newer than the newest ingested delta" not in capsys.readouterr().out
    finally:
        if previous is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous
        time.tzset()


def test_status_warns_on_stale_delta_local_calls_and_size(tmp_path, monkeypatch, capsys):
    source = tmp_path / "source.duckdb"
    data = tmp_path / "data"
    con = connect(source)
    _call(con, SENTINEL, datetime(2025, 1, 1, tzinfo=timezone.utc))
    _close(con)
    assert main(["seed", "--data-dir", str(data), "--db", str(source)]) == 0
    manifest_path = next((data / "deltas").glob("*/manifest.json"))
    payload = json.loads(manifest_path.read_text())
    payload["created_at"] = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest_path.write_text(json.dumps(payload))
    con = connect(source)
    _call(con, SENTINEL, datetime.now(timezone.utc))
    _close(con)
    monkeypatch.setattr("panel.sync.SIZE_WARN_BYTES", 1)
    assert SIZE_WARN_BYTES == 800 * 1024 * 1024
    assert main(["status", "--data-dir", str(data), "--db", str(source)]) == 0
    out = capsys.readouterr().out
    assert "warning: newest delta is more than 3 days old" in out
    assert "gh run list -R danliburkin/Model_M1 --workflow collect.yml" in out
    assert "gh workflow enable collect.yml -R danliburkin/Model_M1" in out
    assert "warning: api_call rows are newer than the newest ingested delta" in out
    assert "warning: deltas exceed 1 bytes" in out
    assert SENTINEL not in out


def test_nulls_of_every_column_type_survive(tmp_path):
    source = tmp_path / "source.duckdb"
    con = connect(source)
    con.execute(
        "INSERT INTO stock_bar VALUES ('ZZ', DATE '2024-01-02', NULL, NULL, NULL, NULL, NULL, NULL)"
    )
    con.execute(
        """
        INSERT INTO pull_job VALUES ('null-job', 'bars', NULL, NULL, NULL, NULL, NULL, NULL,
            'todo', 0, NULL, NULL)
        """
    )
    con.execute("INSERT INTO api_call VALUES (NULL, NULL, NULL, NULL, NULL)")
    con.execute("INSERT INTO xnys_session VALUES (DATE '2024-01-02', NULL)")
    con.execute(
        """
        INSERT INTO expiry_plan VALUES ('ZZ', DATE '2024-02-16', DATE '2024-01-02', DATE '2024-02-15',
            NULL, NULL, NULL, NULL, NULL, NULL)
        """
    )
    con.execute(
        "INSERT INTO corporate_action VALUES ('ZZ', 'split', DATE '2024-01-02', NULL)"
    )
    _close(con)
    data = tmp_path / "data"
    assert main(["seed", "--data-dir", str(data), "--db", str(source)]) == 0
    replica = tmp_path / "replica.duckdb"
    connect(replica).close()
    assert main(["ingest", "--data-dir", str(data), "--db", str(replica)]) == 0
    _same(source, replica)
