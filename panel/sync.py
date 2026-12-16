"""Ship panel rows as Parquet deltas and rebuild a database from them."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

from panel.db import connect

STALE_DAYS = 3
SIZE_WARN_BYTES = 800 * 1024 * 1024
STATUS_RUNS = 7

ROOT = Path(__file__).resolve().parent.parent
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_OUTCOMES = ("success", "failure", "cancelled", "skipped")

SYNC_LOG_DDL = """
CREATE TABLE IF NOT EXISTS sync_log (
    delta_id VARCHAR PRIMARY KEY,
    base_delta_id VARCHAR,
    kind VARCHAR,
    ingested_at TIMESTAMP,
    manifest VARCHAR
)
"""


def _ident(name: str) -> str:
    if not _NAME.match(name):
        raise ValueError(f"unexpected name {name}")
    return '"' + name.replace('"', '""') + '"'


def _literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _deltas_root(data_dir: Path) -> Path:
    return data_dir / "deltas"


def list_delta_ids(data_dir: Path) -> list[str]:
    root = _deltas_root(data_dir)
    if not root.is_dir():
        return []
    found = []
    for path in root.iterdir():
        manifest = path / "manifest.json"
        if path.is_dir() and not path.name.startswith(".tmp-") and manifest.is_file():
            found.append(path.name)
    return sorted(found)


def _parse_time(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")


def _code_commit() -> str | None:
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def _read_status(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    reason = payload.get("stop_reason")
    if reason in ("done", "time_budget", "signal", "error"):
        return reason
    return None


def _ensure_sync_log(con) -> None:
    con.execute(SYNC_LOG_DDL)


def _sync_log_exists(con) -> bool:
    row = con.execute(
        """
        SELECT 1 FROM duckdb_tables()
        WHERE database_name = current_database()
          AND schema_name = 'main'
          AND table_name = 'sync_log'
        """
    ).fetchone()
    return row is not None


def _logged_ids(con) -> list[str]:
    if not _sync_log_exists(con):
        return []
    return [row[0] for row in con.execute("SELECT delta_id FROM sync_log").fetchall()]


def _newest(ids: list[str]) -> str | None:
    return max(ids) if ids else None


def _table_modes(con) -> dict[str, str]:
    primary = {
        row[0]
        for row in con.execute(
            """
            SELECT table_name FROM duckdb_constraints()
            WHERE schema_name = 'main'
              AND constraint_type = 'PRIMARY KEY'
              AND database_name = current_database()
            """
        ).fetchall()
    }
    names = [
        row[0]
        for row in con.execute(
            """
            SELECT table_name FROM duckdb_tables()
            WHERE schema_name = 'main'
              AND database_name = current_database()
              AND internal = false
              AND temporary = false
            """
        ).fetchall()
    ]
    modes = {}
    for name in sorted(names):
        if name == "sync_log":
            continue
        modes[name] = "upsert" if name in primary else "append"
    return modes


def _base_has(con, table: str) -> bool:
    row = con.execute(
        """
        SELECT 1 FROM duckdb_tables()
        WHERE database_name = 'base'
          AND schema_name = 'main'
          AND table_name = ?
        """,
        [table],
    ).fetchone()
    return row is not None


def _diff_sql(con, table: str) -> str:
    live = f"SELECT * FROM main.{_ident(table)}"
    if _base_has(con, table):
        return f"{live} EXCEPT ALL SELECT * FROM base.main.{_ident(table)}"
    return live


def _new_id(data_dir: Path, seed: bool) -> tuple[str, str]:
    moment = datetime.now(timezone.utc).replace(microsecond=0)
    root = _deltas_root(data_dir)
    newest = _newest(list_delta_ids(data_dir))
    while True:
        stamp = moment.strftime("%Y%m%dT%H%M%SZ")
        delta_id = f"{stamp}-seed" if seed else stamp
        taken = (root / delta_id).exists() or (root / f".tmp-{delta_id}").exists()
        if not taken and (newest is None or delta_id > newest):
            return delta_id, moment.strftime("%Y-%m-%dT%H:%M:%SZ")
        moment += timedelta(seconds=1)


def _load_manifest(data_dir: Path, delta_id: str) -> tuple[dict, str]:
    path = _deltas_root(data_dir) / delta_id / "manifest.json"
    text = path.read_text()
    return json.loads(text), text


def _record(
    db: Path,
    delta_id: str,
    base_delta_id: str | None,
    kind: str,
    created_at: str,
    manifest: str,
) -> None:
    con = connect(db)
    try:
        _ensure_sync_log(con)
        con.execute(
            "INSERT INTO sync_log VALUES (?, ?, ?, ?, ?)",
            [delta_id, base_delta_id, kind, _parse_time(created_at), manifest],
        )
    finally:
        con.close()


def _api_counts(con, sql: str) -> dict[str, int]:
    rows = con.execute(f"SELECT status_code, COUNT(*) FROM ({sql}) GROUP BY 1").fetchall()
    counts = {}
    for status, count in rows:
        key = "null" if status is None else str(status)
        counts[key] = int(count)
    return counts


def export_delta(
    data_dir: Path,
    db: Path,
    base: Path,
    *,
    kind: str,
    stop_reason: str | None,
    collector_outcome: str | None,
    status_file: Path | None = None,
) -> int:
    data_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db), read_only=True)
    try:
        con.execute(f"ATTACH {_literal(str(base))} AS base (READ_ONLY)")
        logged = _newest(_logged_ids(con))
        on_disk = _newest(list_delta_ids(data_dir))
        if logged != on_disk:
            print(f"database is behind the newest delta: db={logged} dir={on_disk}")
            return 2
        if status_file is not None and stop_reason is None:
            stop_reason = _read_status(status_file)
        delta_id, created_at = _new_id(data_dir, kind == "seed")
        modes = _table_modes(con)
        tmp = _deltas_root(data_dir) / f".tmp-{delta_id}"
        if tmp.exists():
            raise RuntimeError(f"temporary delta already exists: {tmp.name}")
        tmp.mkdir(parents=True)
        tables: dict[str, dict] = {}
        api_counts: dict[str, int] = {}
        text = ""
        for name, mode in modes.items():
            sql = _diff_sql(con, name)
            count = int(con.execute(f"SELECT COUNT(*) FROM ({sql})").fetchone()[0])
            if count == 0:
                continue
            dest = tmp / f"{name}.parquet"
            con.execute(f"COPY ({sql}) TO {_literal(str(dest))} (FORMAT parquet)")
            digest = hashlib.sha256(dest.read_bytes()).hexdigest()
            tables[name] = {
                "mode": mode,
                "rows": count,
                "bytes": dest.stat().st_size,
                "sha256": digest,
            }
            if name == "api_call":
                api_counts = _api_counts(con, sql)
            print(f"{name} {mode} {count}")
        manifest = {
            "api_calls_by_status": api_counts,
            "base_delta_id": logged,
            "code_commit": _code_commit(),
            "collector_outcome": collector_outcome,
            "created_at": created_at,
            "delta_id": delta_id,
            "kind": kind,
            "stop_reason": stop_reason,
            "tables": tables,
        }
        text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        (tmp / "manifest.json").write_text(text)
        final = _deltas_root(data_dir) / delta_id
        os.replace(tmp, final)
    finally:
        con.close()
    _record(db, delta_id, logged, kind, created_at, text)
    print(f"delta {delta_id}")
    return 0


def _check_delta(con, data_dir: Path, delta_id: str, manifest: dict) -> int | None:
    folder = _deltas_root(data_dir) / delta_id
    tables = manifest.get("tables") or {}
    for name, info in tables.items():
        path = folder / f"{name}.parquet"
        if not path.is_file():
            print(f"checksum mismatch: {name}")
            return 3
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            print(f"checksum mismatch: {name}")
            return 3
        if digest != info.get("sha256"):
            print(f"checksum mismatch: {name}")
            return 3
        try:
            rows = int(con.execute(
                f"SELECT COUNT(*) FROM read_parquet({_literal(str(path))})"
            ).fetchone()[0])
        except Exception:
            print(f"checksum mismatch: {name}")
            return 3
        if rows != info.get("rows"):
            print(f"checksum mismatch: {name}")
            return 3
    return None


def _apply_delta(con, data_dir: Path, delta_id: str, manifest: dict, manifest_text: str) -> None:
    folder = _deltas_root(data_dir) / delta_id
    tables = manifest.get("tables") or {}
    con.execute("BEGIN")
    try:
        for name, info in tables.items():
            path = folder / f"{name}.parquet"
            described = con.execute(
                f"DESCRIBE SELECT * FROM read_parquet({_literal(str(path))})"
            ).fetchall()
            columns = [row[0] for row in described]
            quoted = ", ".join(_ident(column) for column in columns)
            source = f"SELECT {quoted} FROM read_parquet({_literal(str(path))})"
            if info.get("mode") == "append":
                con.execute(f"INSERT INTO {_ident(name)} ({quoted}) {source}")
            else:
                con.execute(f"INSERT OR REPLACE INTO {_ident(name)} ({quoted}) {source}")
        con.execute(
            "INSERT INTO sync_log VALUES (?, ?, ?, ?, ?)",
            [
                delta_id,
                manifest.get("base_delta_id"),
                manifest.get("kind"),
                _parse_time(manifest["created_at"]),
                manifest_text,
            ],
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    parts = [f"{name} {info.get('rows')}" for name, info in tables.items()]
    detail = " ".join(parts)
    print(f"{delta_id} {manifest.get('kind')} {detail}".rstrip())


def ingest(data_dir: Path, db: Path, *, allow_empty: bool) -> int:
    ids = list_delta_ids(data_dir)
    if not ids and not allow_empty:
        print("no deltas")
        return 5
    con = connect(db)
    try:
        _ensure_sync_log(con)
        if not ids:
            return 0
        logged = set(_logged_ids(con))
        pending = [delta_id for delta_id in ids if delta_id not in logged]
        if not pending:
            return 0
        loaded = []
        expected = _newest(sorted(logged))
        for delta_id in pending:
            manifest, text = _load_manifest(data_dir, delta_id)
            if manifest.get("base_delta_id") != expected:
                print(f"base_delta_id mismatch: {delta_id}")
                return 4
            failed = _check_delta(con, data_dir, delta_id, manifest)
            if failed:
                return failed
            loaded.append((delta_id, manifest, text))
            expected = delta_id
        for delta_id, manifest, text in loaded:
            _apply_delta(con, data_dir, delta_id, manifest, text)
        con.execute("CHECKPOINT")
        return 0
    finally:
        con.close()


def seed(data_dir: Path, db: Path) -> int:
    if list_delta_ids(data_dir):
        print("deltas already exist")
        return 6
    data_dir.mkdir(parents=True, exist_ok=True)
    gitignore = data_dir / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text("deltas/.tmp-*\n")
    with tempfile.TemporaryDirectory() as temporary:
        empty = Path(temporary) / "empty.duckdb"
        blank = duckdb.connect(str(empty))
        blank.close()
        return export_delta(
            data_dir,
            db,
            empty,
            kind="seed",
            stop_reason="seed",
            collector_outcome=None,
        )


def _dir_size(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for file in path.rglob("*"):
        if file.is_file():
            total += file.stat().st_size
    return total


def status(data_dir: Path, db: Path) -> int:
    ids = list_delta_ids(data_dir)
    logged: list[str] = []
    con = None
    if db.exists():
        con = duckdb.connect(str(db), read_only=True)
        logged = _logged_ids(con)
    newest_ingested = _newest(logged)
    pending = [delta_id for delta_id in ids if delta_id not in set(logged)]
    print(f"deltas: {len(ids)}")
    print(f"newest ingested: {newest_ingested or 'none'}")
    print(f"pending: {len(pending)}")
    runs = []
    for delta_id in ids:
        manifest, _text = _load_manifest(data_dir, delta_id)
        if manifest.get("kind") == "run":
            runs.append(manifest)
    for manifest in runs[-STATUS_RUNS:]:
        print(
            f"{manifest.get('delta_id')} {manifest.get('stop_reason')} "
            f"{manifest.get('collector_outcome')}"
        )
        for name, info in (manifest.get("tables") or {}).items():
            print(f"{name} {info.get('rows')}")
        for code, count in (manifest.get("api_calls_by_status") or {}).items():
            print(f"api {code} {count}")
    size = _dir_size(_deltas_root(data_dir))
    print(f"size_bytes: {size}")
    if ids:
        newest = json.loads((_deltas_root(data_dir) / ids[-1] / "manifest.json").read_text())
        created = newest.get("created_at")
        if created:
            moment = _parse_time(created).replace(tzinfo=timezone.utc)
            age = datetime.now(timezone.utc) - moment
            if age > timedelta(days=STALE_DAYS):
                print(f"warning: newest delta is more than {STALE_DAYS} days old")
                print("gh run list -R danliburkin/Model_M1 --workflow collect.yml")
                print("gh workflow enable collect.yml -R danliburkin/Model_M1")
    if con is not None and newest_ingested is not None:
        folder = _deltas_root(data_dir) / newest_ingested / "manifest.json"
        if folder.is_file():
            created = json.loads(folder.read_text()).get("created_at")
            if created:
                count = con.execute(
                    "SELECT COUNT(*) FROM api_call WHERE called_at > ?",
                    [_parse_time(created)],
                ).fetchone()
                if count and int(count[0]) > 0:
                    print(
                        "warning: api_call rows are newer than the newest ingested delta: "
                        f"{int(count[0])}"
                    )
    if size > SIZE_WARN_BYTES:
        print(f"warning: deltas exceed {SIZE_WARN_BYTES} bytes")
    if con is not None:
        con.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync the panel database through Parquet deltas.")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(target):
        target.add_argument("--data-dir", required=True, type=Path)
        target.add_argument("--db", required=True, type=Path)

    seed_parser = sub.add_parser("seed")
    common(seed_parser)
    ingest_parser = sub.add_parser("ingest")
    common(ingest_parser)
    ingest_parser.add_argument("--allow-empty", action="store_true")
    export_parser = sub.add_parser("export")
    common(export_parser)
    export_parser.add_argument("--base", required=True, type=Path)
    export_parser.add_argument("--status-file", type=Path)
    export_parser.add_argument("--collector-outcome", required=True, choices=_OUTCOMES)
    status_parser = sub.add_parser("status")
    common(status_parser)
    args = parser.parse_args(argv)
    if args.command == "seed":
        return seed(args.data_dir, args.db)
    if args.command == "ingest":
        return ingest(args.data_dir, args.db, allow_empty=args.allow_empty)
    if args.command == "export":
        return export_delta(
            args.data_dir,
            args.db,
            args.base,
            kind="run",
            stop_reason=None,
            collector_outcome=args.collector_outcome,
            status_file=args.status_file,
        )
    if args.command == "status":
        return status(args.data_dir, args.db)
    return 2


if __name__ == "__main__":
    sys.exit(main())
