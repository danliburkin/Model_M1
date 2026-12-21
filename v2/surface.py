"""Build option_iv, smile_fit, surface_feature and coverage.

The job reads the research database. --start and --end default to the
option window, then widen to whole calendar months clipped to that
window. Each calendar month is written on its own. Coverage is
rebuilt from every feature row, not only the window.
"""

from __future__ import annotations

import argparse
import calendar
from datetime import date
from pathlib import Path

from v2 import config, db, surface_drops, surface_fit, surface_points, surface_read

# The four functions BUILD §2.2 names. Tests and the synthetic check call these.
fit_smile = surface_fit.fit_smile
fit_points = surface_fit.fit_points
dividend_in_window = surface_fit.dividend_in_window
filter_reason = surface_points.filter_reason
bar_skip = surface_points.bar_skip
is_otm = surface_points.is_otm
continuous_rate = surface_points.continuous_rate
iv_at = surface_read.iv_at
interpolate_total_variance = surface_read.interpolate_total_variance
features_for_day = surface_read.features_for_day

_MARKS = (
    ("__OPTION_START__", "OPTION_START"),
    ("__OPTION_END__", "OPTION_END"),
    ("__COVERAGE_SESSIONS__", "COVERAGE_SESSIONS"),
    ("__ELIGIBLE_MIN__", "ELIGIBLE_MIN"),
)

IV_COLUMNS = (
    "contract", "date", "underlying", "expiry", "type", "strike", "days",
    "t_years", "spot_vwap", "r", "q", "forward", "k", "price", "volume",
    "iv", "status",
)
FIT_COLUMNS = (
    "underlying", "date", "expiry", "days", "t_years", "a", "b", "c",
    "n_points", "n_left", "n_right", "k_min", "k_max", "dispersion",
    "dividend_in_window", "status",
)
FEATURE_COLUMNS = (
    "underlying", "date", "atm30", "skew30", "term", "atm60", "status",
)


def run(con, start: date, end: date) -> dict[str, int]:
    """Replace the window's surface rows, then rebuild coverage."""
    _check(start, end)
    start, end = whole_month_window(start, end)
    _check(start, end)
    counts = {
        "option_iv": 0,
        "smile_fit": 0,
        "surface_feature": 0,
        "surface_month": 0,
    }
    for month_start, month_end in _month_windows(start, end):
        _clear(con, month_start, month_end)
        counts["option_iv"] += build_iv(con, month_start, month_end)
        counts["smile_fit"] += build_fits(con, month_start, month_end)
        counts["surface_feature"] += build_features(con, month_start, month_end)
        counts["surface_month"] += surface_drops.build(con, month_start, month_end)
    build_coverage(con)
    return counts


def build_iv(con, start: date, end: date) -> int:
    """Write option_iv for the window."""
    rows = surface_points.iv_rows(con, start, end)
    db.replace_rows(
        con, "option_iv", IV_COLUMNS, rows,
        dates=("date", "expiry"),
        texts=("contract", "underlying", "type", "status"),
    )
    return len(rows)


def build_fits(con, start: date, end: date) -> int:
    """Write smile_fit for the window."""
    rows = surface_fit.fit_rows(con, start, end, surface_fit.ex_dates(con))
    db.replace_rows(
        con, "smile_fit", FIT_COLUMNS, rows,
        dates=("date", "expiry"),
        texts=("underlying", "status"),
    )
    return len(rows)


def build_features(con, start: date, end: date) -> int:
    """Write surface_feature for the window."""
    rows = surface_read.feature_rows(con, start, end)
    db.replace_rows(
        con, "surface_feature", FEATURE_COLUMNS, rows,
        dates=("date",),
        texts=("underlying", "status"),
    )
    return len(rows)


def build_coverage(con) -> None:
    """Delete coverage and fill it from surface_feature."""
    con.execute(_script(config.COVERAGE_SQL))


def whole_month_window(start: date, end: date) -> tuple[date, date]:
    """Widen to whole calendar months, then clip to the option window."""
    first = date(start.year, start.month, 1)
    last = date(end.year, end.month, calendar.monthrange(end.year, end.month)[1])
    return max(first, config.OPTION_START), min(last, config.OPTION_END)


def _month_windows(start: date, end: date) -> list[tuple[date, date]]:
    """Clip each calendar month to the run window."""
    windows = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        first = date(year, month, 1)
        last = date(year, month, calendar.monthrange(year, month)[1])
        windows.append((max(start, first), min(end, last)))
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return windows


def _check(start: date, end: date) -> None:
    if start > end:
        raise RuntimeError("start is after end")
    if start >= config.HOLDOUT_START or end >= config.HOLDOUT_START:
        raise RuntimeError("the surface window includes the holdout")
    if end < config.OPTION_START or start > config.OPTION_END:
        raise RuntimeError("the surface window is outside the option window")


def _clear(con, start: date, end: date) -> None:
    bounds = [start, end]
    con.execute("DELETE FROM option_iv WHERE date BETWEEN ? AND ?", bounds)
    con.execute("DELETE FROM smile_fit WHERE date BETWEEN ? AND ?", bounds)
    con.execute("DELETE FROM surface_feature WHERE date BETWEEN ? AND ?", bounds)
    surface_drops.clear(con, start, end)


def _script(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    for mark, name in _MARKS:
        value = getattr(config, name)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        text = text.replace(mark, str(value))
    if "__" in text:
        raise RuntimeError(f"placeholder left in {path.name}")
    return text


def parse_args() -> tuple[date, date]:
    parser = argparse.ArgumentParser(description="Build the volatility surface.")
    parser.add_argument("--start", default=config.OPTION_START.isoformat())
    parser.add_argument("--end", default=config.OPTION_END.isoformat())
    args = parser.parse_args()
    return date.fromisoformat(args.start), date.fromisoformat(args.end)


def main() -> None:
    start, end = parse_args()
    _check(start, end)
    start, end = whole_month_window(start, end)
    print(f"start={start.isoformat()} end={end.isoformat()}")
    con = db.connect("research")
    try:
        counts = run(con, start, end)
    finally:
        con.close()
    for name, count in counts.items():
        print(f"{name} written={count}")


if __name__ == "__main__":
    main()
