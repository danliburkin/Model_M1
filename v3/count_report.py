"""Write docs/v3/COUNT.md from the report_state table."""

from __future__ import annotations

from v3 import config
from v3.export import read_sql

REASONS = (
    "several calendar dates",
    "two period ends on one report date",
    "score window reaches 2026-05-01",
    "no option rows on the two reading days",
    "option rows but no last reading",
    "no earlier reading",
    "under 40 sessions for size",
    "split in a window",
    "missing close or amount",
)
QUARTERS = """
    SELECT IF(report_date >= DATE '2026-04-01', '2026-04',
              year(report_date) || 'Q' || quarter(report_date)) AS name, COUNT(*)
    FROM report_state
    WHERE reason IS NULL
    GROUP BY name
    ORDER BY name
"""


def write_count(con, path, code: str) -> None:
    found = dict(con.execute("SELECT reason, COUNT(*) FROM report_state GROUP BY reason").fetchall())
    total = found.get(None, 0)
    lines = ["# Count", "", "## Funnel", "", f"Reports matched: {sum(found.values())}"]
    lines += [f"- {reason}: {found.get(reason, 0)}" for reason in REASONS]
    lines += [f"- have everything: {total}", "", "## Quarters", ""]
    for name, count in con.execute(QUARTERS).fetchall():
        lines.append(f"- {name}: {count}{' under 266' if count < config.QUARTER_MIN else ''}")
    lines += ["", "## Inputs", "", f"Code commit: {code}"]
    for database, commit in con.execute("SELECT * FROM dolt_commit ORDER BY database_name").fetchall():
        lines.append(f"Dolt {database}: {commit}")
    for table, rows, last_date in con.execute(read_sql("table_counts.sql")).fetchall():
        lines.append(f"{table}: {rows} rows, last date {last_date}")
    lines += ["", f"{total} against 15000: {'go' if total >= config.COUNT_GATE else 'stop'}", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
