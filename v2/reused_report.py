"""Write docs/v2/checks/reused.md: member years whose mapped CIK filed no periodic report."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from v2 import config, db, price_report


@dataclass(frozen=True)
class ReusedRow:
    """One ticker, year and CIK with membership days and no periodic filing."""

    ticker: str
    year: int
    cik: int
    days: int


def write_reused(con, path: Path | None = None) -> Path:
    """Write the reused-ticker check. A filled owner note under the same heading is kept."""
    target = config.CHECKS_DIR / "reused.md" if path is None else Path(path)
    notes = {}
    if target.is_file():
        notes = price_report.owner_notes(target.read_text(encoding="utf-8"))
    text = reused_text(con, notes)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def run_cli() -> None:
    """Open raw read-only and write reused.md."""
    con = db.connect("raw", read_only=True)
    try:
        write_reused(con)
    finally:
        con.close()


def reused_text(con, notes: dict | None = None) -> str:
    """The whole check file."""
    kept = {} if notes is None else notes
    rows = reused_rows(con)
    lines = _header()
    _add(lines, "Known cases", kept, _known_lines(rows))
    _add(lines, "Years with no periodic filing", kept, _fail_lines(rows))
    return "\n".join(lines)


def reused_rows(con) -> list[ReusedRow]:
    """Ticker-years whose mapped CIK filed no periodic report. Empty membership raises."""
    _require_rows(con)
    found = con.execute(config.REUSED_YEARS_SQL.read_text(encoding="utf-8")).fetchall()
    return [
        ReusedRow(ticker, int(year), int(cik), int(days))
        for ticker, year, cik, days in found
    ]


def _require_rows(con) -> None:
    members = con.execute("SELECT COUNT(*) FROM member_day").fetchone()[0]
    if int(members) == 0:
        raise RuntimeError("no membership rows; run members first")
    mapped = con.execute("SELECT COUNT(*) FROM cik_map").fetchone()[0]
    if int(mapped) == 0:
        raise RuntimeError("no cik_map rows; run ciks first")


def _header() -> list[str]:
    forms = ", ".join(config.PERIODIC_FORMS)
    return [
        "# Reused or wrongly mapped tickers",
        "",
        (
            "A member symbol and calendar year is listed when the symbol has "
            "membership days and a CIK mapped on those days filed no "
            f"{forms} in that year."
        ),
        "The CIK is the cik_map row whose dates cover the membership day.",
        "One periodic filing in the calendar year is enough, including a single 20-F.",
        "Unmapped membership days are listed by checks sec, not here.",
        "For each listed year, correct data/cik_manual.csv, then rerun ciks and pull_sec.",
        "",
    ]


def _add(lines: list[str], title: str, notes: dict, body: list[str]) -> None:
    lines.append(f"## {title}")
    lines.append("")
    for note in notes.get(title, []):
        lines.append(note)
        lines.append("")
    lines.extend(body)
    lines.append("")


def _known_lines(rows: list[ReusedRow]) -> list[str]:
    lines = [
        "These symbols are listed whether or not they fail (STATE.md, 2026-12-18).",
        "",
    ]
    body = []
    for ticker in config.REUSED_TICKERS:
        years = sorted({row.year for row in rows if row.ticker == ticker})
        shown = ", ".join(str(year) for year in years) if years else "none"
        body.append((ticker, shown))
    lines.extend(_table(("Ticker", "Years with no periodic filing"), body))
    return lines


def _fail_lines(rows: list[ReusedRow]) -> list[str]:
    if not rows:
        return ["No reused or wrongly mapped ticker-year."]
    body = [(row.ticker, row.year, row.cik, row.days) for row in rows]
    return _table(("Ticker", "Year", "CIK", "Membership days"), body)


def _table(headers, rows) -> list[str]:
    head = "| " + " | ".join(headers) + " |"
    rule = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return [head, rule, *body]
