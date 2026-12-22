"""Walk-forward session splits. Training ends PURGE_SESSIONS before each test block."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from research.features import FORWARD_SESSIONS

MIN_SESSIONS = 240
FIRST_TRAIN_END = 165
FIRST_TEST_START = 171
PURGE_SESSIONS = FIRST_TEST_START - FIRST_TRAIN_END
TEST_BLOCK = 35
MIN_LAST_BLOCK_ANCHORS = 3


class TooFewSessions(Exception):
    def __init__(self, n_sessions: int) -> None:
        self.n_sessions = n_sessions
        super().__init__(
            f"stop: session calendar has {n_sessions} sessions, fewer than {MIN_SESSIONS}"
        )


@dataclass(frozen=True)
class Fold:
    fold_id: int
    train_start: int
    train_end: int
    test_start: int
    test_end: int


def is_anchor(session: int) -> bool:
    return session % FORWARD_SESSIONS == 1


def anchor_count(start: int, end: int) -> int:
    return sum(1 for session in range(start, end + 1) if is_anchor(session))


def make_folds(n_sessions: int) -> list[Fold]:
    if n_sessions < MIN_SESSIONS:
        raise TooFewSessions(n_sessions)
    if PURGE_SESSIONS != 6 or FIRST_TRAIN_END + FORWARD_SESSIONS >= FIRST_TEST_START:
        raise RuntimeError("fold constants do not match the forward-label purge")
    folds: list[Fold] = []
    test_start = FIRST_TEST_START
    while test_start <= n_sessions:
        test_end = min(test_start + TEST_BLOCK - 1, n_sessions)
        short = test_end < test_start + TEST_BLOCK - 1
        if short and anchor_count(test_start, test_end) < MIN_LAST_BLOCK_ANCHORS:
            break
        train_end = test_start - PURGE_SESSIONS
        # Last training close used by r5 is still before the first test session.
        if train_end + FORWARD_SESSIONS >= test_start:
            raise RuntimeError("purge is shorter than the forward label")
        folds.append(Fold(len(folds) + 1, 1, train_end, test_start, test_end))
        if short:
            break
        test_start = test_end + 1
    return folds


def slice_rows(rows: pd.DataFrame, start: int, end: int, anchors_only: bool) -> pd.DataFrame:
    chosen = rows[(rows["session"] >= start) & (rows["session"] <= end)]
    if anchors_only:
        chosen = chosen[chosen["anchor"]]
    return chosen.sort_values(["date", "ticker"], kind="mergesort")
