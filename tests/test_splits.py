"""B§10.7: the purge and the H-S1 gap are counted in sessions."""

from pathlib import Path

from research.features import FORWARD_SESSIONS
from research.splits import PURGE_SESSIONS, make_folds
from v2 import config

ROOT = Path(__file__).resolve().parents[1]


def test_purge_is_at_least_the_forward_label() -> None:
    assert PURGE_SESSIONS >= FORWARD_SESSIONS


def test_hs1_uses_a_six_session_gap_for_the_five_session_label() -> None:
    assert config.HS1_HORIZON == 5
    assert config.HS1_FOLD_GAP == 6
    assert config.HS1_HORIZON == FORWARD_SESSIONS
    assert PURGE_SESSIONS == config.HS1_FOLD_GAP
    for fold in make_folds(342):
        assert fold.test_start - fold.train_end == config.HS1_FOLD_GAP
        assert fold.train_end + config.HS1_HORIZON < fold.test_start


def test_splits_uses_forward_sessions() -> None:
    text = (ROOT / "research" / "splits.py").read_text(encoding="utf-8")
    assert "FORWARD_SESSIONS" in text
    assert "+ 5" not in text
    assert "% 5" not in text


def test_no_purged_kfold_in_v2_or_research() -> None:
    found = []
    for folder in (ROOT / "v2", ROOT / "research"):
        for path in sorted(folder.rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            if "PurgedKFold" in text or "src.model" in text or "src/model.py" in text:
                found.append(str(path.relative_to(ROOT)))
    assert found == []
