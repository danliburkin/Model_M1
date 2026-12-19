"""Write CIK candidates for member symbols that still have no CIK.

Unmapped symbols come from ciks.unmapped_tickers. Each symbol gets its
membership ranges, Tiingo's meta name and dates, and SEC lookup matches.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import duckdb
import requests
from dotenv import load_dotenv

from v2 import cik_names, ciks, config, db, http, pull_tiingo


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def meta_url(ticker: str) -> str:
    return config.TIINGO + "/tiingo/daily/" + quote(ticker, safe="")


def membership_ranges(con: duckdb.DuckDBPyConnection, ticker: str) -> list[tuple]:
    """Inclusive session ranges. A missing session splits the range."""
    sql = config.MEMBER_RANGES_SQL.read_text(encoding="utf-8")
    return con.execute(sql, [ticker]).fetchall()


def write_candidates(
    con: duckdb.DuckDBPyConnection,
    get,
    tiingo_key: str,
    user_agent: str,
    path: Path | None = None,
    clock=_utc_now,
    sleep=time.sleep,
) -> Path:
    """Fetch lookup and meta rows, then write the check file."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    _require_members(con)
    tickers = ciks.unmapped_tickers(con)
    sections = []
    parsed = None
    if tickers:
        parsed = _lookup(con, get, user_agent, clock, sleep)
        index = cik_names.prepare_lookup(parsed.rows)
        headers = pull_tiingo._headers(_require_key(tiingo_key))
        for ticker in tickers:
            sections.append(_section(con, get, headers, index, ticker, clock, sleep))
    target = config.CHECKS_DIR / "cik_candidates.md" if path is None else Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report_text(sections, parsed), encoding="utf-8")
    return target


def report_text(sections: list[list[str]], parsed=None) -> str:
    lines = [
        "# CIK candidates",
        "",
        "Each section is a member symbol with at least one membership day outside cik_map.",
        "Pick one CIK and date range, then add a row to data/cik_manual.csv.",
        "",
    ]
    if parsed is not None:
        lines.append(f"SEC lookup: {len(parsed.rows)} rows; skipped: {parsed.empty_names} with an empty name, {parsed.malformed} malformed")
        lines.append("")
    if not sections:
        lines.append("No unmapped member symbols.")
        lines.append("")
        return "\n".join(lines)
    for section in sections:
        lines.extend(section)
    return "\n".join(lines)


def run_cli() -> None:
    """Load the keys from the environment and write the check file."""
    load_dotenv(config.ROOT / ".env")
    con = db.connect("raw")
    try:
        write_candidates(
            con,
            requests.get,
            os.environ.get(config.TIINGO_KEY_ENV, ""),
            os.environ.get(config.SEC_USER_AGENT_ENV, ""),
        )
    finally:
        con.close()


def _require_members(con) -> None:
    members = con.execute("SELECT COUNT(*) FROM member_day").fetchone()[0]
    if members == 0:
        raise RuntimeError("no membership rows; run members first")
    sessions = con.execute("SELECT COUNT(*) FROM session").fetchone()[0]
    if sessions == 0:
        raise RuntimeError("no session rows; run calendar_job first")


def _require_key(key: str) -> str:
    pull_tiingo._check_key(key)
    return key.strip()


def _lookup(con, get, user_agent: str, clock, sleep) -> cik_names.LookupParse:
    agent = (user_agent or "").strip()
    if not agent:
        raise RuntimeError("SEC_USER_AGENT is empty")
    text = http.get_text(
        config.CIK_LOOKUP_URL,
        None,
        {"User-Agent": agent},
        "sec",
        config.SEC_PACE_S,
        con,
        get=get,
        sleep=sleep,
        clock=clock,
    )
    return cik_names.parse_lookup(text)


def _section(con, get, headers, index, ticker, clock, sleep) -> list[str]:
    ranges = membership_ranges(con, ticker)
    meta, error = _meta(con, get, headers, ticker, clock, sleep)
    lines = [f"## {ticker}", "", "Membership: " + _range_text(ranges), ""]
    lines.extend(_tiingo_lines(meta, error))
    lines.append("")
    lines.extend(_candidate_lines(meta, index))
    lines.append("")
    return lines


def _meta(con, get, headers, ticker, clock, sleep):
    try:
        body = http.get_json(
            meta_url(ticker),
            None,
            headers,
            config.TIINGO_SOURCE,
            config.TIINGO_PACE_S,
            con,
            get=get,
            sleep=sleep,
            clock=clock,
        )
    except RuntimeError as error:
        return None, str(error)
    if not isinstance(body, dict):
        return None, "Tiingo meta is not an object"
    name = str(body.get("name") or "").strip()
    if not name:
        return None, "Tiingo row has no name"
    return {
        "name": name,
        "start": body.get("startDate") or "",
        "end": body.get("endDate") or "",
    }, None


def _range_text(ranges: list[tuple]) -> str:
    if not ranges:
        return "none stored"
    parts = []
    for start, end in ranges:
        parts.append(f"{start.isoformat()} to {end.isoformat()}")
    return "; ".join(parts)


def _tiingo_lines(meta, error) -> list[str]:
    if meta is None:
        return ["Tiingo: no row", f"Detail: {error}"]
    start = meta["start"] or "unknown"
    end = meta["end"] or "unknown"
    return [f"Tiingo: {meta['name']}, {start} to {end}"]


def _candidate_lines(meta, index) -> list[str]:
    if meta is None:
        return ["Candidates: none (no Tiingo name)"]
    exact = cik_names.exact_matches(meta["name"], index)
    if exact:
        lines = ["Candidates:"]
        for name, cik in exact:
            lines.append(f"- {name}: {cik}")
        return lines
    near = cik_names.near_matches(meta["name"], index)
    if not near:
        return ["Candidates: none", "Near names: none"]
    lines = ["Candidates: none", "Near names:"]
    for ratio, name, cik in near:
        lines.append(f"- {name}: {cik} ({ratio:.3f})")
    return lines
