"""Choose one put and one call and return the lean."""

from __future__ import annotations

from datetime import date

from v3 import config


def lean_on_day(rows: list[dict]) -> float | None:
    """Lean for one symbol and date, or None when no reading exists."""
    real = _without_copies(rows)
    usable = [row for row in real if _usable(row)]
    expiry = _expiry(usable)
    if expiry is None:
        return None
    same = [row for row in usable if row["expiration"] == expiry]
    put = _nearest(same, "Put", config.PUT_TARGET)
    call = _nearest(same, "Call", config.CALL_TARGET)
    if put is None or call is None:
        return None
    return float(put["vol"]) - float(call["vol"])


def _without_copies(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        key = (row["expiration"], _kind(row["call_put"]), row["vol"])
        groups.setdefault(key, []).append(row)
    kept = []
    for group in groups.values():
        if len(group) == 1 or group[0]["vol"] is None:
            kept.extend(group)
            continue
        kept.append(_real_strike(group))
    return kept


def _real_strike(group: list[dict]) -> dict:
    def key(row: dict) -> tuple:
        delta = row["delta"]
        distance = abs(abs(float(delta)) - config.COPY_DELTA) if delta is not None else 9
        return (distance, float(row["strike"]))

    return min(group, key=key)


def _usable(row: dict) -> bool:
    if not _quote_ok(row):
        return False
    if row["vol"] is None or float(row["vol"]) <= 0:
        return False
    if row["delta"] is None:
        return False
    delta = float(row["delta"])
    kind = _kind(row["call_put"])
    if kind == "Put":
        return config.PUT_LOW <= delta <= config.PUT_HIGH
    if kind == "Call":
        return config.CALL_LOW <= delta <= config.CALL_HIGH
    return False


def _quote_ok(row: dict) -> bool:
    bid, ask = row["bid"], row["ask"]
    if bid is None or ask is None:
        return False
    bid, ask = float(bid), float(ask)
    if bid <= 0 or ask < bid:
        return False
    midpoint = (bid + ask) / 2
    return (ask - bid) <= 0.5 * midpoint


def _expiry(rows: list[dict]) -> date | None:
    by_expiry: dict[date, set[str]] = {}
    quote_date = None
    for row in rows:
        quote_date = row["date"]
        by_expiry.setdefault(row["expiration"], set()).add(_kind(row["call_put"]))
    choices = []
    for expiry, kinds in by_expiry.items():
        if "Put" not in kinds or "Call" not in kinds:
            continue
        days = (expiry - quote_date).days
        if config.MIN_DAYS <= days <= config.MAX_DAYS:
            choices.append(expiry)
    if not choices:
        return None
    return min(choices, key=lambda expiry: (abs((expiry - quote_date).days - config.TARGET_DAYS), expiry))


def _nearest(rows: list[dict], kind: str, target: float) -> dict | None:
    chosen = [row for row in rows if _kind(row["call_put"]) == kind]
    if not chosen:
        return None

    def key(row: dict) -> tuple:
        gap = float(row["ask"]) - float(row["bid"])
        return (abs(float(row["delta"]) - target), gap, float(row["strike"]))

    return min(chosen, key=key)


def _kind(value: str) -> str:
    text = str(value).strip().lower()
    if text in {"put", "p"}:
        return "Put"
    if text in {"call", "c"}:
        return "Call"
    return str(value)
