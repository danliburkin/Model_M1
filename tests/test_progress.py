"""Progress lines are flushed counts, with no response values."""

from datetime import datetime
from pathlib import Path

from v2 import progress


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
