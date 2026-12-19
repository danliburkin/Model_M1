"""Parse one full SEC submission text file for an Item 2.02 filing.

The acceptance header is stored as published. The first document whose
TYPE starts with EX-99 is stripped of tags, and the first Month D, YYYY
date in the opening characters is the release date.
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
_MONTHS = (
    "January|February|March|April|May|June|July|"
    "August|September|October|November|December"
)
_RELEASE = re.compile(
    rf"\b({_MONTHS})\s+(\d{{1,2}}),\s+(\d{{4}})\b",
    re.IGNORECASE,
)
_MONTH_NUMBER = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


def document_url(cik: int, accession: str) -> str:
    bare = accession.replace("-", "")
    return (
        f"{config.SEC_WWW}/Archives/edgar/data/{int(cik)}/{bare}/{accession}.txt"
    )


def parse_submission(text: str) -> tuple:
    """(acceptance_header, exhibit_type, release_date, parse_status)."""
    header = _header(text)
    exhibit, body = _exhibit(text)
    released = _release_date(body) if body is not None else None
    status = None if released is not None else config.PARSE_UNREADABLE
    return header, exhibit, released, status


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
    return html.unescape(stripped)


def _release_date(body: str) -> date | None:
    window = body[: config.RELEASE_TEXT_CHARS]
    for found in _RELEASE.finditer(window):
        parsed = _as_date(found.group(1), found.group(2), found.group(3))
        if parsed is not None:
            return parsed
    return None


def _as_date(month: str, day: str, year: str) -> date | None:
    try:
        return date(int(year), _MONTH_NUMBER[month.lower()], int(day))
    except ValueError:
        return None
