"""Write docs/v2/checks/coverage.md from the research database.

Usable and eligible counts are per ticker and month. An owner line that
starts with EXPLAIN (owner is kept under the same heading.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from v2 import config, price_report


@dataclass(frozen=True)
class MonthCount:
    """One ticker and month: sessions, usable days and eligible days."""

    ticker: str
    month: str
    sessions: int
    usable: int
    eligible: int


def write_coverage(con, path: Path | None = None) -> Path:
    """Write the coverage check. A filled owner note under the same heading is kept."""
    target = config.CHECKS_DIR / "coverage.md" if path is None else Path(path)
    notes = {}
    if target.is_file():
        notes = price_report.owner_notes(target.read_text(encoding="utf-8"))
    text = coverage_text(con, notes)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def coverage_text(con, notes: dict | None = None) -> str:
    """The whole check file."""
    kept = {} if notes is None else notes
    rows = month_counts(con)
    lines = _header()
    _add(lines, "Counts", kept, _count_lines(rows))
    _add(lines, "Ticker totals", kept, _total_lines(rows))
    _add(lines, "Drops", kept, _drop_lines(con, rows))
    return "\n".join(lines)


def month_counts(con) -> list[MonthCount]:
    """One row per ticker and month. An empty option window raises."""
    _require_sessions(con)
    found = con.execute(_script()).fetchall()
    return [
        MonthCount(ticker, month, int(sessions), int(usable), int(eligible))
        for ticker, month, sessions, usable, eligible in found
    ]


def _require_sessions(con) -> None:
    row = con.execute(
        """
        SELECT COUNT(*)
        FROM session
        WHERE date >= ? AND date <= ?
        """,
        [config.OPTION_START, config.OPTION_END],
    ).fetchone()
    if int(row[0]) == 0:
        start = config.OPTION_START.isoformat()
        end = config.OPTION_END.isoformat()
        raise RuntimeError(f"no sessions from {start} through {end}")


def _script() -> str:
    text = config.COVERAGE_COUNTS_SQL.read_text(encoding="utf-8")
    text = text.replace("__OPTION_START__", config.OPTION_START.isoformat())
    text = text.replace("__OPTION_END__", config.OPTION_END.isoformat())
    text = text.replace("__REF_VALUES__", _ref_values())
    if "__" in text:
        raise RuntimeError("placeholder left in coverage_counts.sql")
    return text


def _ref_values() -> str:
    return ", ".join(f"('{ticker}')" for ticker in config.REFERENCE_TICKERS)


def _header() -> list[str]:
    start = config.OPTION_START.isoformat()
    end = config.OPTION_END.isoformat()
    refs = ", ".join(config.REFERENCE_TICKERS)
    return [
        "# Coverage",
        "",
        f"Sessions {start} through {end}.",
        "Usable means ATM30, SKEW30 and TERM are all present.",
        (
            f"Eligible means usable on at least {config.ELIGIBLE_MIN} of the "
            f"previous {config.COVERAGE_SESSIONS} sessions."
        ),
        "A session with no coverage row is not usable and not eligible.",
        f"Members are counted on membership days. {refs} are counted on every session.",
        "Drops count each contract-day once, first failure, F9 order.",
        "dividend_in_window is the number of expiry fits with that flag.",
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


def _count_lines(rows: list[MonthCount]) -> list[str]:
    lines = [
        "One row per ticker and calendar month.",
        "",
    ]
    if not rows:
        lines.append("No ticker-month in the option window.")
        return lines
    body = [
        (row.ticker, row.month, row.sessions, row.usable, row.eligible)
        for row in rows
    ]
    lines.extend(_table(("Ticker", "Month", "Sessions", "Usable", "Eligible"), body))
    return lines


def _total_lines(rows: list[MonthCount]) -> list[str]:
    lines = [
        "Sessions, usable days and eligible days summed over the option window.",
        "",
    ]
    totals = _totals(rows)
    if not totals:
        lines.append("No ticker in the option window.")
        return lines
    lines.extend(_table(("Ticker", "Sessions", "Usable", "Eligible"), totals))
    return lines


def _drop_lines(con, rows: list[MonthCount]) -> list[str]:
    lines = [
        "One row per ticker, summed over the months surface stored.",
        "",
    ]
    tickers = sorted({row.ticker for row in rows})
    if not tickers:
        lines.append("No ticker in the option window.")
        return lines
    found = _drop_totals(con)
    headers = ("Ticker", *config.BAR_SKIP_REASONS, "dividend_in_window")
    body = []
    for ticker in tickers:
        counts = found.get(ticker, _zero_drops())
        body.append((ticker, *[counts[name] for name in headers[1:]]))
    lines.extend(_table(headers, body))
    return lines


def _drop_totals(con) -> dict[str, dict[str, int]]:
    names = (*config.BAR_SKIP_REASONS, "dividend_in_window")
    columns = ", ".join(f"CAST(SUM({name}) AS INTEGER)" for name in names)
    found = {}
    query = f"SELECT underlying, {columns} FROM surface_month GROUP BY underlying"
    for raw in con.execute(query).fetchall():
        found[raw[0]] = {name: int(value or 0) for name, value in zip(names, raw[1:])}
    return found


def _zero_drops() -> dict[str, int]:
    counts = {reason: 0 for reason in config.BAR_SKIP_REASONS}
    counts["dividend_in_window"] = 0
    return counts


def _totals(rows: list[MonthCount]) -> list[tuple]:
    found: dict[str, list[int]] = {}
    for row in rows:
        bucket = found.setdefault(row.ticker, [0, 0, 0])
        bucket[0] += row.sessions
        bucket[1] += row.usable
        bucket[2] += row.eligible
    return [(ticker, *found[ticker]) for ticker in sorted(found)]


def _table(headers, rows) -> list[str]:
    head = "| " + " | ".join(headers) + " |"
    rule = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = [
        "| " + " | ".join(str(cell) for cell in row) + " |"
        for row in rows
    ]
    return [head, rule, *body]
