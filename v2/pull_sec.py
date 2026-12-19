"""Pull SEC filings, Item 2.02 documents, and company facts.

Each distinct CIK in cik_map is requested. filings also writes
sec_periodic. A CIK or accession with an ok job_log row is skipped.
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import datetime, timezone

import duckdb
import requests
from dotenv import load_dotenv

from v2 import config, db, sec_documents, sec_facts, sec_filings, sec_store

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


def _ciks(con) -> list[int]:
    rows = con.execute(
        "SELECT DISTINCT cik FROM cik_map WHERE cik IS NOT NULL ORDER BY cik"
    ).fetchall()
    if not rows:
        raise RuntimeError("no cik_map rows; run ciks first")
    return [int(row[0]) for row in rows]


def _filings(con, get, headers, clock, sleep) -> int:
    total = 0
    for cik in _ciks(con):
        args = f"filings cik={cik}"
        if sec_store.done(con, args):
            continue
        total += _pull_filings(con, get, headers, cik, args, clock, sleep)
    return total


def _facts(con, get, headers, clock, sleep) -> int:
    total = 0
    for cik in _ciks(con):
        args = f"facts cik={cik}"
        if sec_store.done(con, args):
            continue
        total += _pull_facts(con, get, headers, cik, args, clock, sleep)
    return total


def _documents(con, get, headers, clock, sleep) -> int:
    total = 0
    for cik, accession in _earnings_filings(con):
        args = f"documents accession={accession}"
        if sec_store.done(con, args):
            continue
        total += _pull_document(con, get, headers, cik, accession, args, clock, sleep)
    return total


def _earnings_filings(con) -> list[tuple]:
    rows = con.execute(
        "SELECT cik, accession, items FROM sec_filing ORDER BY cik, accession"
    ).fetchall()
    kept = []
    for cik, accession, items in rows:
        if sec_filings.has_item(items, config.EARNINGS_ITEM):
            kept.append((int(cik), accession))
    return kept


def _pull_filings(con, get, headers, cik, args, clock, sleep) -> int:
    started = clock()
    try:
        payload = sec_filings.fetch_json(
            con, get, headers, sec_filings.submissions_url(cik), clock, sleep
        )
        filings, periodic = sec_filings.rows_from(payload, cik)
        for name in sec_filings.file_names(payload):
            extra = sec_filings.fetch_json(
                con, get, headers, sec_filings.submissions_file_url(name), clock, sleep
            )
            more_filings, more_periodic = sec_filings.rows_from(extra, cik)
            filings.extend(more_filings)
            periodic.extend(more_periodic)
        count = sec_store.replace_filings(con, cik, filings, periodic)
    except Exception as error:
        sec_store.log(con, args, started, clock(), 0, "error", str(error))
        raise
    sec_store.log(con, args, started, clock(), count, "ok", None)
    return count


def _pull_facts(con, get, headers, cik, args, clock, sleep) -> int:
    started = clock()
    try:
        payload = sec_facts.fetch_json(
            con, get, headers, sec_facts.facts_url(cik), clock, sleep
        )
        count = sec_store.replace_facts(con, cik, sec_facts.rows_from(payload, cik))
    except Exception as error:
        sec_store.log(con, args, started, clock(), 0, "error", str(error))
        raise
    sec_store.log(con, args, started, clock(), count, "ok", None)
    return count


def _pull_document(con, get, headers, cik, accession, args, clock, sleep) -> int:
    started = clock()
    try:
        text = sec_documents.fetch_text(
            con,
            get,
            headers,
            sec_documents.document_url(cik, accession),
            clock,
            sleep,
        )
        parsed = sec_documents.parse_submission(text)
        sec_store.write_document(con, accession, parsed)
    except Exception as error:
        sec_store.log(con, args, started, clock(), 0, "error", str(error))
        raise
    sec_store.log(con, args, started, clock(), 1, "ok", None)
    return 1


def main() -> None:
    part = parse_args()
    load_dotenv(config.ROOT / ".env")
    con = db.connect("raw")
    try:
        run(con, requests.get, os.environ.get(config.SEC_USER_AGENT_ENV, ""), part)
    finally:
        con.close()


if __name__ == "__main__":
    main()
