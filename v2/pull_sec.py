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

from v2 import config, db, http, job_units, keys, sec_documents, sec_facts, sec_filings, sec_scope, sec_store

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
    pending = _pending_ciks(con, "filings")
    print(f"filings ciks={len(pending)}")
    total = 0
    failed = 0
    for cik in pending:
        try:
            total += _pull_filings(con, get, headers, cik, f"filings cik={cik}", clock, sleep)
        except RuntimeError:
            failed += 1
    job_units.finish(failed, sec_store.JOB)
    return total


def _facts(con, get, headers, clock, sleep) -> int:
    pending = _pending_ciks(con, "facts")
    print(f"facts ciks={len(pending)}")
    total = 0
    failed = 0
    for cik in pending:
        try:
            total += _pull_facts(con, get, headers, cik, f"facts cik={cik}", clock, sleep)
        except RuntimeError:
            failed += 1
    job_units.finish(failed, sec_store.JOB)
    return total


def _documents(con, get, headers, clock, sleep) -> int:
    pending = []
    for cik, accession in sec_scope.document_filings(con):
        args = f"documents accession={accession}"
        if not sec_store.done(con, args):
            pending.append((cik, accession, args))
    print(f"documents={len(pending)}")
    total = 0
    failed = 0
    for cik, accession, args in pending:
        try:
            total += _pull_document(con, get, headers, cik, accession, args, clock, sleep)
        except RuntimeError:
            failed += 1
    job_units.finish(failed, sec_store.JOB)
    return total


def _pending_ciks(con, part: str) -> list[int]:
    pending = []
    for cik in sec_scope.member_ciks(con):
        if not sec_store.done(con, f"{part} cik={cik}"):
            pending.append(cik)
    return pending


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
        return _miss(con, args, started, clock, error)
    sec_store.log(con, args, started, clock(), count, job_units.row_status(count), None)
    return count


def _pull_facts(con, get, headers, cik, args, clock, sleep) -> int:
    started = clock()
    try:
        payload = sec_facts.fetch_json(
            con, get, headers, sec_facts.facts_url(cik), clock, sleep
        )
        count = sec_store.replace_facts(con, cik, sec_facts.rows_from(payload, cik))
    except Exception as error:
        return _miss(con, args, started, clock, error)
    sec_store.log(con, args, started, clock(), count, job_units.row_status(count), None)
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
        count = sec_store.write_document(con, accession, parsed)
    except Exception as error:
        return _miss(con, args, started, clock, error)
    note = sec_store.document_note(parsed[0])
    sec_store.log(con, args, started, clock(), count, job_units.row_status(count), note)
    return count


def _miss(con, args, started, clock, error) -> int:
    """A 404 is empty with no rows. Any other error is logged and raised."""
    if http.is_not_found(error):
        sec_store.log(con, args, started, clock(), 0, config.JOB_EMPTY, config.SEC_404_NOTE)
        return 0
    sec_store.log(con, args, started, clock(), 0, config.JOB_ERROR, str(error))
    raise error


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
