"""The one run of the v3 test. It writes docs/v3/RESULT.md and one ledger line."""

from __future__ import annotations

import argparse
import subprocess
from datetime import datetime, timezone

import numpy as np

from v2 import db, ledger
from v3 import config, count, gaps
from v3.export import read_sql
from v3.run_report import write_result

SORTED_ANEW = ("any event", "own day", "own day, main readings")
MAIN_FLAGS = (
    "missed estimate", "met estimate exactly",
    "estimate cut", "estimate unchanged", "estimate raised", "estimate no data", "top 2%",
)


def uncommitted() -> str:
    return subprocess.run(
        ["git", "status", "--porcelain", "--", "v2", "v3", "docs/protocol_v3.md"],
        cwd=config.ROOT, check=True, capture_output=True, text=True,
    ).stdout


def check_ready(con) -> None:
    """Stop after an earlier run, with uncommitted code, or when a fresh count is below the gate."""
    if config.LEDGER_PATH.exists() and '"stage":"v3"' in config.LEDGER_PATH.read_text(encoding="utf-8"):
        raise RuntimeError("the v3 test has already run")
    if uncommitted():
        raise RuntimeError(f"commit these files first:\n{uncommitted()}")
    count.build(con)
    complete = con.execute("SELECT COUNT(*) FROM report_state WHERE reason IS NULL").fetchone()[0]
    if complete < config.COUNT_GATE:
        raise RuntimeError(f"{complete} reports are fewer than {config.COUNT_GATE}: no run")


def pick_dates(con) -> None:
    """§9.4: one eligible date per quarter and symbol."""
    generator = np.random.default_rng(0)
    groups = con.execute(
        "SELECT quarter, act_symbol, COUNT(*) FROM eligible GROUP BY ALL ORDER BY quarter, act_symbol"
    ).fetchall()
    con.execute("CREATE OR REPLACE TABLE pick (quarter DATE, act_symbol VARCHAR, place INTEGER)")
    if groups:
        con.executemany(
            "INSERT INTO pick VALUES (?, ?, ?)",
            [(quarter, symbol, int(generator.integers(dates)) + 1) for quarter, symbol, dates in groups],
        )


def build(con) -> None:
    print("returns, sizes and groups", flush=True)
    con.execute("SET memory_limit = '1GB'")
    con.execute(read_sql("reading.sql"))
    con.execute(read_sql("eligible.sql"))
    pick_dates(con)
    for name in ("event", "measured", "sorted", "gap_row"):
        con.execute(read_sql(f"{name}.sql"))
    counted, measured = con.execute(
        "SELECT (SELECT COUNT(*) FROM report_state WHERE reason IS NULL), "
        "(SELECT COUNT(*) FROM measured WHERE study = 'main')"
    ).fetchone()
    if counted != measured:
        raise RuntimeError(f"{counted} reports were counted, but {measured} were measured")


def compute(con) -> dict:
    main = gaps.quarter_gaps(con, "main", gaps.MIN_SIDE)
    if main["average"] is None:
        raise RuntimeError("fewer than two quarters enter")
    quarters = [row["quarter"] for row in main["quarters"]]
    print(f"{gaps.SHUFFLES} shuffles", flush=True)
    shuffles = gaps.shuffle_check(con, main)
    side = {name: gaps.quarter_gaps(con, name, 1, quarters) for name in MAIN_FLAGS}
    side |= {name: gaps.quarter_gaps(con, name, gaps.MIN_SIDE) for name in SORTED_ANEW}
    return {"label": gaps.label(main, shuffles["reach"]), "main": main, "shuffles": shuffles, "side": side}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the v3 test once, on the owner's laptop.")
    parser.parse_args()
    con = db.connect(str(config.DB_PATH))
    try:
        check_ready(con)
        build(con)
        results = compute(con)
        counts = con.execute(read_sql("run_counts.sql")).fetchall()
        record = {
            "stage": "v3",
            "utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "protocol_commit": ledger.protocol_commit("docs/protocol_v3.md"),
            "code_commit": ledger.code_commit(),
            "dolt_commits": dict(con.execute("SELECT * FROM dolt_commit").fetchall()),
            "snapshot": ledger.snapshot(con),
            "results": results,
            "drop_counts": dict(counts),
        }
    finally:
        con.close()
    write_result(config.RESULT_PATH, record)
    ledger.append(config.LEDGER_PATH, record)
    print(f"wrote {config.RESULT_PATH}")


if __name__ == "__main__":
    main()
