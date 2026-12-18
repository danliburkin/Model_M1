"""Price-source checks. Writes docs/v2/checks/prices.md.

One Alpaca request asks for AAPL on 2026-04-30 with feed=sip. Volume is
Alpaca raw volume divided by Tiingo volume on the ten sessions ending
that day. The split check compares the session before 2024-06-10 with
that day. CELG is requested for the whole of 2019.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from exchange_calendars import get_calendar

from v2 import config, db, price_fetch, price_report, price_rules, pull_stocks, pull_tiingo


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def sessions_ending(end, count: int) -> list:
    """The last `count` XNYS sessions, including `end`."""
    dates = _sessions_between(end - timedelta(days=count * 4), end)
    if not dates or dates[-1] != end:
        raise RuntimeError(f"{end.isoformat()} is not an XNYS session")
    if len(dates) < count:
        raise RuntimeError("not enough sessions")
    return dates[-count:]


def previous_session(day):
    """The XNYS session before `day`. `day` itself must be a session."""
    dates = _sessions_between(day - timedelta(days=14), day)
    if len(dates) < 2 or dates[-1] != day:
        raise RuntimeError(f"{day.isoformat()} is not an XNYS session")
    return dates[-2]


def _sessions_between(start, end) -> list:
    """Sessions from the first open day on or after `start` through `end`.

    `start` may be a weekend. The calendar's first session is then the
    next open day, and a request that begins on the weekend is rejected.
    """
    calendar = get_calendar(config.CALENDAR_NAME, start=start, end=end)
    first = calendar.first_session.date()
    labels = calendar.sessions_in_range(first, end)
    return [label.date() for label in labels]


def check_feed(con, get, headers: dict, clock, sleep) -> price_report.CheckResult:
    """One Alpaca bar request for AAPL on the volume-check end date."""
    day = config.VOLUME_CHECK_END
    ticker = config.VOLUME_CHECK_TICKER
    rows, error, logs = price_fetch.alpaca_bars(
        con, get, headers, ticker, "raw", day, day, clock, sleep
    )
    has_bar = any(row[1] == day for row in rows)
    status = "PASS" if error is None and has_bar else "FAIL"
    detail = price_report.feed_detail(has_bar, error, status)
    return price_report.CheckResult("Feed", status, detail, tuple(logs))


def check_volume(con, get, alpaca_headers, tiingo_headers, clock, sleep):
    """Median volume ratio of AAPL over the ten sessions."""
    sessions = sessions_ending(config.VOLUME_CHECK_END, config.VOLUME_CHECK_SESSIONS)
    start, end = sessions[0], sessions[-1]
    ticker = config.VOLUME_CHECK_TICKER
    left_rows, left_error, left_logs = price_fetch.alpaca_bars(
        con, get, alpaca_headers, ticker, "raw", start, end, clock, sleep
    )
    right_rows, right_error, right_logs = price_fetch.tiingo_prices(
        con, get, tiingo_headers, ticker, start, end, clock, sleep
    )
    left = {row[1]: row[7] for row in left_rows}
    right = {row[1]: row[6] for row in right_rows}
    ratios = _ratios(sessions, left, right)
    status, median = price_rules.volume_verdict(ratios)
    errors = [text for text in (left_error, right_error) if text]
    detail = price_report.volume_detail(sessions, left, right, median, errors, status)
    return price_report.CheckResult("Volume", status, detail, tuple(left_logs + right_logs))


def check_split(con, get, alpaca_headers, tiingo_headers, clock, sleep):
    """NVDA raw versus adjusted, on Alpaca and on Tiingo."""
    day = config.SPLIT_CHECK_DATE
    before = previous_session(day)
    ticker = config.SPLIT_CHECK_TICKER
    raw_rows, raw_error, raw_logs = price_fetch.alpaca_bars(
        con, get, alpaca_headers, ticker, "raw", before, day, clock, sleep
    )
    all_rows, all_error, all_logs = price_fetch.alpaca_bars(
        con, get, alpaca_headers, ticker, "all", before, day, clock, sleep
    )
    tiingo, tiingo_error, tiingo_logs = price_fetch.tiingo_prices(
        con, get, tiingo_headers, ticker, before, day, clock, sleep
    )
    ratios, factor = _split_ratios(raw_rows, all_rows, tiingo, before, day)
    status = price_rules.split_verdict(*ratios, factor)
    errors = [text for text in (raw_error, all_error, tiingo_error) if text]
    detail = price_report.split_detail(before, day, ratios, factor, errors, status)
    logs = raw_logs + all_logs + tiingo_logs
    return price_report.CheckResult("Split", status, detail, tuple(logs))


def check_delisted(con, get, headers: dict, clock, sleep):
    """CELG daily prices for 2019."""
    ticker = config.DELISTED_CHECK_TICKER
    start = config.DELISTED_REQUEST_START
    end = config.DELISTED_REQUEST_END
    rows, error, logs = price_fetch.tiingo_prices(
        con, get, headers, ticker, start, end, clock, sleep
    )
    dates = [row[1] for row in rows]
    status = "FAIL" if error else price_rules.delisted_verdict(dates)
    detail = price_report.delisted_detail(dates, error, status)
    return price_report.CheckResult("Delisted name", status, detail, tuple(logs))


def write_prices(
    con,
    get,
    key: str,
    secret: str,
    tiingo_key: str,
    path: Path | None = None,
    clock=_utc_now,
    sleep=time.sleep,
) -> Path:
    """Run all four checks and write the markdown file."""
    pull_stocks._check_keys(key, secret)
    pull_tiingo._check_key(tiingo_key)
    db.run_sql_file(con, config.RAW_SCHEMA)
    alpaca_headers = pull_stocks._headers(key, secret)
    tiingo_headers = pull_tiingo._headers(tiingo_key)
    results = [
        check_feed(con, get, alpaca_headers, clock, sleep),
        check_volume(con, get, alpaca_headers, tiingo_headers, clock, sleep),
        check_split(con, get, alpaca_headers, tiingo_headers, clock, sleep),
        check_delisted(con, get, tiingo_headers, clock, sleep),
    ]
    target = config.CHECKS_DIR / "prices.md" if path is None else Path(path)
    previous = target.read_text(encoding="utf-8") if target.is_file() else ""
    target.parent.mkdir(parents=True, exist_ok=True)
    notes = price_report.owner_notes(previous)
    target.write_text(price_report.report(results, notes), encoding="utf-8")
    return target


def run_cli() -> None:
    """Load the keys from the environment and write the check file."""
    load_dotenv(config.ROOT / ".env")
    con = db.connect("raw")
    try:
        write_prices(
            con,
            requests.get,
            os.environ.get(config.ALPACA_KEY_ENV, ""),
            os.environ.get(config.ALPACA_SECRET_ENV, ""),
            os.environ.get(config.TIINGO_KEY_ENV, ""),
        )
    finally:
        con.close()


def _ratios(sessions, left: dict, right: dict) -> list[float]:
    found = []
    for day in sessions:
        alpaca = left.get(day)
        tiingo = right.get(day)
        if alpaca is None or tiingo is None or tiingo == 0:
            continue
        found.append(alpaca / tiingo)
    return found


def _split_ratios(raw_rows, all_rows, tiingo_rows, before, day):
    raw = {row[1]: row[6] for row in raw_rows}
    adjusted = {row[1]: row[6] for row in all_rows}
    close = {row[1]: row[5] for row in tiingo_rows}
    adj = {row[1]: row[10] for row in tiingo_rows}
    factor = {row[1]: row[13] for row in tiingo_rows}
    ratios = (
        price_rules.close_ratio(raw.get(before), raw.get(day)),
        price_rules.close_ratio(adjusted.get(before), adjusted.get(day)),
        price_rules.close_ratio(close.get(before), close.get(day)),
        price_rules.close_ratio(adj.get(before), adj.get(day)),
    )
    return ratios, factor.get(day)
