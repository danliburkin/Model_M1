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
    st.markdown(
        f'<meta http-equiv="refresh" content="{config.DOWNLOAD_REFRESH_S}">',
        unsafe_allow_html=True,
    )
    events = download_view.read_events(config.PROGRESS_PATH)
    runs = download_view.list_runs(events)
    if not runs:
        st.info("No download run is recorded yet.")
        return
    labels = [_label(run) for run in reversed(runs)]
    picked = st.selectbox("Run", labels)
    run = runs[len(runs) - 1 - labels.index(picked)]
    now = _utc_now()
    run_events = download_view.events_for_run(events, run["run_id"])
    rows = download_view.job_rows(run_events, now)
    warning = download_view.stale_warning(rows, now)
    if warning:
        st.warning(warning)
    _draw_jobs(rows)
    _draw_problems(download_view.problem_units(run_events))


def _label(run: dict) -> str:
    return f"{run['run_id']} ({run['status']})"


def _draw_jobs(rows: list[dict]) -> None:
    for row in rows:
        st.write(
            f"{row['job']}: {row['state']}; "
            f"units {_units(row)}; "
            f"received {_counts(row['received'])}; "
            f"written {_counts(row['written'])}; "
            f"rate {_rate(row)}; "
            f"time left {_left(row)}; "
            f"last {_last(row)}"
        )
        fraction = _fraction(row)
        if fraction is not None:
            st.progress(fraction)


def _draw_problems(problems: list[dict]) -> None:
    st.subheader("Empty and error units")
    if problems:
        st.dataframe(problems, hide_index=True)
    else:
        st.info("No empty or error unit in this run.")


def _units(row: dict) -> str:
    if row["to_pull"] is None:
        return "—"
    return f"{row['units_done']} of {row['to_pull']}"


def _counts(counts: dict) -> str:
    if not counts:
        return "0"
    return ", ".join(f"{name} {counts[name]}" for name in counts)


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
