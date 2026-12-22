"""Parse SEC submissions JSON into 8-K rows and periodic-report rows.

The current file nests the arrays under filings.recent and lists older
files under filings.files. Each older file has the same arrays at the
top level. Forms 8-K and 8-K/A go to sec_filing. Forms 10-K, 10-Q,
20-F and 40-F go to sec_periodic.
"""

from __future__ import annotations

from datetime import date

from v2 import config, http


def submissions_url(cik: int) -> str:
    return config.SEC_DATA + "/submissions/CIK" + cik_text(cik) + ".json"


def submissions_file_url(name: str) -> str:
    return config.SEC_DATA + "/submissions/" + name


def cik_text(cik: int) -> str:
    return f"{int(cik):0{config.CIK_WIDTH}d}"


def has_item(items: str | None, item: str) -> bool:
    """True when items lists this item as its own token."""
    if not items:
        return False
    parts = [piece.strip() for piece in str(items).split(",")]
    return item in parts


def file_names(payload: object) -> list[str]:
    """Older submission file names listed under filings.files."""
    if not isinstance(payload, dict):
        raise RuntimeError("SEC submissions JSON is not an object")
    filings = payload.get("filings")
    if not isinstance(filings, dict):
        return []
    names = []
    for item in filings.get("files") or []:
        if not isinstance(item, dict) or not item.get("name"):
            raise RuntimeError("SEC submissions files entry has no name")
        names.append(str(item["name"]))
    return names


def parsed_count(payload: object) -> int:
    """Filing rows in this submissions object, before form and holdout filters."""
    return len(_zipped(_arrays(payload)))


def holdout_rows(payload: object) -> int:
    """Rows whose filing date or acceptance date is on or after the holdout."""
    count = 0
    for row in _zipped(_arrays(payload)):
        filed = _day(row["filing_date"])
        accepted = _day(row["acceptance"])
        late_filed = filed is not None and filed >= config.HOLDOUT_START
        late_accepted = accepted is not None and accepted >= config.HOLDOUT_START
        if late_filed or late_accepted:
            count += 1
    return count


def rows_from(payload: object, cik: int) -> tuple[list[tuple], list[tuple]]:
    """8-K rows and periodic rows from one submissions object."""
    block = _arrays(payload)
    filings = []
    periodic = []
    for row in _zipped(block):
        kept = _keep(row, cik)
        if kept is None:
            continue
        if kept[0] == "filing":
            filings.append(kept[1])
        else:
            periodic.append(kept[1])
    return filings, periodic


def fetch_json(con, get, headers: dict, url: str, clock, sleep):
    return http.get_json(
        url,
        None,
        headers,
        config.SEC_SOURCE,
        config.SEC_PACE_S,
        con,
        get=get,
        sleep=sleep,
        clock=clock,
    )


def _arrays(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise RuntimeError("SEC submissions JSON is not an object")
    filings = payload.get("filings")
    if isinstance(filings, dict):
        recent = filings.get("recent")
        if not isinstance(recent, dict):
            raise RuntimeError("SEC submissions JSON has no filings.recent")
        return recent
    return payload


def _zipped(block: dict) -> list[dict]:
    accessions = block.get("accessionNumber") or []
    rows = []
    for index, accession in enumerate(accessions):
        rows.append(
            {
                "accession": accession,
                "form": _at(block, "form", index),
                "items": _at(block, "items", index),
                "filing_date": _at(block, "filingDate", index),
                "report_date": _at(block, "reportDate", index),
                "acceptance": _at(block, "acceptanceDateTime", index),
                "primary": _at(block, "primaryDocument", index),
            }
        )
    return rows


def _at(block: dict, name: str, index: int):
    values = block.get(name) or []
    if index >= len(values):
        return None
    return values[index]


def _keep(row: dict, cik: int):
    accession = str(row["accession"] or "").strip()
    form = str(row["form"] or "").strip()
    if not accession or not form:
        return None
    filed = _day(row["filing_date"])
    if filed is not None and filed >= config.HOLDOUT_START:
        return None
    accepted = _day(row["acceptance"])
    if accepted is not None and accepted >= config.HOLDOUT_START:
        return None
    if form in config.FILING_FORMS:
        return "filing", (
            accession,
            int(cik),
            form,
            _text(row["items"]),
            filed,
            _day(row["report_date"]),
            _text(row["acceptance"]),
            _text(row["primary"]),
        )
    if form in config.PERIODIC_FORMS and filed is not None:
        return "periodic", (int(cik), accession, form, filed)
    return None


def _day(value) -> date | None:
    text = _text(value)
    if text is None:
        return None
    return date.fromisoformat(text[:10])


def _text(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
