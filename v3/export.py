"""Export holdout-safe Dolt queries to data/v3 CSV files."""

from __future__ import annotations

import argparse
import gzip
import shutil
import subprocess
from datetime import date

from v3 import config

TABLES = (
    ("earnings", "earnings_calendar"),
    ("earnings", "eps_history"),
    ("earnings", "eps_estimate"),
    ("stocks", "split"),
    ("stocks", "dividend"),
    ("stocks", "ohlcv"),
)


def next_month(day: date) -> date:
    return date(day.year + day.month // 12, day.month % 12 + 1, 1)


def month_starts() -> list[date]:
    months = [config.OPTION_FIRST_MONTH]
    while months[-1] < config.OPTION_LAST_MONTH:
        months.append(next_month(months[-1]))
    return months


def read_sql(name: str) -> str:
    return (config.SQL_DIR / name).read_text(encoding="utf-8")


def month_sql(name: str, month: date) -> str:
    return read_sql(name).replace("__START__", str(month)).replace("__END__", str(next_month(month)))


def clone_commits() -> str:
    lines = ["database_name,commit_hash"]
    for database in ("options", "stocks", "earnings"):
        answer = subprocess.run(
            ["dolt", "sql", "-r", "csv", "-q", read_sql("dolt_commit.sql")],
            cwd=config.DOLT_ROOT / database, check=True, capture_output=True, text=True,
        )
        lines.append(f"{database},{answer.stdout.split()[-1]}")
    return "\n".join(lines) + "\n"


def check_commits() -> None:
    """Stop when a clone changed after the first exported file."""
    path = config.DATA_DIR / "dolt_commit.csv.gz"
    now = clone_commits()
    if path.exists() and gzip.decompress(path.read_bytes()).decode() != now:
        raise RuntimeError("a Dolt clone changed: empty data/v3 and export again")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(now.encode()))


def export_file(database: str, query: str, name: str) -> None:
    """Stream one query into a gzip file. A finished file is kept."""
    target = config.DATA_DIR / f"{name}.csv.gz"
    if target.exists():
        print(f"{name}: already there", flush=True)
        return
    part = target.with_suffix(".part")
    with gzip.open(part, "wb", compresslevel=1) as out:
        dolt = subprocess.Popen(
            ["dolt", "sql", "-r", "csv", "-q", query],
            cwd=config.DOLT_ROOT / database, stdout=subprocess.PIPE,
        )
        shutil.copyfileobj(dolt.stdout, out)
        if dolt.wait() != 0:
            raise RuntimeError(f"dolt failed for {name}")
    part.rename(target)
    print(f"{name}: {target.stat().st_size / 1e6:.1f} MB", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export the v3 count inputs from the Dolt clones.")
    parser.parse_args()
    check_commits()
    for database, name in TABLES:
        export_file(database, read_sql(f"{name}.sql"), name)
    for month in month_starts():
        export_file("options", month_sql("option_month.sql", month), f"option_chain_{month:%Y-%m}")


if __name__ == "__main__":
    main()
