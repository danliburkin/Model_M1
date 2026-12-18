"""Write docs/v2/checks/pilot.md from the research database.

The median member is ranked the same way as pilot-pick. An owner line that
starts with EXPLAIN (owner is kept under the same heading.
"""

from __future__ import annotations

from pathlib import Path

from v2 import config, pilot_counts, pilot_drops, pilot_rank, price_report


def write_pilot(con, path: Path | None = None) -> Path:
    """Write the pilot check. A filled owner note under the same heading is kept."""
    target = config.CHECKS_DIR / "pilot.md" if path is None else Path(path)
    notes = {}
    if target.is_file():
        notes = price_report.owner_notes(target.read_text(encoding="utf-8"))
    text = pilot_text(con, notes)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def pilot_text(con, notes: dict | None = None) -> str:
    """The whole check file."""
    kept = {} if notes is None else notes
    ranked = pilot_rank.ranked_members(con)
    median = pilot_rank.median_of(ranked)
    names = pilot_rank.names_with(median)
    lines = _header(ranked, median, names)
    _add(lines, "Usable share", kept, _usable_lines(con, names))
    _add(lines, "Points, fits and statuses", kept, _point_lines(con, names))
    _add(lines, "Feature statuses", kept, _feature_lines(con, names))
    _add(lines, "Drops by filter", kept, _drop_lines(con, names))
    _add(lines, "Contracts not kept", kept, _contract_lines(con, names))
    return "\n".join(lines)


def _header(ranked, median: str, names: tuple[str, ...]) -> list[str]:
    index = len(ranked) // 2
    volume = ranked[index][1]
    start = config.PILOT_START.isoformat()
    end = config.PILOT_END.isoformat()
    return [
        "# Pilot",
        "",
        f"Sessions {start} through {end}.",
        (
            f"Median member {median}, index {index} of {len(ranked)} members "
            f"on {config.PILOT_RANK_DATE.isoformat()} "
            "(counting from 0, lowest January raw dollar volume first)."
        ),
        f"That member's January dollar volume is {volume:.2f}. Ties break by ticker.",
        "Tickers: " + ", ".join(names) + ".",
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


def _usable_lines(con, names) -> list[str]:
    rows = pilot_counts.usable_rows(con, names)
    lines = [
        "Usable means ATM30, SKEW30 and TERM are all present.",
        "The share is usable sessions divided by the sessions in the window.",
        "A session with no coverage row is not usable.",
        "",
    ]
    body = [
        (row.ticker, row.sessions, row.usable, f"{row.usable / row.sessions:.3f}")
        for row in rows
    ]
    lines.extend(_table(("Ticker", "Sessions", "Usable", "Share"), body))
    return lines


def _point_lines(con, names) -> list[str]:
    rows = pilot_counts.smile_rows(con, names)
    lines = [
        "One row per ticker and expiry.",
        "Points are solved vols. Fits are smiles stored with no status.",
        "Dividend counts sessions with an ex-date in (session, expiry].",
        "",
    ]
    if not rows:
        lines.append("No smile and no unsolved vol in the window.")
        return lines
    body = [_point(row) for row in rows]
    lines.extend(_table(_POINT_HEAD, body))
    lines.append("")
    lines.append(_dividend_sentence(rows))
    return lines


_POINT_HEAD = (
    "Ticker", "Expiry", "Sessions", "Points", "Fits",
    "too_few_points", "bad_fit", "other", "Dividend", "no_solution",
)


def _point(row) -> tuple:
    return (
        row.ticker, row.expiry.isoformat(), row.sessions, row.points, row.fits,
        row.too_few, row.bad_fit, row.other, row.dividend, row.no_solution,
    )


def _dividend_sentence(rows) -> str:
    named = [
        f"{row.ticker} {row.expiry.isoformat()}"
        for row in rows
        if row.dividend
    ]
    if not named:
        return "No expiry in the window has an ex-dividend date."
    return "Expiries with a dividend in the window: " + ", ".join(named) + "."


def _feature_lines(con, names) -> list[str]:
    rows = pilot_counts.status_rows(con, names)
    lines = [
        "Feature status is per ticker and session. Smiles are per expiry.",
        "A row whose features all resolved has no status word and is counted as kept.",
        "",
    ]
    if not rows:
        lines.append("No feature row in the window.")
        return lines
    body = [(row.ticker, row.status, row.sessions) for row in rows]
    lines.extend(_table(("Ticker", "Status", "Sessions"), body))
    return lines


def _drop_lines(con, names) -> list[str]:
    rows = pilot_drops.drop_rows(con, names)
    lines = [
        "Each contract-day is counted once, at the first reason it is left out.",
        "The columns run in that order: " + ", ".join(config.BAR_SKIP_REASONS) + ".",
        "",
    ]
    if not rows:
        lines.append("No contract-day in the window was removed by a filter.")
        return lines
    headers = ("Ticker", "Expiry", *config.BAR_SKIP_REASONS)
    body = [_drop(row) for row in rows]
    lines.extend(_table(headers, body))
    return lines


def _drop(row) -> tuple:
    counts = [row.counts.get(reason, 0) for reason in config.BAR_SKIP_REASONS]
    return (row.ticker, row.expiry.isoformat(), *counts)


def _contract_lines(con, names) -> list[str]:
    first, last = pilot_drops.listed_expiries()
    rows = pilot_drops.contract_drops(con, names)
    lines = [
        "Kept is false. The expiry is one the pilot pull would list, "
        f"{first.isoformat()} through {last.isoformat()}.",
        "",
    ]
    if not rows:
        lines.append("No contract was dropped.")
        return lines
    body = [
        (row.ticker, row.expiry.isoformat(), row.reason, row.contracts)
        for row in rows
    ]
    lines.extend(_table(("Ticker", "Expiry", "Reason", "Contracts"), body))
    return lines


def _table(headers, rows) -> list[str]:
    head = "| " + " | ".join(headers) + " |"
    rule = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = [
        "| " + " | ".join(str(cell) for cell in row) + " |"
        for row in rows
    ]
    return [head, rule, *body]
