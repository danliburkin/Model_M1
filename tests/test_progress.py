"""Progress lines are flushed counts, with no response values."""

import json
from datetime import datetime
from pathlib import Path

from v2 import config, progress


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 12, 20, 5)

    def __call__(self) -> datetime:
        return self.now


def test_start_unit_and_end_lines(capsys) -> None:
    clock = Clock()
    state = progress.begin("pull_options", 460, 0, clock)
    progress.pulled(
        state,
        clock(),
        clock(),
        "underlying=AAPL expiry=2026-01-16 start=2024-01-02 end=2026-04-30",
        "ok",
        [("contracts", 163), ("bars", 2345)],
        [("option_contract", 163), ("option_bar", 2345)],
        [("option_bar", 0)],
        0,
        None,
    )
    progress.end(state, clock)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "pull_options planned=460 done=0 to_pull=460"
    assert lines[1] == (
        "12:20:05 UTC pull_options 1/460 "
        "underlying=AAPL expiry=2026-01-16 start=2024-01-02 end=2026-04-30: "
        "ok, received 163 contracts, 2345 bars; "
        "wrote option_contract 163, option_bar 2345; 0.0 s"
    )
    assert lines[2] == (
        "pull_options end ok=1 empty=0 error=0; "
        "received 163 contracts, 2345 bars; "
        "wrote option_contract 163, option_bar 2345; 0.0 min"
    )


def test_deleted_holdout_and_error_note_are_printed(capsys) -> None:
    clock = Clock()
    state = progress.begin("pull_rates", 1, 0, clock)
    progress.pulled(
        state,
        clock(),
        clock(),
        "year=2026",
        "error",
        [("rows", 2)],
        [("treasury_curve", 0)],
        [("treasury_curve", 1)],
        1,
        "HTTP 500",
    )
    line = capsys.readouterr().out.splitlines()[1]
    assert "deleted treasury_curve 1" in line
    assert "dropped 1 holdout" in line
    assert "note HTTP 500" in line


def test_progress_prints_flush() -> None:
    text = Path(__file__).resolve().parents[1].joinpath("v2", "progress.py").read_text(
        encoding="utf-8"
    )
    assert "flush=True" in text
    assert "handle.flush()" in text


def test_json_events_match_printed_start_unit_and_end(capsys) -> None:
    clock = Clock()
    state = progress.begin("pull_options", 460, 0, clock)
    progress.pulled(
        state,
        clock(),
        clock(),
        "underlying=AAPL expiry=2026-01-16 start=2024-01-02 end=2026-04-30",
        "ok",
        [("contracts", 163), ("bars", 2345)],
        [("option_contract", 163), ("option_bar", 2345)],
        [("option_bar", 0)],
        0,
        None,
    )
    progress.end(state, clock)
    lines = capsys.readouterr().out.splitlines()
    events = [
        json.loads(line)
        for line in Path(config.PROGRESS_PATH).read_text(encoding="utf-8").splitlines()
    ]
    assert [event["kind"] for event in events] == ["start", "unit", "end"]
    start = events[0]
    assert start["job"] == "pull_options"
    assert start["at"] == "2026-04-30T12:20:05Z"
    assert lines[0] == (
        f"{start['job']} planned={start['planned']} done={start['done']} "
        f"to_pull={start['to_pull']}"
    )
    unit = events[1]
    assert unit["n"] == 1
    assert unit["received"] == {"contracts": 163, "bars": 2345}
    assert unit["written"] == {"option_contract": 163, "option_bar": 2345}
    assert unit["note"] is None
    assert f"{unit['n']}/{unit['to_pull']}" in lines[1]
    assert unit["args"] in lines[1]
    end = events[2]
    assert end["ok"] == 1
    assert lines[2].startswith(
        f"{end['job']} end ok={end['ok']} empty={end['empty']} error={end['error']}"
    )


def test_gitignore_lists_progress_jsonl() -> None:
    text = Path(__file__).resolve().parents[1].joinpath(".gitignore").read_text(
        encoding="utf-8"
    )
    assert "data/progress.jsonl" in text.splitlines()
