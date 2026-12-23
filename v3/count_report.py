"""Write docs/v3/COUNT.md from a count result."""

from __future__ import annotations

from v3 import config
from v3.count import REASONS


def write_count(path, result: dict, tables: list, commits: list, code: str) -> None:
    lines = ["# Count", "", "## Funnel", ""]
    lines.append(f"Reports matched: {result['seen']}")
    for reason in REASONS:
        lines.append(f"- {reason}: {result['drops'][reason]}")
    lines.append(f"- have everything: {len(result['kept'])}")
    lines.extend(["", "## Quarters", ""])
    counts: dict[str, int] = {}
    for report in result["kept"]:
        counts[report["quarter"]] = counts.get(report["quarter"], 0) + 1
    for quarter in sorted(counts):
        mark = " under 266" if counts[quarter] < config.QUARTER_MIN else ""
        lines.append(f"- {quarter}: {counts[quarter]}{mark}")
    lines.extend(["", "## Inputs", "", f"Code commit: {code}"])
    for name, commit_hash in commits:
        lines.append(f"Dolt {name}: {commit_hash}")
    for table, rows, last_date in tables:
        lines.append(f"{table}: {rows} rows, last date {last_date}")
    total = len(result["kept"])
    decision = "go" if total >= config.COUNT_GATE else "stop"
    lines.extend(["", f"{total} against 15000: {decision}", ""])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
