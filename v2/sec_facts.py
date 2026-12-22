"""Parse SEC companyfacts JSON into sec_fact rows.

Only the tags in BUILD §5.20 are kept. Every unit published for those
tags is stored as received. A fact with no start date cannot use the
table key, so it is skipped.
"""

from __future__ import annotations

from datetime import date

from v2 import config, http


def facts_url(cik: int) -> str:
    padded = f"{int(cik):0{config.CIK_WIDTH}d}"
    return config.SEC_DATA + "/api/xbrl/companyfacts/CIK" + padded + ".json"


def parsed_count(payload: object) -> int:
    """Fact items under every tag and unit, before missing-field and holdout filters."""
    return _walk(payload, False, False)


def holdout_rows(payload: object) -> int:
    """Fact items under the stored tags whose filed date is on or after the holdout."""
    return _walk(payload, True, True)


def rows_from(payload: object, cik: int) -> list[tuple]:
    """One row per tag, unit, period and accession."""
    if not isinstance(payload, dict):
        raise RuntimeError("SEC companyfacts JSON is not an object")
    facts = payload.get("facts")
    if not isinstance(facts, dict):
        raise RuntimeError("SEC companyfacts JSON has no facts")
    rows = []
    wanted = set(config.FACT_TAGS)
    for group in facts.values():
        if not isinstance(group, dict):
            continue
        for tag, body in group.items():
            if tag not in wanted or not isinstance(body, dict):
                continue
            rows.extend(_unit_rows(body.get("units"), int(cik), tag))
    return rows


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


def _walk(payload: object, holdout_only: bool, stored_only: bool) -> int:
    if not isinstance(payload, dict):
        raise RuntimeError("SEC companyfacts JSON is not an object")
    facts = payload.get("facts")
    if not isinstance(facts, dict):
        raise RuntimeError("SEC companyfacts JSON has no facts")
    count = 0
    wanted = set(config.FACT_TAGS)
    for group in facts.values():
        if not isinstance(group, dict):
            continue
        for tag, body in group.items():
            if stored_only and tag not in wanted:
                continue
            if not isinstance(body, dict):
                continue
            count += _unit_count(body.get("units"), holdout_only)
    return count


def _unit_count(units, holdout_only: bool) -> int:
    if not isinstance(units, dict):
        return 0
    count = 0
    for items in units.values():
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if holdout_only:
                filed = _day(item.get("filed"))
                if filed is None or filed < config.HOLDOUT_START:
                    continue
            count += 1
    return count


def _unit_rows(units, cik: int, tag: str) -> list[tuple]:
    if not isinstance(units, dict):
        return []
    rows = []
    for unit, items in units.items():
        if not isinstance(items, list):
            continue
        for item in items:
            row = _fact_row(item, cik, tag, str(unit))
            if row is not None:
                rows.append(row)
    return rows


def _fact_row(item, cik: int, tag: str, unit: str):
    if not isinstance(item, dict):
        return None
    start = _day(item.get("start"))
    end = _day(item.get("end"))
    filed = _day(item.get("filed"))
    accession = _text(item.get("accn"))
    if start is None or end is None or filed is None or accession is None:
        return None
    if filed >= config.HOLDOUT_START:
        return None
    value = item.get("val")
    return (
        cik,
        tag,
        unit,
        start,
        end,
        accession,
        None if value is None else float(value),
        _int(item.get("fy")),
        _text(item.get("fp")),
        _text(item.get("form")),
        filed,
    )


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


def _int(value) -> int | None:
    if value is None or value == "":
        return None
    return int(value)
