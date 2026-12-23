"""Count constants match the protocol."""

from datetime import date

from v3 import config


def test_holdout_and_gate():
    assert config.HOLDOUT == date(2026, 5, 1)
    assert config.COUNT_GATE == 15000
    assert config.MATCH_DAYS == 75
    assert config.QUARTER_MIN == 266
