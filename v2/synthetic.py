"""Price two known smiles and read ATM30, SKEW30 and TERM back.

No noise must land within 0.001. A noisy price is the model price times
a factor drawn uniformly from 1−ε to 1+ε. Each block restarts the seed at 0.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

from v2 import config, surface, synthetic_chain, synthetic_report

_FEATURES = ("atm30", "skew30", "term")


def true_features(coeff: tuple[float, float, float]) -> dict[str, float]:
    """Features the smile formula implies, before any price or fit."""
    level, slope, curve = coeff
    k = config.SKEW_Z * level * math.sqrt(config.DAYS_30 / config.YEAR_DAYS)
    put = level + slope * (-k) + curve * k * k
    call = level + slope * k + curve * k * k
    return {
        "atm30": level,
        "skew30": put - call,
        "term": config.SYNTHETIC_TERM,
        "atm60": level + config.SYNTHETIC_TERM,
    }


def recover(coeff: tuple[float, float, float], noise: float, rng) -> dict:
    """One chain through the smile fit and the feature read."""
    fits = []
    for days in (config.DAYS_30, config.DAYS_60):
        t_years = days / config.YEAR_DAYS
        fitted = surface.fit_points(synthetic_chain.points(coeff, days, noise, rng), t_years)
        if fitted["status"] is None:
            fits.append(_fit(fitted, days, t_years))
    return surface.features_for_day(fits)


def clean_rows() -> list[dict]:
    """Both smiles with no price noise."""
    rows = []
    for name, coeff in _smiles():
        got = recover(coeff, 0.0, None)
        truth = true_features(coeff)
        rows.append({
            "smile": name,
            "got": got,
            "truth": truth,
            "max_error": _max_abs(got, truth),
        })
    return rows


def study(draws: int) -> list[dict]:
    """Error rows. The generator starts again at seed 0 for every block."""
    rows = []
    for noise in config.SYNTHETIC_NOISE:
        for name, coeff in _smiles():
            rng = np.random.default_rng(config.SYNTHETIC_SEED)
            errors, failed = _draw_errors(coeff, noise, draws, rng)
            for feature in _FEATURES:
                rows.append({
                    "noise": noise,
                    "draws": draws,
                    "smile": name,
                    "feature": feature,
                    "failed": failed[feature],
                    "summary": _summarise(errors[feature]),
                })
    return rows


def write_report(path: Path, draws: int) -> str:
    """Write the report. Raise when the no-noise chain misses the tolerance."""
    clean = clean_rows()
    _require_clean(clean)
    text = synthetic_report.render(clean, study(draws))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def _smiles() -> tuple[tuple[str, tuple[float, float, float]], ...]:
    return (("mild", config.MILD_SMILE), ("steep", config.STEEP_SMILE))


def _draw_errors(coeff, noise: float, draws: int, rng) -> tuple[dict, dict]:
    truth = true_features(coeff)
    errors = {name: [] for name in _FEATURES}
    failed = {name: 0 for name in _FEATURES}
    for _ in range(draws):
        got = recover(coeff, noise, rng)
        for name in _FEATURES:
            if got[name] is None:
                failed[name] += 1
            else:
                errors[name].append(got[name] - truth[name])
    return errors, failed


def _summarise(errors: list[float]) -> dict:
    if not errors:
        empty = [None] * len(config.SYNTHETIC_PERCENTILES)
        return {"n": 0, "mean": None, "std": None, "pct": empty}
    values = np.asarray(errors, dtype=float)
    spread = 0.0 if len(errors) == 1 else float(values.std(ddof=1))
    pct = np.percentile(values, config.SYNTHETIC_PERCENTILES)
    return {
        "n": len(errors),
        "mean": float(values.mean()),
        "std": spread,
        "pct": [float(item) for item in pct],
    }


def _require_clean(clean: list[dict]) -> None:
    for row in clean:
        if row["max_error"] > config.SYNTHETIC_TOLERANCE:
            raise RuntimeError(
                f"{row['smile']} error {row['max_error']} exceeds {config.SYNTHETIC_TOLERANCE}"
            )


def _max_abs(got: dict, truth: dict) -> float:
    worst = 0.0
    for name in _FEATURES:
        if got[name] is None:
            return math.inf
        worst = max(worst, abs(got[name] - truth[name]))
    return worst


def _fit(fitted: dict, days: int, t_years: float) -> dict:
    return {
        "days": days,
        "t_years": t_years,
        "a": fitted["a"],
        "b": fitted["b"],
        "c": fitted["c"],
        "k_min": fitted["k_min"],
        "k_max": fitted["k_max"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the synthetic recovery report.")
    parser.parse_args()
    path = config.CHECKS_DIR / "synthetic.md"
    write_report(path, config.SYNTHETIC_DRAWS)
    print(path)


if __name__ == "__main__":
    main()
