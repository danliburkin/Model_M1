"""SEC acceptance clocks: JSON is UTC, the header is New York time."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from v2 import config

_NEW_YORK = ZoneInfo(config.NEW_YORK)


def json_clock(text: str | None) -> str | None:
    """YYYYMMDDHHMMSS in New York time from a UTC ISO acceptance timestamp."""
    digits = _utc_digits(text)
    if digits is None:
        return None
    try:
        utc = datetime.strptime(digits, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return utc.astimezone(_NEW_YORK).strftime("%Y%m%d%H%M%S")


def header_clock(text: str | None) -> str | None:
    """The first 14 digits of ACCEPTANCE-DATETIME."""
    if not text:
        return None
    raw = str(text).strip()
    if len(raw) < 14 or not raw[:14].isdigit():
        return None
    return raw[:14]


def reason(acceptance_json: str | None, header: str | None) -> str | None:
    """None when the clocks match. Otherwise disagree or an unreadable side."""
    json_stamp = json_clock(acceptance_json)
    header_stamp = header_clock(header)
    if json_stamp is None and header_stamp is None:
        return "both unreadable"
    if json_stamp is None:
        return "json unreadable"
    if header_stamp is None:
        return "header unreadable"
    if json_stamp != header_stamp:
        return "disagree"
    return None


def _utc_digits(text: str | None) -> str | None:
    """The first 19 characters as YYYYMMDDHHMMSS. The suffix is not read."""
    if not text:
        return None
    raw = str(text).strip()
    if len(raw) < 19 or raw[4] != "-" or raw[7] != "-" or raw[10] not in "T ":
        return None
    digits = raw[0:4] + raw[5:7] + raw[8:10] + raw[11:13] + raw[14:16] + raw[17:19]
    if raw[13] != ":" or raw[16] != ":" or not digits.isdigit():
        return None
    return digits
