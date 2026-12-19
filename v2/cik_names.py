"""Normalise company names and pick CIK candidates from the SEC lookup file.

A match is an equal normalised name. With no match, names that share the
first word are ranked by difflib ratio.
"""

from __future__ import annotations

import difflib
import re

from v2 import config

# Trailing state or country tag used in EDGAR names, for example /DE/.
_TAG = re.compile(r"/[A-Z]{2}/\s*$")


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


def parse_lookup(text: str) -> list[tuple[str, int]]:
    """NAME:CIK: lines. A blank line is skipped. A bad CIK raises."""
    rows = []
    seen = set()
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        parsed = _lookup_row(line)
        if parsed in seen:
            continue
        seen.add(parsed)
        rows.append(parsed)
    if not rows:
        raise RuntimeError("SEC cik-lookup-data.txt has no NAME:CIK: rows")
    return rows


def exact_matches(tiingo_name: str, rows: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Lookup rows whose normalised name equals the Tiingo name."""
    target = normalise(tiingo_name)
    if not target:
        return []
    return [row for row in rows if normalise(row[0]) == target]


def near_matches(
    tiingo_name: str, rows: list[tuple[str, int]]
) -> list[tuple[float, str, int]]:
    """Up to CIK_NEAR_LIMIT names that share the first word, best ratio first."""
    target = normalise(tiingo_name)
    words = target.split()
    if not words:
        return []
    first = words[0]
    scored = []
    for name, cik in rows:
        norm = normalise(name)
        parts = norm.split()
        if not parts or parts[0] != first:
            continue
        ratio = difflib.SequenceMatcher(None, target, norm).ratio()
        scored.append((ratio, name, cik))
    scored.sort(key=lambda row: (-row[0], row[1], row[2]))
    return scored[: config.CIK_NEAR_LIMIT]


def _lookup_row(line: str) -> tuple[str, int]:
    if not line.endswith(":"):
        raise RuntimeError("SEC cik-lookup-data.txt line is not NAME:CIK:")
    name, sep, cik_text = line[:-1].rpartition(":")
    if sep != ":" or not name.strip() or not cik_text.strip().isdigit():
        raise RuntimeError("SEC cik-lookup-data.txt line is not NAME:CIK:")
    return (name.strip(), int(cik_text.strip()))
