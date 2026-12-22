"""Keep progress events out of data/ while tests run."""

import pytest

from v2 import config


@pytest.fixture(autouse=True)
def progress_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROGRESS_PATH", tmp_path / "progress.jsonl")
