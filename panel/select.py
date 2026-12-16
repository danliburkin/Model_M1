"""Point-in-time contract selection. Pure functions: no database and no HTTP."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from panel.calendar import (
    monthly_expiries,
    session_on_or_after,
    session_on_or_before,
)

UNIVERSE_A = (
    "NVDA",
    "AMD",
    "AVGO",
    "MU",
    "MRVL",
    "ORCL",
    "CRWV",
    "SMH",
    "QQQ",
    "META",
    "GOOGL",
    "AMZN",
    "MSFT",
    "AAPL",
    "INTC",
)

# Absolute dollars. The same sequence for every name and every date.
LATTICE_J = range(-40, 251)
LATTICE = tuple(1.05**j for j in LATTICE_J)
LADDER_DAYS = (100, 70, 56, 42, 28)
NEAR_FRACTION = 0.025
BAND_LO = 0.80
BAND_HI = 1.20
LIST_LO = 0.78
LIST_HI = 1.22
EXPOSURE_LO = 0.85
EXPOSURE_HI = 1.15


def universe_names(which: str, members_path: Path) -> list[str]:
    if which == "a":
        return list(UNIVERSE_A)
    if which != "b":
        raise ValueError(f"universe must be a or b, got {which}")
    if not members_path.is_file():
        raise FileNotFoundError(
            f"{members_path} is missing; universe B needs data/ndx_members.json"
        )
    members = json.loads(members_path.read_text())
    names = [str(ticker) for ticker in members]
    for extra in ("QQQ", "SMH"):
        if extra not in names:
            names.append(extra)
    return names


def expiry_span(
    expiry: date, window_start: date, window_end: date
) -> tuple[date, date] | None:
    start = max(window_start, expiry - timedelta(days=100))
    end = min(window_end, expiry - timedelta(days=1))
    if start > end:
        return None
    return start, end


def selection_band(s_lo: float, s_hi: float) -> tuple[float, float]:
    return BAND_LO * s_lo, BAND_HI * s_hi


def list_bounds(s_lo: float, s_hi: float) -> tuple[float, float]:
    return LIST_LO * s_lo, LIST_HI * s_hi


def exposure_inside_band(spot: float, s_lo: float, s_hi: float) -> bool:
    """[0.85·S_t, 1.15·S_t] sits inside [0.80·S_lo, 1.20·S_hi]."""
    low, high = selection_band(s_lo, s_hi)
    return low <= EXPOSURE_LO * spot and EXPOSURE_HI * spot <= high


def lattice_points() -> tuple[float, ...]:
    return LATTICE


def lattice_in_band(band_lo: float, band_hi: float) -> list[float]:
    return [point for point in LATTICE if band_lo <= point <= band_hi]


def select_lattice_strikes(
    listed: list[float], band_lo: float, band_hi: float
) -> list[float]:
    """Nearest listed strike within 2.5% of each in-band lattice point."""
    if not listed:
        return []
    chosen: list[float] = []
    seen: set[float] = set()
    for point in lattice_in_band(band_lo, band_hi):
        nearest = min(listed, key=lambda strike: (abs(strike - point), strike))
        if point == 0 or abs(nearest - point) / point > NEAR_FRACTION:
            continue
        key = round(nearest, 4)
        if key in seen:
            continue
        seen.add(key)
        chosen.append(nearest)
    return chosen


def is_standard_contract(ticker: str, underlying: str, shares) -> bool:
    if shares is None:
        return False
    try:
        shares_ok = float(shares) == 100.0
    except (TypeError, ValueError):
        return False
    pattern = rf"^O:{re.escape(underlying)}\d{{6}}[CP]\d{{8}}$"
    return shares_ok and re.fullmatch(pattern, ticker or "") is not None


def keep_standard(rows: list[dict], underlying: str) -> tuple[list[dict], int]:
    kept: list[dict] = []
    dropped = 0
    for row in rows:
        if is_standard_contract(
            row.get("ticker") or "", underlying, row.get("shares_per_contract")
        ):
            kept.append(row)
        else:
            dropped += 1
    return kept, dropped


def select_contracts(rows: list[dict], band_lo: float, band_hi: float, mode: str) -> list[dict]:
    if mode == "alpaca":
        return [row for row in rows if band_lo <= float(row["strike_price"]) <= band_hi]
    if mode != "massive":
        raise ValueError(f"bar_mode must be massive or alpaca, got {mode}")
    listed = sorted({float(row["strike_price"]) for row in rows})
    wanted = {round(strike, 4) for strike in select_lattice_strikes(listed, band_lo, band_hi)}
    chosen: list[dict] = []
    seen: set[tuple[float, str]] = set()
    for row in rows:
        contract_type = (row.get("contract_type") or "").lower()
        if contract_type not in ("call", "put"):
            continue
        key = (round(float(row["strike_price"]), 4), contract_type)
        if key[0] not in wanted or key in seen:
            continue
        seen.add(key)
        chosen.append(row)
    return chosen


def close_range(
    closes: dict[date, float], start: date, end: date
) -> tuple[float, float] | None:
    values = [
        price
        for day, price in closes.items()
        if start <= day <= end and price is not None
    ]
    if not values:
        return None
    return min(values), max(values)


@dataclass(frozen=True)
class SpanPart:
    span_start: date
    span_end: date
    as_of_override: date | None
    split_ex: date | None


def cut_span(
    span_start: date,
    span_end: date,
    ex_dates: list[date],
    sessions: list[date],
) -> list[SpanPart]:
    """Split a span at each ex-date. The earlier part is listed the session before."""
    cuts = sorted(day for day in ex_dates if span_start < day <= span_end)
    parts: list[SpanPart] = []
    cursor = span_start
    for ex_date in cuts:
        end = session_on_or_before(ex_date - timedelta(days=1), sessions)
        if end is not None and cursor <= end:
            parts.append(SpanPart(cursor, end, end, ex_date))
        nxt = session_on_or_after(ex_date, sessions)
        if nxt is None:
            return parts
        cursor = nxt
    if cursor <= span_end:
        parts.append(SpanPart(cursor, span_end, None, None))
    return parts


def massive_as_ofs(
    expiry: date, span_start: date, span_end: date, sessions: list[date]
) -> list[date]:
    """Oldest listing date first. Each offset is a session, not before the span."""
    found: list[date] = []
    for days in LADDER_DAYS:
        raw = expiry - timedelta(days=days)
        if raw < span_start:
            raw = span_start
        session = session_on_or_before(raw, sessions)
        if session is None or session < span_start:
            session = session_on_or_after(span_start, sessions)
        if session is None or session < span_start or session > span_end:
            continue
        if session not in found:
            found.append(session)
    return found


@dataclass(frozen=True)
class ExpiryPlan:
    underlying: str
    expiry: date
    span_start: date
    span_end: date
    s_lo: float
    s_hi: float
    as_of_override: date | None
    split_ex: date | None

    def band(self) -> tuple[float, float]:
        return selection_band(self.s_lo, self.s_hi)

    def as_ofs(self, sessions: list[date], mode: str) -> list[date]:
        if self.as_of_override is not None:
            return [self.as_of_override]
        if mode == "alpaca":
            session = session_on_or_before(self.span_end, sessions)
            if session is None or session < self.span_start:
                return []
            return [session]
        return massive_as_ofs(self.expiry, self.span_start, self.span_end, sessions)


def plan_underlying(
    underlying: str,
    window_start: date,
    window_end: date,
    closes: dict[date, float],
    ex_dates: list[date],
    sessions: list[date],
    expiry_filter: date | None = None,
) -> list[ExpiryPlan]:
    plans: list[ExpiryPlan] = []
    for expiry in monthly_expiries(window_start, window_end):
        if expiry_filter is not None and expiry != expiry_filter:
            continue
        span = expiry_span(expiry, window_start, window_end)
        if span is None:
            continue
        for part in cut_span(span[0], span[1], ex_dates, sessions):
            rng = close_range(closes, part.span_start, part.span_end)
            if rng is None:
                continue
            plans.append(
                ExpiryPlan(
                    underlying=underlying,
                    expiry=expiry,
                    span_start=part.span_start,
                    span_end=part.span_end,
                    s_lo=rng[0],
                    s_hi=rng[1],
                    as_of_override=part.as_of_override,
                    split_ex=part.split_ex,
                )
            )
    return plans


def oldest_first(plans: list[ExpiryPlan]) -> list[ExpiryPlan]:
    return sorted(plans, key=lambda plan: (plan.span_start, plan.underlying, plan.expiry))


def exposure_held(plan: ExpiryPlan, closes: dict[date, float]) -> bool:
    for day, price in closes.items():
        if plan.span_start <= day <= plan.span_end and price is not None:
            if not exposure_inside_band(price, plan.s_lo, plan.s_hi):
                return False
    return True
