"""Build the leans and the drop reasons in data/v3.duckdb, then write docs/v3/COUNT.md."""

from __future__ import annotations

import argparse

from v2 import db
from v2.calendar_job import sessions_covering
from v2.ledger import code_commit
from v3 import config
from v3.count_report import write_count
from v3.export import month_sql, month_starts, read_sql


def build(con) -> None:
    con.execute("SET memory_limit = '2GB'")
    con.execute("CREATE OR REPLACE TABLE session (n INTEGER, date DATE)")
    sessions = sessions_covering(config.SESSION_START, config.LAST_DATE)
    con.executemany("INSERT INTO session VALUES (?, ?)", list(enumerate(sessions)))
    con.execute(
        "CREATE OR REPLACE TABLE option_day AS SELECT DISTINCT o.act_symbol, o.date "
        "FROM option_chain AS o JOIN session AS s ON s.date = o.date"
    )
    con.execute("CREATE OR REPLACE TABLE lean (act_symbol VARCHAR, date DATE, lean DOUBLE)")
    for month in month_starts():
        con.execute(month_sql("lean_month.sql", month))
        print(f"lean {month:%Y-%m}", flush=True)
    con.execute(read_sql("report_state.sql"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Count v3 reports and write docs/v3/COUNT.md.")
    parser.parse_args()
    con = db.connect(str(config.DB_PATH))
    try:
        build(con)
        write_count(con, config.COUNT_PATH, code_commit())
    finally:
        con.close()


if __name__ == "__main__":
    main()
