"""Markdown for docs/v2/checks/prices.md."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from v2 import config, price_rules


@dataclass(frozen=True)
class RequestLine:
    """One HTTP try, with the key already removed from the URL."""

    url: str
    status: int | None
    rows: int | None


@dataclass(frozen=True)
class CheckResult:
    """One check: its verdict, the numbers, and the requests that produced them."""

    name: str
    status: str
    detail: str
    requests: tuple[RequestLine, ...]


def report(results: list[CheckResult], notes: dict[str, list[str]] | None = None) -> str:
    """The whole check file. Each check is followed by its own request list."""
    kept = {} if notes is None else notes
    lines = [
        "# Price-source checks",
        "",
        "Feed, volume, the NVDA split, and CELG.",
        "PASS meets the rule. FAIL is the failure named in the protocol.",
        "EXPLAIN means the volume ratio does not qualify until the gap is written here.",
        "",
    ]
    for result in results:
        lines.append(f"## {result.name}")
        lines.append("")
        lines.append(f"Status: {result.status}")
        lines.append("")
        for note in kept.get(result.name, []):
            lines.append(note)
            lines.append("")
        lines.append(result.detail)
        lines.append("")
        lines.extend(_request_table(result.requests))
        lines.append("")
    return "\n".join(lines)


def owner_notes(text: str) -> dict[str, list[str]]:
    """Lines the owner wrote, grouped by the `## ` heading above them."""
    found: dict[str, list[str]] = {}
    heading = ""
    for line in text.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
        elif line.startswith(config.OWNER_NOTE_PREFIX):
            found.setdefault(heading, []).append(line)
    return found


def feed_detail(has_bar: bool, error: str | None, status: str) -> str:
    """What the feed check asked for, and the §2.3 sentence on FAIL."""
    lines = [
        f"{config.VOLUME_CHECK_TICKER} on {config.VOLUME_CHECK_END.isoformat()}, "
        f"feed={config.ALPACA_STOCK_FEED}, adjustment=raw.",
        "Bar on that session: " + ("yes" if has_bar else "no") + ".",
    ]
    if error:
        lines.append(error)
    if status == "FAIL":
        lines.append(
            "Protocol §2.3: if no consolidated VWAP source qualifies, "
            "S1 stops until an amendment is committed."
        )
    return "\n".join(lines)


def volume_detail(sessions, left: dict, right: dict, median, errors: list[str], status: str) -> str:
    """The ten ratios, then FAIL or EXPLAIN in words."""
    shown = _ratio(median) if median is not None else "n/a"
    lines = [
        "Median of Alpaca raw volume divided by Tiingo volume, over the "
        f"{config.VOLUME_CHECK_SESSIONS} sessions ending "
        f"{config.VOLUME_CHECK_END.isoformat()}.",
        f"Median ratio: {shown}.",
        f"PASS is {config.VOLUME_RATIO_MIN} to {config.VOLUME_RATIO_MAX}. "
        f"Below {config.VOLUME_RATIO_FAIL_BELOW} is FAIL.",
        "",
        "| Date | Alpaca volume | Tiingo volume | Ratio |",
        "| --- | --- | --- | --- |",
    ]
    for day in sessions:
        lines.append(_volume_row(day, left, right))
    lines.extend(errors)
    if status == "FAIL":
        lines.append(
            f"Median below {config.VOLUME_RATIO_FAIL_BELOW}: "
            "the source is a single-exchange feed and fails."
        )
    elif status == "EXPLAIN":
        lines.append(
            "The source does not qualify until this gap is explained in this file."
        )
    return "\n".join(lines)


def split_detail(before: date, day: date, ratios: tuple, factor, errors: list[str], status: str) -> str:
    """The four close ratios, the split factor, and the Alpaca implied factor."""
    raw, adjusted, close, adj = ratios
    band = f"{config.SPLIT_MOVE_BAND:.0%}"
    lines = [
        f"{config.SPLIT_CHECK_TICKER} {config.SPLIT_CHECK_FACTOR}:1 "
        f"effective {day.isoformat()}. Previous session {before.isoformat()}.",
        f"Alpaca raw close ratio: {_ratio(raw)}.",
        f"Alpaca adjusted close ratio: {_ratio(adjusted)}.",
        f"Tiingo close ratio: {_ratio(close)}.",
        f"Tiingo adjusted close ratio: {_ratio(adj)}.",
        f"Tiingo split factor: {_ratio(factor)}.",
        f"Alpaca implied factor: {_ratio(price_rules.implied_factor(raw, adjusted))}.",
        f"The raw ratio should be within {band} of {config.SPLIT_CHECK_FACTOR}. "
        f"The adjusted ratio should be within {band} of 1. "
        f"The Tiingo split factor should be {config.SPLIT_CHECK_FACTOR}.",
    ]
    lines.extend(errors)
    if status == "FAIL":
        lines.append(
            "FAIL: the raw series did not jump, the adjusted series was not "
            "continuous, or the factor was not 10."
        )
    return "\n".join(lines)


def delisted_detail(dates: list[date], error: str | None, status: str) -> str:
    """First and last CELG dates. A later date is a stray row. FAIL quotes §1.3."""
    if dates:
        first, last_day = min(dates).isoformat(), max(dates).isoformat()
        span = f"First date: {first}. Last date: {last_day}. Rows: {len(dates)}."
    else:
        span = "No rows."
    lines = [
        f"{config.DELISTED_CHECK_TICKER} from "
        f"{config.DELISTED_REQUEST_START.isoformat()} through "
        f"{config.DELISTED_REQUEST_END.isoformat()}.",
        span,
    ]
    stray = price_rules.stray_dates(dates)
    if stray:
        shown = ", ".join(day.isoformat() for day in stray)
        word = "row" if len(stray) == 1 else "rows"
        lines.append(f"Stray {word} after {config.DELISTED_LAST_SESSION.isoformat()}: {shown}.")
    if error:
        lines.append(error)
    if status == "FAIL":
        lines.append(
            "Protocol §1.3: the S2 universe becomes the members on 2026-04-30, "
            "and every S2 result says it was estimated on that survivor sample."
        )
    return "\n".join(lines)


def _request_table(rows: tuple[RequestLine, ...]) -> list[str]:
    lines = ["| URL | Status | Rows |", "| --- | --- | --- |"]
    if not rows:
        lines.append("|  |  |  |")
        return lines
    for row in rows:
        status = "" if row.status is None else str(row.status)
        count = "" if row.rows is None else str(row.rows)
        lines.append(f"| {row.url} | {status} | {count} |")
    return lines


def _volume_row(day: date, left: dict, right: dict) -> str:
    alpaca = left.get(day)
    tiingo = right.get(day)
    ratio = None if alpaca is None or tiingo is None or tiingo == 0 else alpaca / tiingo
    return f"| {day.isoformat()} | {_vol(alpaca)} | {_vol(tiingo)} | {_ratio(ratio)} |"


def _ratio(value) -> str:
    if value is None:
        return ""
    return f"{value:.4f}"


def _vol(value) -> str:
    if value is None:
        return ""
    if float(value) == int(value):
        return str(int(value))
    return f"{value:.4f}"
