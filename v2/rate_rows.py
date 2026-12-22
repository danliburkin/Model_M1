"""Treasury daily par yield CSV: the 3 Mo column, one date per row.

The header names the columns. Dates are MM/DD/YYYY. A file whose header
or a cell is not that shape raises, so a live run stops for the owner
to record the difference.
"""

from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime

from v2 import config


def csv_counts(text: str, year: int) -> tuple[int, int]:
    """(non-blank CSV rows, rows dated after LAST_INCLUDED_DATE)."""
    reader = _reader(text)
    _require_columns(_names(reader))
    received = 0
    holdout = 0
    for raw in reader:
        row = _cells(raw)
        if _blank(row):
            continue
        received += 1
        if _day(row, year) > config.LAST_INCLUDED_DATE:
            holdout += 1
    return received, holdout


def rows_from(text: str, year: int) -> list[tuple[date, float]]:
    """(date, bill_3m percent) for one year. The last copy of a date wins.

    A date after LAST_INCLUDED_DATE is dropped before `3 Mo` is read, so a
    bad holdout cell cannot stop the year.
    """
    reader = _reader(text)
    _require_columns(_names(reader))
    kept = {}
    for raw in reader:
        row = _cells(raw)
        if _blank(row):
            continue
        day = _day(row, year)
        if day > config.LAST_INCLUDED_DATE:
            continue
        kept[day] = _bill(row, day)
    return [(day, kept[day]) for day in sorted(kept)]


def _reader(text: str) -> csv.DictReader:
    body = text.lstrip("\ufeff")
    if not body.strip():
        raise RuntimeError("Treasury CSV format differs: the file is empty")
    return csv.DictReader(io.StringIO(body))


def _names(reader: csv.DictReader) -> list[str]:
    if not reader.fieldnames:
        raise RuntimeError("Treasury CSV format differs: there is no header")
    return [(name or "").strip() for name in reader.fieldnames]


def _require_columns(names: list[str]) -> None:
    missing = [
        name
        for name in (config.TREASURY_DATE_COLUMN, config.TREASURY_BILL_COLUMN)
        if name not in names
    ]
    if missing:
        listed = ", ".join(missing)
        raise RuntimeError(f"Treasury CSV format differs: missing {listed}")


def _cells(raw: dict) -> dict:
    cells = {}
    for key, value in raw.items():
        cells[(key or "").strip()] = (value or "").strip()
    return cells


def _blank(row: dict) -> bool:
    return not any(row.values())


def _day(row: dict, year: int) -> date:
    text = row.get(config.TREASURY_DATE_COLUMN, "")
    if len(text) != 10:
        raise RuntimeError(
            f"Treasury CSV format differs: date is not MM/DD/YYYY: {text}"
        )
    try:
        day = datetime.strptime(text, "%m/%d/%Y").date()
    except ValueError:
        raise RuntimeError(
            f"Treasury CSV format differs: date is not MM/DD/YYYY: {text}"
        ) from None
    if day.year != year:
        raise RuntimeError(f"Treasury CSV format differs: {text} is not in {year}")
    return day


def _bill(row: dict, day: date) -> float:
    text = row.get(config.TREASURY_BILL_COLUMN, "")
    try:
        value = float(text)
    except ValueError:
        raise RuntimeError(
            f"Treasury CSV format differs: 3 Mo is not a number on {day.isoformat()}: {text}"
        ) from None
    if not math.isfinite(value):
        raise RuntimeError(
            f"Treasury CSV format differs: 3 Mo is not finite on {day.isoformat()}"
        )
    return value
