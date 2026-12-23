"""Export holdout-safe Dolt queries to data/v3 CSV files."""

from __future__ import annotations

import argparse
import gzip
import subprocess
from datetime import date
from pathlib import Path

from v3 import config


def month_starts() -> list[date]:
    months = []
    year, month = config.OPTION_FIRST_MONTH.year, config.OPTION_FIRST_MONTH.month
    while date(year, month, 1) <= config.OPTION_LAST_MONTH:
        months.append(date(year, month, 1))
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return months


def next_month(day: date) -> date:
    if day.month == 12:
        return date(day.year + 1, 1, 1)
    return date(day.year, day.month + 1, 1)


def read_sql(name: str) -> str:
    return (config.SQL_DIR / name).read_text(encoding="utf-8")


def run_dolt(clone: Path, query: str, runner=subprocess.run) -> str:
    result = runner(
        ["dolt", "sql", "-r", "csv", "-q", query],
        cwd=clone,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def write_csv(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(text)


def export_all(runner=subprocess.run) -> None:
    root = config.DOLT_ROOT
    for month in month_starts():
        query = read_sql("option_month.sql")
        query = query.replace("__START__", month.isoformat())
        query = query.replace("__END__", next_month(month).isoformat())
        text = run_dolt(root / "options", query, runner)
        write_csv(config.DATA_DIR / f"option_chain_{month:%Y-%m}.csv.gz", text)
    _export_one(root / "stocks", "ohlcv.sql", "ohlcv.csv.gz", runner)
    _export_one(root / "stocks", "split.sql", "split.csv.gz", runner)
    _export_one(root / "stocks", "dividend.sql", "dividend.csv.gz", runner)
    _export_one(root / "earnings", "earnings_calendar.sql", "earnings_calendar.csv.gz", runner)
    _export_one(root / "earnings", "eps_history.sql", "eps_history.csv.gz", runner)
    _export_one(root / "earnings", "eps_estimate.sql", "eps_estimate.csv.gz", runner)
    _write_commits(runner)


def _export_one(clone: Path, sql_name: str, file_name: str, runner) -> None:
    text = run_dolt(clone, read_sql(sql_name), runner)
    write_csv(config.DATA_DIR / file_name, text)


def _write_commits(runner) -> None:
    lines = ["database_name,commit_hash"]
    for name in ("options", "stocks", "earnings"):
        text = run_dolt(config.DOLT_ROOT / name, read_sql("dolt_commit.sql"), runner)
        commit_hash = text.strip().splitlines()[-1]
        lines.append(f"{name},{commit_hash}")
    write_csv(config.DATA_DIR / "dolt_commit.csv.gz", "\n".join(lines) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export v3 count inputs from the Dolt clones.")
    parser.parse_args()
    export_all()


if __name__ == "__main__":
    main()
