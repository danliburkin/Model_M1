"""Write source checks: membership, prices, the pilot, CIK candidates, coverage, gaps, SEC, reused."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from nasdaq_100_ticker_history.changes import changes_before, changes_since

from v2 import (
    cik_candidates,
    config,
    coverage_report,
    db,
    gap_report,
    pilot_rank,
    pilot_report,
    price_checks,
    reused_report,
    sec_report,
)


@dataclass(frozen=True)
class SpotCheck:
    """One membership change for the owner to compare with Nasdaq."""

    year: int
    effective: date
    added: tuple[str, ...]
    removed: tuple[str, ...]


def _forward_changes():
    """Yield (date, additions, removals) from oldest to newest.

    changes_before walks backward from 2020 and swaps the two sets.
    """
    earlier = list(changes_before())
    earlier.reverse()
    for event in earlier:
        yield event.effective_date, event.removals, event.additions
    for event in changes_since():
        yield event.effective_date, event.additions, event.removals


def spot_checks() -> list[SpotCheck]:
    """The first package change of each year from 2012 through 2026."""
    chosen = []
    seen = set()
    first = config.SPOT_CHECK_FIRST_YEAR
    last = config.SPOT_CHECK_LAST_YEAR
    for effective, additions, removals in _forward_changes():
        year = effective.year
        if year < first or year > last or year in seen:
            continue
        seen.add(year)
        chosen.append(
            SpotCheck(
                year,
                effective,
                tuple(sorted(additions)),
                tuple(sorted(removals)),
            )
        )
    years = [row.year for row in chosen]
    if years != list(range(first, last + 1)) or len(chosen) != config.MEMBERSHIP_SPOT_CHECKS:
        raise RuntimeError(
            f"expected {config.MEMBERSHIP_SPOT_CHECKS} membership changes, found {len(chosen)}"
        )
    return chosen


def membership_text(rows: list[SpotCheck], notes: dict[tuple[str, str], str]) -> str:
    """Markdown table. The Nasdaq announcement cell stays empty until filled."""
    lines = [
        "# Membership spot-check",
        "",
        "Source: `nasdaq-100-ticker-history` at commit "
        f"`{config.MEMBERSHIP_PACKAGE_COMMIT}`.",
        "Each row is the first membership change of that calendar year in the package.",
        "Write Nasdaq's announcement in the last column.",
        "Any mismatch: stop and record it in STATE.md.",
        "",
        "| Year | Effective date | Added | Removed | Nasdaq announcement |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        key = (str(row.year), row.effective.isoformat())
        note = notes.get(key, "")
        added = ", ".join(row.added)
        removed = ", ".join(row.removed)
        lines.append(
            f"| {row.year} | {row.effective.isoformat()} | {added} | {removed} | {note} |"
        )
    lines.append("")
    return "\n".join(lines)


def _row_cells(line: str) -> list[str] | None:
    if not line.startswith("|"):
        return None
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    if len(cells) != 5:
        return None
    return cells


def saved_notes(text: str) -> dict[tuple[str, str], str]:
    """Announcements already written, keyed by year and effective date."""
    notes = {}
    for line in text.splitlines():
        cells = _row_cells(line)
        if cells is None or not cells[0].isdigit():
            continue
        notes[(cells[0], cells[1])] = cells[4]
    return notes


def write_membership(path: Path | None = None) -> Path:
    """Write the spot-check. A filled announcement for the same row is kept."""
    target = config.CHECKS_DIR / "membership.md" if path is None else Path(path)
    notes = {}
    if target.is_file():
        notes = saved_notes(target.read_text(encoding="utf-8"))
    text = membership_text(spot_checks(), notes)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Write a source check.")
    parser.add_argument(
        "check",
        choices=[
            "membership",
            "prices",
            "pilot-pick",
            "pilot",
            "cik-candidates",
            "coverage",
            "gaps",
            "sec",
            "reused",
        ],
    )
    args = parser.parse_args()
    if args.check == "membership":
        write_membership()
    elif args.check == "prices":
        price_checks.run_cli()
    elif args.check == "pilot-pick":
        _print_median()
    elif args.check == "cik-candidates":
        cik_candidates.run_cli()
    elif args.check == "coverage":
        _write_coverage()
    elif args.check == "gaps":
        gap_report.run_cli()
    elif args.check == "sec":
        sec_report.run_cli()
    elif args.check == "reused":
        reused_report.run_cli()
    else:
        _write_pilot()


def _print_median() -> None:
    con = db.connect("raw", read_only=True)
    try:
        print(pilot_rank.median_member(con))
    finally:
        con.close()


def _write_pilot() -> None:
    con = db.connect("research", read_only=True)
    try:
        pilot_report.write_pilot(con)
    finally:
        con.close()


def _write_coverage() -> None:
    con = db.connect("research", read_only=True)
    try:
        coverage_report.write_coverage(con)
    finally:
        con.close()


if __name__ == "__main__":
    main()
