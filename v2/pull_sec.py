"""Pull SEC filings, Item 2.02 documents, and company facts.

filings and facts request member CIKs only. documents fetches Item 2.02
filings in the F7.2 window. A CIK or accession whose latest job_log row
is ok with rows is skipped. Each job prints how many it will request.
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone

import duckdb
import requests
from dotenv import load_dotenv

from v2 import config, db, job_units, keys, progress, sec_scope, sec_store, sec_unit

PARTS = ("filings", "documents", "facts")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_args(argv: list[str] | None = None) -> str:
    """filings, documents, or facts."""
    return _parser().parse_args(argv).part


def run(
    con: duckdb.DuckDBPyConnection,
    get,
    user_agent: str,
    part: str,
    clock=_utc_now,
    sleep=time.sleep,
) -> int:
    """Apply the schema, pull the missing rows, and return rows written."""
    db.run_sql_file(con, config.RAW_SCHEMA)
    agent = _agent(user_agent)
    if part not in PARTS:
        raise RuntimeError(f"unknown SEC part: {part}")
    sec_scope.require_ready(con)
    headers = {"User-Agent": agent}
    if part == "filings":
        return _filings(con, get, headers, clock, sleep)
    if part == "documents":
        return _documents(con, get, headers, clock, sleep)
    return _facts(con, get, headers, clock, sleep)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pull SEC filings, documents, or facts.")
    parser.add_argument("part", choices=PARTS)
    return parser


def _agent(user_agent: str) -> str:
    agent = (user_agent or "").strip()
    if not agent:
        raise RuntimeError("SEC_USER_AGENT is empty")
    return agent


def _filings(con, get, headers, clock, sleep) -> int:
    planned = sec_scope.member_ciks(con)
    pending = _pending_ciks(con, "filings", planned)
    state = progress.begin(sec_store.JOB, len(planned), len(planned) - len(pending), clock)
    progress.say(f"filings ciks={len(pending)}")
    total = 0
    failed = 0
    for cik in pending:
        try:
            total += sec_unit.pull_filings(
                con, get, headers, cik, f"filings cik={cik}", clock, sleep, state
            )
        except RuntimeError:
            failed += 1
    return _close(state, clock, failed, total)


def _facts(con, get, headers, clock, sleep) -> int:
    planned = sec_scope.member_ciks(con)
    pending = _pending_ciks(con, "facts", planned)
    state = progress.begin(sec_store.JOB, len(planned), len(planned) - len(pending), clock)
    progress.say(f"facts ciks={len(pending)}")
    total = 0
    failed = 0
    for cik in pending:
        try:
            total += sec_unit.pull_facts(
                con, get, headers, cik, f"facts cik={cik}", clock, sleep, state
            )
        except RuntimeError:
            failed += 1
    return _close(state, clock, failed, total)


def _documents(con, get, headers, clock, sleep) -> int:
    planned = list(sec_scope.document_filings(con))
    pending = []
    for cik, accession in planned:
        args = f"documents accession={accession}"
        if not sec_store.done(con, args):
            pending.append((cik, accession, args))
    state = progress.begin(sec_store.JOB, len(planned), len(planned) - len(pending), clock)
    progress.say(f"documents={len(pending)}")
    total = 0
    failed = 0
    for cik, accession, args in pending:
        try:
            total += sec_unit.pull_document(
                con, get, headers, cik, accession, args, clock, sleep, state
            )
        except RuntimeError:
            failed += 1
    return _close(state, clock, failed, total)


def _pending_ciks(con, part: str, planned: list[int]) -> list[int]:
    pending = []
    for cik in planned:
        if not sec_store.done(con, f"{part} cik={cik}"):
            pending.append(cik)
    return pending


def _close(state, clock, failed: int, total: int) -> int:
    progress.end(state, clock)
    job_units.finish(failed, sec_store.JOB)
    return total


def main() -> None:
    part = parse_args()
    load_dotenv(config.ROOT / ".env")
    con = db.connect("raw")
    try:
        run(con, requests.get, keys.read(config.SEC_USER_AGENT_ENV), part)
    finally:
        con.close()


if __name__ == "__main__":
    main()
