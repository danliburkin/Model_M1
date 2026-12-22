"""Download dashboard. Run: streamlit run app/downloads.py

Reads only data/progress.jsonl. The calculations live in v2.download_view.
"""

from __future__ import annotations

from datetime import datetime, timezone

import streamlit as st

from v2 import config, download_view


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def main() -> None:
    st.set_page_config(page_title="Download dashboard", layout="wide")
    st.title("Downloads")
    live = st.fragment(run_every=config.DOWNLOAD_REFRESH_S)(_draw_run)
    live()


def _draw_run() -> None:
    events = download_view.read_events(config.PROGRESS_PATH)
    runs = download_view.list_runs(events)
    if not runs:
        st.info("No download run is recorded yet.")
        return
    picked = st.selectbox(
        "Run",
        _run_options(runs),
        format_func=_label_for(runs),
        key="download_run",
    )
    run = _picked_run(runs, picked)
    now = _utc_now()
    run_events = download_view.events_for_run(events, run["start"])
    rows = download_view.job_rows(run_events, now)
    warning = download_view.stale_warning(rows, now)
    if warning:
        st.warning(warning)
    _draw_jobs(rows)
    _draw_problems(download_view.problem_units(run_events))


def _run_options(runs: list[dict]) -> list[int]:
    """Latest first, then every run newest first. Values are start positions."""
    return [config.DOWNLOAD_LATEST_RUN] + [run["start"] for run in reversed(runs)]


def _label_for(runs: list[dict]):
    def label(position: int) -> str:
        return _run_label(runs, position)

    return label


def _run_label(runs: list[dict], position: int) -> str:
    if position == config.DOWNLOAD_LATEST_RUN:
        return "Latest run"
    for run in runs:
        if run["start"] == position:
            return f"{run['run_id']} ({run['status']})"
    return str(position)


def _picked_run(runs: list[dict], picked: int) -> dict:
    if picked == config.DOWNLOAD_LATEST_RUN:
        return runs[-1]
    for run in runs:
        if run["start"] == picked:
            return run
    return runs[-1]


def _draw_jobs(rows: list[dict]) -> None:
    table = [_job_line(row) for row in rows]
    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "progress": st.column_config.ProgressColumn(
                "progress bar", min_value=0.0, max_value=1.0
            ),
        },
    )


def _job_line(row: dict) -> dict:
    return {
        "job": row["job"],
        "state": row["state"],
        "progress": _fraction(row),
        "units": _units(row),
        "received": _counts(row["received"]),
        "written": _counts(row["written"]),
        "units per hour": _rate(row),
        "time left": _left(row),
        "last line": _last(row),
    }


def _draw_problems(problems: list[dict]) -> None:
    st.subheader("Empty and error units")
    if problems:
        st.dataframe(problems, hide_index=True)
    else:
        st.info("No empty or error unit in this run.")


def _units(row: dict) -> str:
    if row["to_pull"] is None:
        return "—"
    return f"{row['units_done']:,} of {row['to_pull']:,}"


def _counts(counts: dict) -> str:
    if not counts:
        return "0"
    return ", ".join(f"{name} {counts[name]:,}" for name in counts)


def _rate(row: dict) -> str:
    if row["rate_per_hour"] is None:
        return "—"
    return f"{row['rate_per_hour']:.1f} units/hour"


def _left(row: dict) -> str:
    if row["time_left_hours"] is None:
        return "—"
    return f"{row['time_left_hours'] * 60:.1f} min"


def _last(row: dict) -> str:
    if row["last_at"] is None:
        return "—"
    return row["last_at"].strftime("%H:%M:%S") + " UTC"


def _fraction(row: dict):
    if row["to_pull"] is None:
        return None
    if row["to_pull"] == 0:
        return 1.0 if row["state"] in ("done", "failed") else 0.0
    share = row["units_done"] / row["to_pull"]
    if share > 1:
        return 1.0
    return share


if __name__ == "__main__":
    main()
