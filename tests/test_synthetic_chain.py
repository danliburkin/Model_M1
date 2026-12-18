"""A priced chain sits on the smile, and noise moves the inverted vol."""

import numpy as np
import pytest

from v2 import config, surface, synthetic_chain


def test_no_noise_chain_sits_on_the_smile() -> None:
    mild = _fit(config.MILD_SMILE, config.DAYS_30)
    assert mild["status"] is None
    assert mild["a"] == pytest.approx(config.MILD_SMILE[0], abs=1e-6)
    assert mild["b"] == pytest.approx(config.MILD_SMILE[1], abs=1e-6)
    assert mild["c"] == pytest.approx(config.MILD_SMILE[2], abs=1e-6)
    longer = _fit(config.MILD_SMILE, config.DAYS_60)
    assert longer["a"] == pytest.approx(config.MILD_SMILE[0] + config.SYNTHETIC_TERM, abs=1e-6)
    assert longer["b"] == pytest.approx(config.MILD_SMILE[1], abs=1e-6)
    steep = _fit(config.STEEP_SMILE, config.DAYS_30)
    assert steep["b"] == pytest.approx(config.STEEP_SMILE[1], abs=1e-6)


def test_noise_changes_the_inverted_vol() -> None:
    clean = synthetic_chain.points(config.MILD_SMILE, config.DAYS_30, 0.0, None)
    rng = np.random.default_rng(config.SYNTHETIC_SEED)
    noisy = synthetic_chain.points(config.MILD_SMILE, config.DAYS_30, 0.05, rng)
    assert len(noisy) == len(clean)
    assert len(clean) >= 4
    moved = [abs(left["iv"] - right["iv"]) for left, right in zip(clean, noisy)]
    assert max(moved) > 1e-4


def _fit(coeff, days: int) -> dict:
    t_years = days / config.YEAR_DAYS
    return surface.fit_points(synthetic_chain.points(coeff, days, 0.0, None), t_years)
