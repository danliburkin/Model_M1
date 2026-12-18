"""No-noise recovery of both smiles, and a short noisy report."""

import math

import pytest

from v2 import config, synthetic


def test_no_noise_recovers_both_smiles() -> None:
    for coeff in (config.MILD_SMILE, config.STEEP_SMILE):
        got = synthetic.recover(coeff, 0.0, None)
        truth = synthetic.true_features(coeff)
        assert got["status"] is None
        for name in ("atm30", "skew30", "term"):
            assert got[name] == pytest.approx(truth[name], abs=config.SYNTHETIC_TOLERANCE)


def test_true_features_follow_the_smile_formula() -> None:
    level, slope, curve = config.MILD_SMILE
    truth = synthetic.true_features(config.MILD_SMILE)
    t_years = config.DAYS_30 / config.YEAR_DAYS
    k = config.SKEW_Z * level * math.sqrt(t_years)
    put = level + slope * (-k) + curve * k * k
    call = level + slope * k + curve * k * k
    assert truth["atm30"] == level
    assert truth["atm60"] == level + config.SYNTHETIC_TERM
    assert truth["term"] == config.SYNTHETIC_TERM
    assert truth["skew30"] == pytest.approx(put - call)
    steep = synthetic.true_features(config.STEEP_SMILE)
    assert steep["atm30"] == config.STEEP_SMILE[0]
    assert steep["term"] == config.SYNTHETIC_TERM
    assert steep["skew30"] > truth["skew30"]


def test_write_report_keeps_features_under_both_noise_levels(tmp_path) -> None:
    path = tmp_path / "synthetic.md"
    draws = 5
    text = synthetic.write_report(path, draws)
    assert path.read_text(encoding="utf-8") == text
    assert "Pass:" in text
    assert "## Price noise 2.5%" in text
    assert "## Price noise 5%" in text
    assert f"{draws} draws." in text
    for smile in ("mild", "steep"):
        for feature in ("ATM30", "SKEW30", "TERM"):
            assert text.count(f"| {smile} | {feature} | {draws} | 0 |") == 2
