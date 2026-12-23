"""Write docs/v3/RESULT.md from the run's record."""

from __future__ import annotations

PUBLISHED = (
    "Published abnormal-return differences (Atilgan 2014, Table 3): 81.5 basis points for the level, "
    "70.8 for the change from day -6 to day -1, 166.3 for the double sort. "
    "As a hit-rate gap, assuming an 8% standard deviation: 70.8 gives 3.5 points, 81.5 gives 4.1 points."
)
NOTES = {
    "own day": "may contain the closing-price error (§4.2)",
    "estimate no data": "only counted",
}


def quarter_name(day) -> str:
    return "April 2026" if (day.year, day.month) == (2026, 4) else f"{day.year}Q{(day.month + 2) // 3}"


def points(share: float) -> str:
    return f"{100 * share:+.2f}"


def gap_text(gap: dict) -> str:
    if gap["average"] is None:
        return "fewer than two quarters"
    return f"{points(gap['average'])} ({points(gap['low'])} to {points(gap['high'])})"


def side_line(name: str, gap: dict) -> str:
    rows = gap["quarters"]
    flagged, opposite = (sum(row[side] for row in rows) for side in ("flagged", "opposite"))
    shares = [
        f"{100 * sum(row[side] for row in rows) / len(rows):.1f}%" if rows else "-"
        for side in ("flagged_share", "opposite_share")
    ]
    result = NOTES[name] if name == "estimate no data" else gap_text(gap)
    note = f" {NOTES[name]}" if name == "own day" else ""
    return (
        f"| {name}{note and ':' + note} | {len(rows)} | {len(gap['left_out'])} "
        f"| {flagged} | {opposite} | {shares[0]} | {shares[1]} | {result} |"
    )


def write_result(path, record: dict) -> None:
    results = record["results"]
    main, shuffles = results["main"], results["shuffles"]
    lines = [
        "# Result of the v3 test", "",
        f"**{results['label'].capitalize()}**", "",
        "The gap is the share of flagged reports where the stock did worse than SPY, minus the same share "
        "of the opposite fifth, in percentage points.", "",
        f"- Average gap with its 95% interval: {gap_text(main)}, {len(main['quarters'])} quarters",
        f"- Shuffles that reach it: {100 * shuffles['reach']:.2f}%. The limit is 2.5%.",
        f"- Mean of all shuffles: {points(shuffles['mean'])}",
        f"- {PUBLISHED}", "",
        "## Quarters", "",
        "| Quarter | Reports | Flagged | Opposite | Flagged worse | Opposite worse | Gap |", "|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {quarter_name(row['quarter'])} | {row['reports']} | {row['flagged']} | {row['opposite']} "
        f"| {100 * row['flagged_share']:.1f}% | {100 * row['opposite_share']:.1f}% | {points(row['gap'])} |"
        for row in main["quarters"]
    ]
    lines += [
        f"| {quarter_name(row['quarter'])}: left out | {row['reports']} | {row['flagged']} | {row['opposite']} | | | |"
        for row in main["left_out"]
    ]
    lines += [
        "", "## Side reports", "", "They never change the result.", "",
        "| Report | Quarters | Left out | Flagged | Opposite | Flagged share | Opposite share | Average gap |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines += [side_line(name, gap) for name, gap in results["side"].items()] + [""]
    lines += [
        f"- {name}, left out: " + ", ".join(
            f"{quarter_name(row['quarter'])} ({row['flagged']} flagged, {row['opposite']} opposite)" for row in gap["left_out"]
        )
        for name, gap in results["side"].items() if gap["left_out"]
    ]
    lines += ["", "## Counts", ""] + [f"- {name}: {rows}" for name, rows in record["drop_counts"].items()]
    lines += ["", "## Inputs", "", f"- Protocol commit: {record['protocol_commit']}", f"- Code commit: {record['code_commit']}"]
    lines += [f"- Dolt {name}: {commit}" for name, commit in record["dolt_commits"].items()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
