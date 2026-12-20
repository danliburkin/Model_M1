"""Build option_iv, smile_fit, surface_feature and coverage.

The job reads the research database. --start and --end default to the
option window. Coverage is rebuilt from every feature row, not only the window.
"""

from __future__ import annotations

import argparse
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


def run(con, start: date, end: date) -> dict[str, int]:
    """Replace the window's surface rows, then rebuild coverage."""
    _check(start, end)
    _clear(con, start, end)
    counts = {
        "option_iv": build_iv(con, start, end),
        "smile_fit": build_fits(con, start, end),
        "surface_feature": build_features(con, start, end),
        "surface_month": surface_drops.build(con, start, end),
    }
    build_coverage(con)
    return counts


def build_iv(con, start: date, end: date) -> int:
    """Write option_iv for the window."""
    rows = surface_points.iv_rows(con, start, end)
    _insert(con, surface_points.IV_INSERT, rows)
    return len(rows)


def build_fits(con, start: date, end: date) -> int:
    """Write smile_fit for the window."""
    rows = surface_fit.fit_rows(con, start, end, surface_fit.ex_dates(con))
    _insert(con, surface_fit.FIT_INSERT, rows)
    return len(rows)


def build_features(con, start: date, end: date) -> int:
    """Write surface_feature for the window."""
    rows = surface_read.feature_rows(con, start, end)
    _insert(con, surface_read.FEATURE_INSERT, rows)
    return len(rows)


def build_coverage(con) -> None:
    """Delete coverage and fill it from surface_feature."""
    con.execute(_script(config.COVERAGE_SQL))


def _check(start: date, end: date) -> None:
    if start > end:
        raise RuntimeError("start is after end")
    if start >= config.HOLDOUT_START or end >= config.HOLDOUT_START:
        raise RuntimeError("the surface window includes the holdout")


def _clear(con, start: date, end: date) -> None:
    bounds = [start, end]
    con.execute("DELETE FROM option_iv WHERE date BETWEEN ? AND ?", bounds)
    con.execute("DELETE FROM smile_fit WHERE date BETWEEN ? AND ?", bounds)
    con.execute("DELETE FROM surface_feature WHERE date BETWEEN ? AND ?", bounds)
    surface_drops.clear(con, start, end)


def _insert(con, sql: str, rows: list) -> None:
    if rows:
        con.executemany(sql, rows)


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
    con = db.connect("research")
    try:
        counts = run(con, start, end)
    finally:
        con.close()
    for name, count in counts.items():
        print(f"{name} written={count}")


if __name__ == "__main__":
    main()
