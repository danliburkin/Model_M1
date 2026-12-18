"""Turn the SEC ticker file and the manual CSV into cik_map rows.

company_tickers.json has the current ticker and no dates. Each ticker
starts at MEMBER_START and stays open. A manual row replaces that
coverage on the dates they share. The note column is not stored.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

from v2 import config


def parse_sec(payload: object) -> list[tuple]:
    """One open row per current ticker. A repeated ticker keeps the last row."""
    if not isinstance(payload, dict):
        raise RuntimeError("SEC company_tickers.json is not an object")
    by_ticker = {}
    for item in payload.values():
        row = _sec_row(item)
        by_ticker[row[0]] = row
    return list(by_ticker.values())


def read_manual(path: Path) -> list[tuple]:
    """Manual rows. A blank valid_to means the row has no end date."""
    if not path.is_file():
        raise RuntimeError(f"manual CIK file is missing: {path.name}")
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        _check_header(reader.fieldnames)
        return [_manual_row(line) for line in reader if _filled(line)]


def resolve(sec_rows: list[tuple], manual_rows: list[tuple]) -> list[tuple]:
    """Cut SEC coverage where a manual row covers the same ticker and dates."""
    by_ticker = {}
    for row in sec_rows:
        by_ticker[row[0]] = [row]
    grouped = {}
    for row in manual_rows:
        grouped.setdefault(row[0], []).append(row)
    for ticker, rows in grouped.items():
        ordered = sorted(rows, key=lambda item: item[1])
        if _overlaps(ordered):
            raise RuntimeError(f"manual CIK rows overlap for {ticker}")
        pieces = by_ticker.get(ticker, [])
        for manual in ordered:
            pieces = _override(pieces, manual)
        by_ticker[ticker] = pieces
    resolved = []
    for ticker in sorted(by_ticker):
        resolved.extend(sorted(by_ticker[ticker], key=lambda item: item[1]))
    return resolved


def _sec_row(item: object) -> tuple:
    if not isinstance(item, dict):
        raise RuntimeError("SEC company_tickers.json row is not an object")
    ticker = str(item.get("ticker") or "").strip().upper()
    if not ticker or "cik_str" not in item or "title" not in item:
        raise RuntimeError("SEC company_tickers.json row lacks ticker, cik_str or title")
    try:
        cik = int(item["cik_str"])
    except (TypeError, ValueError):
        raise RuntimeError("SEC company_tickers.json cik_str is not an integer") from None
    company = str(item["title"]).strip()
    return (ticker, config.MEMBER_START, None, cik, company, "sec_tickers")


def _check_header(fieldnames) -> None:
    names = list(fieldnames or [])
    missing = [name for name in config.CIK_MANUAL_COLUMNS if name not in names]
    if missing:
        raise RuntimeError("manual CIK file is missing columns: " + ", ".join(missing))


def _filled(line: dict) -> bool:
    return any((value or "").strip() for value in line.values())


def _manual_row(line: dict) -> tuple:
    ticker = (line.get("ticker") or "").strip().upper()
    if not ticker:
        raise RuntimeError("manual CIK file has a blank ticker")
    valid_from = _date(line.get("valid_from"), ticker, "valid_from", True)
    valid_to = _date(line.get("valid_to"), ticker, "valid_to", False)
    if valid_to is not None and valid_to < valid_from:
        raise RuntimeError(f"manual CIK valid_to is before valid_from for {ticker}")
    cik = _cik(line.get("cik"), ticker)
    company = (line.get("company") or "").strip()
    return (ticker, valid_from, valid_to, cik, company, "manual")


def _cik(value, ticker: str) -> int:
    text = (value or "").strip()
    if not text:
        raise RuntimeError(f"manual CIK file has no CIK for {ticker}")
    try:
        return int(text)
    except ValueError:
        raise RuntimeError(f"manual CIK is not an integer for {ticker}") from None


def _date(value, ticker: str, column: str, required: bool):
    text = (value or "").strip()
    if not text:
        if required:
            raise RuntimeError(f"manual CIK file has no {column} for {ticker}")
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise RuntimeError(f"manual CIK {column} is not YYYY-MM-DD for {ticker}") from None


def _overlaps(rows: list[tuple]) -> bool:
    previous_end = None
    for index, row in enumerate(rows):
        start, end = row[1], row[2]
        if index and (previous_end is None or start <= previous_end):
            return True
        previous_end = end
    return False


def _override(pieces: list[tuple], manual: tuple) -> list[tuple]:
    kept = []
    for piece in pieces:
        kept.extend(_outside(piece, manual[1], manual[2]))
    kept.append(manual)
    return kept


def _outside(piece: tuple, start: date, end: date | None) -> list[tuple]:
    """Parts of piece outside the inclusive manual range."""
    p_start, p_end = piece[1], piece[2]
    if _apart(p_start, p_end, start, end):
        return [piece]
    kept = []
    if p_start < start:
        kept.append(_span(piece, p_start, start - timedelta(days=1)))
    if end is not None and (p_end is None or p_end > end):
        kept.append(_span(piece, end + timedelta(days=1), p_end))
    return kept


def _apart(p_start: date, p_end: date | None, start: date, end: date | None) -> bool:
    if end is not None and p_start > end:
        return True
    if p_end is not None and start > p_end:
        return True
    return False


def _span(piece: tuple, start: date, end: date | None) -> tuple:
    return (piece[0], start, end, piece[3], piece[4], piece[5])
