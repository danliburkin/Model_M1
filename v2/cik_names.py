"""Normalise company names and pick CIK candidates from the SEC lookup file.

A match is an equal normalised name. With no match, names that share the
first word are ranked by difflib ratio.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from v2 import config

# Trailing state or country tag used in EDGAR names, for example /DE/.
_TAG = re.compile(r"/[A-Z]{2}/\s*$")


@dataclass(frozen=True)
class LookupParse:
    """Parsed lookup rows and the lines that were skipped."""

    rows: list[tuple[str, int]]
    empty_names: int
    malformed: int


@dataclass(frozen=True)
class LookupIndex:
    """Lookup rows keyed by the normalised name and by its first word."""

    by_name: dict[str, list[tuple[str, int]]]
    by_first: dict[str, list[tuple[str, str, int]]]


def normalise(name: str) -> str:
    """Uppercase, drop a /XX/ tag and punctuation, then a final legal suffix."""
    text = (name or "").upper().strip()
    text = _TAG.sub("", text).strip()
    kept = []
    for char in text:
        if char.isalnum() or char.isspace():
            kept.append(char)
    words = "".join(kept).split()
    if words and words[-1] in config.CIK_NAME_SUFFIXES:
        words = words[:-1]
    return " ".join(words)


def parse_lookup(text: str) -> LookupParse:
    """NAME:CIK: lines. Blank lines are ignored. Bad lines are counted."""
    rows = []
    seen = set()
    empty_names = 0
    malformed = 0
    non_blank = 0
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        non_blank += 1
        kind, parsed = _lookup_row(line)
        if kind == "empty":
            empty_names += 1
            continue
        if kind == "bad":
            malformed += 1
            continue
        if parsed in seen:
            continue
        seen.add(parsed)
        rows.append(parsed)
    _check_parse(rows, empty_names + malformed, non_blank)
    return LookupParse(rows, empty_names, malformed)


def prepare_lookup(rows: list[tuple[str, int]]) -> LookupIndex:
    """Normalise each lookup name once and index it for matching."""
    by_name: dict[str, list[tuple[str, int]]] = {}
    by_first: dict[str, list[tuple[str, str, int]]] = {}
    for name, cik in rows:
        norm = normalise(name)
        if not norm:
            continue
        by_name.setdefault(norm, []).append((name, cik))
        first = norm.split()[0]
        by_first.setdefault(first, []).append((norm, name, cik))
    return LookupIndex(by_name, by_first)


def exact_matches(tiingo_name: str, index: LookupIndex) -> list[tuple[str, int]]:
    """Lookup rows whose normalised name equals the Tiingo name."""
    target = normalise(tiingo_name)
    if not target:
        return []
    return list(index.by_name.get(target, []))


def near_matches(
    tiingo_name: str, index: LookupIndex
) -> list[tuple[float, str, int]]:
    """Up to CIK_NEAR_LIMIT names that share the first word, best ratio first."""
    target = normalise(tiingo_name)
    words = target.split()
    if not words:
        return []
    scored = []
    for norm, name, cik in index.by_first.get(words[0], []):
        ratio = difflib.SequenceMatcher(None, target, norm).ratio()
        scored.append((ratio, name, cik))
    scored.sort(key=lambda row: (-row[0], row[1], row[2]))
    return scored[: config.CIK_NEAR_LIMIT]


def _check_parse(rows: list, skipped: int, non_blank: int) -> None:
    if not rows:
        raise RuntimeError("SEC cik-lookup-data.txt has no NAME:CIK: rows")
    if non_blank and skipped > config.CIK_LOOKUP_MAX_SKIP_SHARE * non_blank:
        raise RuntimeError(
            "SEC cik-lookup-data.txt skipped more than 1% of non-blank lines"
        )


def _lookup_row(line: str) -> tuple[str, tuple[str, int] | None]:
    if not line.endswith(":"):
        return "bad", None
    name, sep, cik_text = line[:-1].rpartition(":")
    if sep != ":" or not cik_text.strip().isdigit():
        return "bad", None
    if not name.strip():
        return "empty", None
    return "ok", (name.strip(), int(cik_text.strip()))
