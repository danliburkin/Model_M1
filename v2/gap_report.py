"""Write docs/v2/checks/gaps.md from the raw database.

A member session is missing a stock bar when Alpaca or Tiingo has no row.
An option session is missing when no option bar exists for that underlying.
QQQ and SPY are checked on every session of the same windows.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from v2 import config, db, gap_units, price_report


@dataclass(frozen=True)
class GapRow:
    """One ticker and source with at least one missing expected session."""

    source: str
    ticker: str
    expected: int
    present: int
    missing: int
    first_missing: date
    last_missing: date
    longest_run: int | None


def write_gaps(con, path: Path | None = None) -> Path:
    """Write the gap check. A filled owner note under the same heading is kept."""
    target = config.CHECKS_DIR / "gaps.md" if path is None else Path(path)
    notes = {}
    if target.is_file():
        notes = price_report.owner_notes(target.read_text(encoding="utf-8"))
    text = gaps_text(con, notes)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def run_cli() -> None:
    """Open raw read-only and write gaps.md."""
    con = db.connect("raw", read_only=True)
    try:
        write_gaps(con)
    finally:
        con.close()


def gaps_text(con, notes: dict | None = None) -> str:
    """The whole check file."""
    kept = {} if notes is None else notes
    rows = gap_rows(con)
    lines = _header()
    _add(lines, "Alpaca stock bars", kept, _source_lines(rows, "alpaca"))
    _add(lines, "Tiingo stock bars", kept, _source_lines(rows, "tiingo"))
    _add(lines, "Option bars", kept, _source_lines(rows, "option"))
    _add(lines, "Empty and error units", kept, gap_units.unit_lines(con))
    return "\n".join(lines)


def gap_rows(con) -> list[GapRow]:
    """Tickers with missing bars. Empty membership or sessions raise."""
    _require_rows(con)
    found = con.execute(_script()).fetchall()
    rows = []
    for source, ticker, expected, present, missing, first, last, run in found:
        longest = None if run is None else int(run)
        rows.append(
            GapRow(
                source,
                ticker,
                int(expected),
                int(present),
                int(missing),
                first,
                last,
                longest,
            )
        )
    return rows


def _require_rows(con) -> None:
    members = con.execute("SELECT COUNT(*) FROM member_day").fetchone()[0]
    if int(members) == 0:
        raise RuntimeError("no membership rows; run members first")
    sessions = con.execute("SELECT COUNT(*) FROM session").fetchone()[0]
    if int(sessions) == 0:
        raise RuntimeError("no session rows; run calendar_job first")


def _script() -> str:
    text = config.GAP_COUNTS_SQL.read_text(encoding="utf-8")
    text = text.replace("__STOCK_START__", config.STOCK_PULL_START.isoformat())
    text = text.replace("__LAST__", config.LAST_INCLUDED_DATE.isoformat())
    text = text.replace("__S2_START__", config.S2_MEMBER_START.isoformat())
    text = text.replace("__PRICE_START__", config.PRICE_HISTORY_START.isoformat())
    text = text.replace("__OPTION_START__", config.OPTION_START.isoformat())
    text = text.replace("__OPTION_END__", config.OPTION_END.isoformat())
    text = text.replace("__REF_VALUES__", _ref_values())
    if "__" in text:
        raise RuntimeError("placeholder left in gap_counts.sql")
    return text


def _ref_values() -> str:
    return ", ".join(f"('{ticker}')" for ticker in config.REFERENCE_TICKERS)


def _header() -> list[str]:
    refs = ", ".join(config.REFERENCE_TICKERS)
    return [
        "# Bar gaps",
        "",
        "Members are checked on membership days. "
        f"{refs} are checked on every session of the same window.",
        (
            "Alpaca stock bars: membership days from "
            f"{config.STOCK_PULL_START.isoformat()} through "
            f"{config.LAST_INCLUDED_DATE.isoformat()}. Both raw and all must exist."
        ),
        (
            "Tiingo stock bars: membership days from "
            f"{config.PRICE_HISTORY_START.isoformat()} through "
            f"{config.LAST_INCLUDED_DATE.isoformat()}, for symbols that were "
            f"members on any session from {config.S2_MEMBER_START.isoformat()}."
        ),
        (
            "Option bars: membership days from "
            f"{config.OPTION_START.isoformat()} through "
            f"{config.OPTION_END.isoformat()}. A name is listed when any of "
            "those days has no option bar. Each option row includes the longest "
            "run of consecutive missing member sessions."
        ),
        (
            "Stock gaps: add a row to data/ticker_alias.csv if the query symbol "
            "differs, then rerun that pull. Option gaps: a long missing run means "
            "a failed pull, so rerun pull_options. Single missing days can be "
            "sessions with no trade."
        ),
        (
            "Empty and error units: the latest job_log row of each download "
            "unit that is empty or error. An older ok row with 0 rows or note "
            "404 no data is listed as empty. A rerun requests those units again."
        ),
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


def _source_lines(rows: list[GapRow], source: str) -> list[str]:
    chosen = [row for row in rows if row.source == source]
    if not chosen:
        return ["No missing bars."]
    headers = ["Ticker", "Expected", "Present", "Missing"]
    if source == "option":
        headers.append("Longest run")
    headers.extend(["First missing", "Last missing"])
    body = [_cells(row, source) for row in chosen]
    return _table(tuple(headers), body)


def _cells(row: GapRow, source: str) -> tuple:
    cells = [row.ticker, row.expected, row.present, row.missing]
    if source == "option":
        cells.append(row.longest_run)
    cells.extend([row.first_missing.isoformat(), row.last_missing.isoformat()])
    return tuple(cells)


def _table(headers, rows) -> list[str]:
    head = "| " + " | ".join(headers) + " |"
    rule = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return [head, rule, *body]
