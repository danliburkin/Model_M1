"""Quarterly gaps, their interval, the shuffles and the label (protocol §7 and §8)."""

from __future__ import annotations

import numpy as np
from scipy.stats import t

MIN_SIDE = 50
SHUFFLES = 10_000
QUARTER_SQL = """
    SELECT quarter,
           NULLIF(COUNT(*) FILTER (WHERE flagged IS NULL), 0) AS reports,
           COUNT(*) FILTER (WHERE flagged) AS flagged,
           COUNT(*) FILTER (WHERE NOT flagged) AS opposite,
           AVG(outcome) FILTER (WHERE flagged) AS flagged_share,
           AVG(outcome) FILTER (WHERE NOT flagged) AS opposite_share
    FROM (SELECT quarter, flagged, outcome FROM gap_row WHERE name = $1
          UNION ALL
          SELECT quarter, NULL, NULL FROM sorted WHERE study = $1)  -- also quarters without a kept cell
    GROUP BY quarter
    ORDER BY quarter
"""
CELL_SQL = """
    SELECT quarter, size_group, move_group, change, worse
    FROM sorted
    WHERE study = 'main' AND cell_rows >= 25
    ORDER BY quarter, size_group, move_group, act_symbol, event_date
"""


def quarter_gaps(con, name: str, min_side: int, quarters: list | None = None) -> dict:
    """Gaps of the quarters that enter, and the quarters left out with their counts."""
    entered, left_out = [], []
    for quarter, reports, flagged, opposite, flagged_share, opposite_share in con.execute(QUARTER_SQL, [name]).fetchall():
        if quarters is not None and quarter not in quarters:
            continue
        row = {"quarter": quarter, "reports": reports, "flagged": flagged, "opposite": opposite}
        if min(flagged, opposite) < min_side:
            left_out.append(row)
            continue
        entered.append(row | {
            "flagged_share": flagged_share, "opposite_share": opposite_share,
            "gap": flagged_share - opposite_share,
        })
    return {"quarters": entered, "left_out": left_out} | interval([row["gap"] for row in entered])


def interval(gaps: list[float]) -> dict:
    """Plain average with its 95% Student interval."""
    if len(gaps) < 2:
        return {"average": None, "low": None, "high": None}
    average = float(np.mean(gaps))
    half = float(t.ppf(0.975, len(gaps) - 1) * np.std(gaps, ddof=1) / np.sqrt(len(gaps)))
    return {"average": average, "low": average - half, "high": average + half}


def ends(changes: np.ndarray, worse: np.ndarray) -> tuple[int, int]:
    """Worse reports in the bottom and in the top fifth of a cell. The fifths are NTILE's."""
    ranked = worse[np.argsort(changes, kind="stable")]
    fifth, rest = divmod(len(ranked), 5)
    return ranked[: fifth + (rest > 0)].sum(), ranked[len(ranked) - fifth :].sum()


def average_gap(cells: list, quarters: list[dict], reorder) -> float:
    bottom = dict.fromkeys((row["quarter"] for row in quarters), 0)
    top = dict(bottom)
    for quarter, changes, worse in cells:
        low, high = ends(reorder(changes), worse)
        if quarter in bottom:
            bottom[quarter] += low
            top[quarter] += high
    return float(np.mean([
        top[row["quarter"]] / row["flagged"] - bottom[row["quarter"]] / row["opposite"] for row in quarters
    ]))


def shuffle_check(con, main: dict) -> dict:
    """Share of shuffles that reach the real average gap, and the mean of all shuffles."""
    frame = con.execute(CELL_SQL).df()
    cells = [
        (key[0].date(), cell["change"].to_numpy(), cell["worse"].to_numpy())
        for key, cell in frame.groupby(["quarter", "size_group", "move_group"], sort=True)
    ]
    if abs(average_gap(cells, main["quarters"], lambda changes: changes) - main["average"]) > 1e-9:
        raise RuntimeError("the gap from SQL and the gap from Python differ")
    generator = np.random.default_rng(0)
    averages = np.array([
        average_gap(cells, main["quarters"], generator.permutation) for _ in range(SHUFFLES)
    ])
    mean = float(averages.mean())
    if abs(mean) > 0.005:
        raise RuntimeError(f"shuffle mean {mean:.4f} is more than 0.5 points from zero: the code is wrong")
    return {"reach": float((averages >= main["average"] - 1e-12).mean()), "mean": mean}


def label(main: dict, reach: float) -> str:
    if main["high"] < 0:
        return "opposite direction, no claim"
    if main["low"] <= 0 or reach >= 0.025:
        return "no effect found"
    if main["average"] < 0.04:
        return "real, smaller than published"
    return "at least as large as published"
