"""Build data/v3.duckdb from the exported CSV files."""

from __future__ import annotations

import argparse
from pathlib import Path

from v2 import db
from v3 import config

TABLES = (
    ("ohlcv", "ohlcv.csv.gz", "date, act_symbol, IF(close > 0, close, NULL), volume"),
    ("split", "split.csv.gz", "act_symbol, ex_date, to_factor, for_factor"),
    ("dividend", "dividend.csv.gz", "act_symbol, ex_date, amount"),
    ("earnings_calendar", "earnings_calendar.csv.gz", 'act_symbol, date, "when"'),
    ("eps_history", "eps_history.csv.gz", "act_symbol, period_end_date, reported, estimate"),
    ("eps_estimate", "eps_estimate.csv.gz", "date, act_symbol, period, period_end_date, consensus"),
    ("dolt_commit", "dolt_commit.csv.gz", "database_name, commit_hash"),
)


def load(db_path: Path, data_dir: Path) -> None:
    if db_path.exists():
        db_path.unlink()
    con = db.connect(str(db_path))
    try:
        db.run_sql_file(con, config.SQL_DIR / "schema.sql")
        _load_options(con, data_dir)
        for table, name, columns in TABLES:
            print(name, flush=True)
            _copy(con, table, data_dir / name, columns)
        check(con)
    finally:
        con.close()


def check(con) -> None:
    _stop_if(con, "SELECT COUNT(*) FROM option_chain WHERE date >= DATE '2026-05-01'")
    _stop_if(con, "SELECT COUNT(*) FROM ohlcv WHERE date >= DATE '2026-05-01'")
    _stop_if(con, "SELECT COUNT(*) FROM earnings_calendar WHERE date >= DATE '2026-05-01'")
    _stop_if(con, "SELECT COUNT(*) FROM eps_estimate WHERE date >= DATE '2026-05-01'")
    _stop_if(con, "SELECT COUNT(*) FROM split WHERE ex_date >= DATE '2026-05-01'")
    _stop_if(con, "SELECT COUNT(*) FROM dividend WHERE ex_date >= DATE '2026-05-01'")
    strike_sum = con.execute("SELECT SUM(strike) FROM option_chain").fetchone()[0]
    close_sum = con.execute("SELECT SUM(close) FROM ohlcv").fetchone()[0]
    if not strike_sum or not close_sum:
        raise RuntimeError("strike or close sum is zero")


def _load_options(con, data_dir: Path) -> None:
    files = sorted(data_dir.glob("option_chain_*.csv.gz"))
    if not files:
        raise RuntimeError("no option_chain files")
    for path in files:
        print(path.name, flush=True)
        _copy(
            con,
            "option_chain",
            path,
            "date, act_symbol, expiration, strike, call_put, bid, ask, vol, delta",
        )


def _copy(con, table: str, path: Path, columns: str) -> None:
    con.execute(
        f"INSERT INTO {table} SELECT {columns} FROM read_csv(?, header=true, auto_detect=true)",
        [str(path)],
    )


def _stop_if(con, sql: str) -> None:
    count = con.execute(sql).fetchone()[0]
    if count:
        raise RuntimeError("a row is dated 2026-05-01 or later")


def main() -> None:
    parser = argparse.ArgumentParser(description="Load v3 CSV files into data/v3.duckdb.")
    parser.parse_args()
    load(config.DB_PATH, config.DATA_DIR)


if __name__ == "__main__":
    main()
