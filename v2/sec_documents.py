"""Parse one full SEC submission text file for an Item 2.02 filing.

The acceptance header is stored as published. The first document whose
TYPE starts with EX-99 is stripped of tags and has its spaces collapsed.
The first Month D, YYYY date in the opening characters is the release
date, unless ended, ending or as of ends no more than 20 characters
before it and no other date lies in between.
"""

from __future__ import annotations

import html
import re
from datetime import date

from v2 import config, http

_ACCEPT = re.compile(r"<ACCEPTANCE-DATETIME>\s*([0-9]+)", re.IGNORECASE)
_DOCUMENT = re.compile(r"<DOCUMENT>(.*?)</DOCUMENT>", re.DOTALL | re.IGNORECASE)
_TYPE = re.compile(r"<TYPE>\s*([^\r\n<]+)", re.IGNORECASE)
_TEXT = re.compile(r"<TEXT>(.*?)(?:</TEXT>|$)", re.DOTALL | re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
# Longer names first so September is not read as Sep.
_MONTHS = (
    "January|February|March|April|May|June|July|"
    "August|September|October|November|December|"
    r"Jan\.?|Feb\.?|Mar\.?|Apr\.?|Jun\.?|Jul\.?|Aug\.?|"
    r"Sept\.?|Sep\.?|Oct\.?|Nov\.?|Dec\.?"
)
_RELEASE = re.compile(
    rf"\b({_MONTHS})\s+(\d{{1,2}}),\s+(\d{{4}})\b",
    re.IGNORECASE,
)
_SKIP = re.compile(r"\b(?:ended|ending|as of)\b", re.IGNORECASE)
_MONTH_NUMBER = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sept": 9,
    "sep": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}


def document_url(cik: int, accession: str) -> str:
    bare = accession.replace("-", "")
    return (
        f"{config.SEC_WWW}/Archives/edgar/data/{int(cik)}/{bare}/{accession}.txt"
    )


def parse_submission(text: str) -> tuple:
    """(acceptance_header, exhibit_type, release_date, parse_status, exhibit_head)."""
    header = _header(text)
    exhibit, body = _exhibit(text)
    released = _release_date(body) if body is not None else None
    status = _status(header, released)
    head = None if body is None else body[: config.EXHIBIT_HEAD_CHARS]
    return header, exhibit, released, status, head


def _status(header: str | None, released: date | None) -> str | None:
    """no_header when ACCEPTANCE-DATETIME is absent; unreadable when no release date."""
    if header is None:
        return config.PARSE_NO_HEADER
    if released is None:
        return config.PARSE_UNREADABLE
    return None


def fetch_text(con, get, headers: dict, url: str, clock, sleep) -> str:
    return http.get_text(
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


def _header(text: str) -> str | None:
    found = _ACCEPT.search(text or "")
    if found is None:
        return None
    return found.group(1)


def _exhibit(text: str) -> tuple[str | None, str | None]:
    for block in _DOCUMENT.findall(text or ""):
        kind = _TYPE.search(block)
        if kind is None:
            continue
        exhibit = kind.group(1).strip()
        if not exhibit.upper().startswith(config.EXHIBIT_PREFIX):
            continue
        body = _TEXT.search(block)
        raw = body.group(1) if body is not None else block
        return exhibit, _plain(raw)
    return None, None


def _plain(raw: str) -> str:
    stripped = _TAG.sub(" ", raw)
    return " ".join(html.unescape(stripped).split())


def _release_date(body: str) -> date | None:
    window = body[: config.RELEASE_TEXT_CHARS]
    for found in _RELEASE.finditer(window):
        if _skipped(window, found.start()):
            continue
        parsed = _as_date(found.group(1), found.group(2), found.group(3))
        if parsed is not None:
            return parsed
    return None


def _skipped(window: str, start: int) -> bool:
    skip_end = _last_skip_end(window, start)
    if skip_end is None:
        return False
    if start - skip_end > config.RELEASE_SKIP_CHARS:
        return False
    return not _date_between(window, skip_end, start)


def _last_skip_end(window: str, start: int) -> int | None:
    last = None
    for found in _SKIP.finditer(window):
        if found.end() > start:
            break
        last = found.end()
    return last


def _date_between(window: str, skip_end: int, start: int) -> bool:
    for found in _RELEASE.finditer(window):
        if found.start() >= start:
            return False
        if found.start() >= skip_end:
            return True
    return False


def _as_date(month: str, day: str, year: str) -> date | None:
    number = _MONTH_NUMBER.get(month.lower().rstrip("."))
    if number is None:
        return None
    try:
        return date(int(year), number, int(day))
    except ValueError:
        return None
