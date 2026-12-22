"""Rebuild research.duckdb from raw rows dated before the holdout.

The research file is deleted and created again. http_log and job_log
stay in the raw file. Row counts and last dates are printed.
"""

from __future__ import annotations

from pathlib import Path

from v2 import config, db, ledger

# Replaced with values from config before the SQL runs. A view then stores
# the date itself, so a later read-only connection does not need the variable.
_MARKS = (
    ("__HOLDOUT_START__", "HOLDOUT_START"),
    ("__LAST_INCLUDED_DATE__", "LAST_INCLUDED_DATE"),
    ("__OPTION_START__", "OPTION_START"),
    ("__OPTION_END__", "OPTION_END"),
    ("__YEAR_DAYS__", "YEAR_DAYS"),
)


def run() -> dict[str, dict[str, object]]:
    """Recreate the research database, copy, build views, and return the snapshot."""
    if not config.RAW_DB.exists():
        raise RuntimeError("raw database is missing")
    _apply_raw_schema()
    _clear(config.RESEARCH_DB)
    con = db.connect("research")
    try:
        _build(con)
        counts = ledger.snapshot(con)
    finally:
        con.close()
    _print(counts)
    return counts


def _apply_raw_schema() -> None:
    con = db.connect("raw")
    try:
        db.run_sql_file(con, config.RAW_SCHEMA)
    finally:
        con.close()


def _build(con) -> None:
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    _attach(con, config.RAW_DB)
    _sql(con, config.EXPORT_SQL)
    con.execute("DETACH raw")
    _sql(con, config.VIEWS_SQL)


def _attach(con, path: Path) -> None:
    text = path.resolve().as_posix().replace("'", "''")
    con.execute(f"ATTACH '{text}' AS raw (READ_ONLY)")


def _sql(con, path: Path) -> None:
    script = path.read_text(encoding="utf-8")
    for mark, name in _MARKS:
        value = getattr(config, name)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        script = script.replace(mark, str(value))
    if "__" in script:
        raise RuntimeError(f"placeholder left in {path.name}")
    con.execute(script)


def _clear(path: Path) -> None:
    wal = Path(str(path) + ".wal")
    if path.exists():
        path.unlink()
    if wal.exists():
        wal.unlink()


def _print(counts: dict[str, dict[str, object]]) -> None:
    for name, info in counts.items():
        last = info["last_date"]
        if last is None:
            last = "none"
        print(f"{name} rows={info['rows']} last_date={last}")


def main() -> None:
    run()


if __name__ == "__main__":
    main()
