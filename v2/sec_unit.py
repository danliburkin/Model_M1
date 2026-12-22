"""One SEC filings, facts or document unit, then its progress line."""

from __future__ import annotations

from v2 import config, http, job_units, progress, sec_documents, sec_facts, sec_filings, sec_store


def pull_filings(con, get, headers, cik, args, clock, sleep, state) -> int:
    started = clock()
    try:
        payload = sec_filings.fetch_json(
            con, get, headers, sec_filings.submissions_url(cik), clock, sleep
        )
        filings, periodic = sec_filings.rows_from(payload, cik)
        received = sec_filings.parsed_count(payload)
        holdout = sec_filings.holdout_rows(payload)
        for name in sec_filings.file_names(payload):
            extra = sec_filings.fetch_json(
                con, get, headers, sec_filings.submissions_file_url(name), clock, sleep
            )
            more_filings, more_periodic = sec_filings.rows_from(extra, cik)
            filings.extend(more_filings)
            periodic.extend(more_periodic)
            received += sec_filings.parsed_count(extra)
            holdout += sec_filings.holdout_rows(extra)
        _written, del_f, del_p, wrote_f, wrote_p = sec_store.filing_counts(
            con, cik, filings, periodic
        )
        count = len(filings) + len(periodic)
    except Exception as error:
        return _miss(con, args, started, clock, error, state, "filings")
    status = job_units.row_status(count)
    finished = clock()
    sec_store.log(con, args, started, finished, count, status, None)
    _print(
        state, finished, started, args, status, received, "filings",
        [("sec_filing", wrote_f), ("sec_periodic", wrote_p)],
        [("sec_filing", del_f), ("sec_periodic", del_p)], holdout, None,
    )
    return count


def pull_facts(con, get, headers, cik, args, clock, sleep, state) -> int:
    started = clock()
    try:
        payload = sec_facts.fetch_json(
            con, get, headers, sec_facts.facts_url(cik), clock, sleep
        )
        rows = sec_facts.rows_from(payload, cik)
        received = sec_facts.parsed_count(payload)
        holdout = sec_facts.holdout_rows(payload)
        wrote, deleted = sec_store.fact_counts(con, cik, rows)
        count = len(rows)
    except Exception as error:
        return _miss(con, args, started, clock, error, state, "facts")
    status = job_units.row_status(count)
    finished = clock()
    sec_store.log(con, args, started, finished, count, status, None)
    _print(
        state, finished, started, args, status, received, "facts",
        [("sec_fact", wrote)], [("sec_fact", deleted)], holdout, None,
    )
    return count


def pull_document(con, get, headers, cik, accession, args, clock, sleep, state) -> int:
    started = clock()
    try:
        text = sec_documents.fetch_text(
            con, get, headers, sec_documents.document_url(cik, accession), clock, sleep
        )
        parsed = sec_documents.parse_submission(text)
        count = sec_store.write_document(con, accession, parsed)
    except Exception as error:
        return _miss(con, args, started, clock, error, state, "documents")
    note = sec_store.document_note(parsed[0])
    status = job_units.row_status(count)
    finished = clock()
    sec_store.log(con, args, started, finished, count, status, note)
    holdout = 1 if note == config.SEC_HOLDOUT_NOTE else 0
    _print(
        state, finished, started, args, status, 1, "documents",
        [("sec_document", count)], [("sec_document", 0)], holdout, note,
    )
    return count


def _miss(con, args, started, clock, error, state, kind: str) -> int:
    """A 404 is empty with no rows. Any other error is logged and raised."""
    finished = clock()
    if http.is_not_found(error):
        sec_store.log(con, args, started, finished, 0, config.JOB_EMPTY, config.SEC_404_NOTE)
        _print_empty(state, finished, started, args, kind, config.SEC_404_NOTE)
        return 0
    sec_store.log(con, args, started, finished, 0, config.JOB_ERROR, str(error))
    _print_empty(state, finished, started, args, kind, str(error), config.JOB_ERROR)
    raise error


def _print_empty(state, finished, started, args, kind, note, status=None) -> None:
    if status is None:
        status = config.JOB_EMPTY
    label = {"filings": "filings", "facts": "facts", "documents": "documents"}[kind]
    table = {
        "filings": [("sec_filing", 0), ("sec_periodic", 0)],
        "facts": [("sec_fact", 0)],
        "documents": [("sec_document", 0)],
    }[kind]
    deleted = {
        "filings": [("sec_filing", 0), ("sec_periodic", 0)],
        "facts": [("sec_fact", 0)],
        "documents": [("sec_document", 0)],
    }[kind]
    _print(state, finished, started, args, status, 0, label, table, deleted, 0, note)


def _print(state, finished, started, args, status, received, label, written, deleted, holdout, note) -> None:
    if state is None:
        return
    progress.pulled(
        state, finished, started, args, status,
        [(label, received)], written, deleted, holdout, note,
    )
