"""Write docs/v2/checks/sec.md: acceptance clocks, missing documents, CIK gaps, 404s."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from v2 import ciks, config, db, price_report, sec_clock, sec_filings, sec_scope
from v2.sec_clock import header_clock, json_clock


@dataclass(frozen=True)
class AcceptRow:
    """One Item 2.02 filing whose header and JSON clocks differ or are missing."""

    accession: str
    cik: int
    acceptance_json: str
    acceptance_header: str
    reason: str


@dataclass(frozen=True)
class AcceptCounts:
    """How many Item 2.02 documents were compared, and how the clocks lined up."""

    compared: int
    equal: int
    different: int
    unreadable: int


def write_sec(con, path: Path | None = None) -> Path:
    """Write the SEC check. A filled owner note under the same heading is kept."""
    target = config.CHECKS_DIR / "sec.md" if path is None else Path(path)
    notes = {}
    if target.is_file():
        notes = price_report.owner_notes(target.read_text(encoding="utf-8"))
    text = sec_text(con, notes)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def run_cli() -> None:
    """Open raw read-only and write sec.md."""
    con = db.connect("raw", read_only=True)
    try:
        write_sec(con)
    finally:
        con.close()


def sec_text(con, notes: dict | None = None) -> str:
    """The whole check file."""
    kept = {} if notes is None else notes
    _require_rows(con)
    lines = _header()
    _add(lines, "Acceptance", kept, _accept_lines(accept_counts(con), accept_gaps(con)))
    _add(lines, "Missing documents", kept, _missing_lines(missing_documents(con)))
    _add(lines, "CIK gaps", kept, _bullets(ciks.unmapped_tickers(con), "No CIK gaps."))
    gone = _bullets(sec_scope.not_found_ciks(con), "No member CIK returned HTTP 404.")
    _add(lines, "404 no data", kept, gone)
    return "\n".join(lines)


def accept_gaps(con) -> list[AcceptRow]:
    """Item 2.02 filings whose document clock is not equal to the JSON clock."""
    rows = []
    for accession, cik, acceptance_json, header, why in _compared(con):
        if why is None:
            continue
        rows.append(AcceptRow(accession, cik, acceptance_json or "", header or "", why))
    return rows


def accept_counts(con) -> AcceptCounts:
    """Compared, equal, different and unreadable Item 2.02 document clocks."""
    compared = 0
    equal = 0
    different = 0
    unreadable = 0
    for _accession, _cik, _json, _header, why in _compared(con):
        compared += 1
        if why is None:
            equal += 1
        elif why == "disagree":
            different += 1
        else:
            unreadable += 1
    return AcceptCounts(compared, equal, different, unreadable)


def missing_documents(con) -> list[tuple[str, int]]:
    """F7.2 filings that document_filings selects and that have no document."""
    stored = {row[0] for row in con.execute("SELECT accession FROM sec_document").fetchall()}
    skip = stored | sec_scope.holdout_documents(con)
    found = [(a, int(c)) for c, a in sec_scope.document_filings(con) if a not in skip]
    return sorted(found)


def _compared(con) -> list[tuple]:
    """Item 2.02 filings that have a stored document, with the clock reason."""
    rows = []
    for accession, cik, items, acceptance_json, header, has_document in _filings(con):
        if not sec_filings.has_item(items, config.EARNINGS_ITEM):
            continue
        if not has_document:
            continue
        why = sec_clock.reason(acceptance_json, header)
        rows.append((accession, int(cik), acceptance_json, header, why))
    return rows


def _filings(con) -> list[tuple]:
    return con.execute(
        """
        SELECT
            sec_filing.accession,
            sec_filing.cik,
            sec_filing.items,
            sec_filing.acceptance_json,
            sec_document.acceptance_header,
            sec_document.accession IS NOT NULL
        FROM sec_filing
        LEFT JOIN sec_document ON sec_document.accession = sec_filing.accession
        ORDER BY sec_filing.accession
        """
    ).fetchall()


def _require_rows(con) -> None:
    members = con.execute("SELECT COUNT(*) FROM member_day").fetchone()[0]
    if int(members) == 0:
        raise RuntimeError("no membership rows; run members first")


def _header() -> list[str]:
    return [
        "# SEC checks",
        "",
        "Acceptance compares the Item 2.02 submission header with acceptance_json.",
        "acceptance_json is UTC and is converted to America/New_York before the comparison.",
        "The Acceptance section starts with compared, equal, different and unreadable counts.",
        "Only rows that are not equal are listed.",
        "Missing documents are F7.2 Item 2.02 filings with no stored document.",
        "A holdout header drop is not listed as missing.",
        "CIK gaps are member symbols with at least one membership day outside cik_map.",
        "404 no data lists member CIKs whose latest pull_sec request returned HTTP 404.",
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


def _accept_lines(counts: AcceptCounts, rows: list[AcceptRow]) -> list[str]:
    line = (
        f"Compared {counts.compared}, equal {counts.equal}, different {counts.different}, "
        f"unreadable {counts.unreadable}."
    )
    if not rows:
        return [line, "No acceptance disagreements."]
    body = [
        (row.accession, row.cik, row.acceptance_json, row.acceptance_header, row.reason)
        for row in rows
    ]
    return [line, ""] + _table(
        ("Accession", "CIK", "JSON", "Header", "Reason"),
        body,
    )


def _missing_lines(rows: list[tuple[str, int]]) -> list[str]:
    if not rows:
        return ["No Item 2.02 filing is missing a document."]
    return _table(("Accession", "CIK"), rows)


def _bullets(items: list, empty: str) -> list[str]:
    if not items:
        return [empty]
    return [f"- {item}" for item in items]


def _table(headers, rows) -> list[str]:
    head = "| " + " | ".join(headers) + " |"
    rule = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return [head, rule, *body]
