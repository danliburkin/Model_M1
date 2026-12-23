"""Count reports that have everything in protocol §5.2."""

from __future__ import annotations

import argparse
import subprocess
from datetime import date

from v2 import db
from v2.calendar_job import session_dates
from v3 import config, returns, window
from v3.lean import lean_on_day

REASONS = (
    "several calendar dates",
    "two period ends on one report date",
    "score window reaches 2026-05-01",
    "no option rows on the two reading days",
    "option rows but no last reading",
    "no earlier reading",
    "under 40 sessions for size",
    "missing close, factor or amount",
)


def run(con, sessions: list[date]) -> dict:
    leans, option_days = _leans_by_month(con, set(sessions))
    prices, closes = _prices(con, set(sessions))
    splits = returns.load_splits(con)
    dividends = returns.load_dividends(con)
    rows = con.execute((config.SQL_DIR / "report_match.sql").read_text(encoding="utf-8")).fetchall()
    reports = _unique_reports(rows)
    mark_shared(reports)
    drops = {reason: 0 for reason in REASONS}
    kept = []
    for report in reports:
        reason = _drop_reason(report, sessions, leans, option_days, prices, closes, splits, dividends)
        if reason:
            drops[reason] += 1
        else:
            kept.append(report)
    return {"drops": drops, "kept": kept, "seen": len(reports)}


def _leans_by_month(con, sessions: set[date]) -> tuple[dict, set]:
    leans = {}
    option_days = set()
    months = con.execute(
        "SELECT DISTINCT date_trunc('month', date) FROM option_chain ORDER BY 1"
    ).fetchall()
    for (month,) in months:
        rows = con.execute(
            """
            SELECT date, act_symbol, expiration, strike, call_put, bid, ask, vol, delta
            FROM option_chain
            WHERE date_trunc('month', date) = ?
            """,
            [month],
        ).fetchall()
        grouped: dict[tuple, list] = {}
        for row in rows:
            day = row[0]
            if day not in sessions:
                continue
            option_days.add((row[1], day))
            grouped.setdefault((row[1], day), []).append(_quote(row))
        for key, quotes in grouped.items():
            lean = lean_on_day(quotes)
            if lean is not None:
                leans[key] = lean
    return leans, option_days


def _quote(row: tuple) -> dict:
    names = config.OPTION_COLUMNS
    return dict(zip(names, row))


def _prices(con, sessions: set[date]) -> tuple[set, dict]:
    prices = set()
    closes = {}
    for day, symbol, close, volume in con.execute(
        "SELECT date, act_symbol, close, volume FROM ohlcv"
    ).fetchall():
        if day not in sessions:
            continue
        if close is None:
            continue
        closes[(symbol, day)] = close
        if volume is not None:
            prices.add((symbol, day))
    return prices, closes


def _unique_reports(rows: list[tuple]) -> list[dict]:
    found = {}
    for symbol, period_end, report_date, when, calendar_dates in rows:
        key = (symbol, period_end)
        found[key] = {
            "symbol": symbol,
            "period_end": period_end,
            "report_date": report_date,
            "when": when,
            "calendar_dates": calendar_dates,
        }
    return list(found.values())


def _drop_reason(report, sessions, leans, option_days, prices, closes, splits, dividends) -> str | None:
    if report["calendar_dates"] > 1:
        return REASONS[0]
    if report.get("shared_date"):
        return REASONS[1]
    ends = window.score_ends(report["report_date"], report["when"], sessions)
    if ends is None or ends[1] >= config.HOLDOUT:
        return REASONS[2]
    last_close = ends[0]
    candidates = window.last_reading_days(last_close, sessions)
    symbol = report["symbol"]
    if not any((symbol, day) in option_days for day in candidates):
        return REASONS[3]
    last = next((day for day in candidates if (symbol, day) in leans), None)
    if last is None:
        return REASONS[4]
    reading_days = {day for sym, day in leans if sym == symbol}
    earlier = window.earlier_day(last, reading_days)
    if earlier is None:
        return REASONS[5]
    if not window.size_ok(symbol, earlier, sessions, prices):
        return REASONS[6]
    if not _closes_ready(symbol, ends, closes):
        return REASONS[7]
    if not returns.move_ready(
        symbol, earlier, last, closes, splits.get(symbol, []), dividends.get(symbol, [])
    ):
        return REASONS[7]
    report["quarter"] = _quarter(report["report_date"])
    return None


def _closes_ready(symbol: str, ends: tuple[date, date], closes: dict) -> bool:
    start, end = ends
    needed = ((symbol, start), (symbol, end), ("SPY", start), ("SPY", end))
    return all(key in closes for key in needed)


def _quarter(day: date) -> str:
    if day.year == 2026 and day.month == 4:
        return "2026-04"
    quarter = (day.month - 1) // 3 + 1
    return f"{day.year}Q{quarter}"


def mark_shared(reports: list[dict]) -> None:
    counts: dict[tuple, int] = {}
    for report in reports:
        if report["calendar_dates"] == 1:
            key = (report["symbol"], report["report_date"])
            counts[key] = counts.get(key, 0) + 1
    for report in reports:
        key = (report["symbol"], report["report_date"])
        report["shared_date"] = report["calendar_dates"] == 1 and counts.get(key, 0) > 1


def code_commit() -> str:
    env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return result.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Count v3 reports and write docs/v3/COUNT.md.")
    parser.parse_args()
    from v3.count_report import write_count

    sessions = session_dates(config.SESSION_START, config.LAST_DATE)
    con = db.connect(str(config.DB_PATH), read_only=True)
    try:
        result = run(con, sessions)
        sql = (config.SQL_DIR / "table_counts.sql").read_text(encoding="utf-8")
        tables = con.execute(sql).fetchall()
        commits = con.execute(
            "SELECT database_name, commit_hash FROM dolt_commit ORDER BY 1"
        ).fetchall()
    finally:
        con.close()
    write_count(config.COUNT_PATH, result, tables, commits, code_commit())


if __name__ == "__main__":
    main()
