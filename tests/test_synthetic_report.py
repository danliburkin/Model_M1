"""The recovery report names both smiles and both noise levels."""

from v2 import config, synthetic_report


def _clean(smile: str, skew: float) -> dict:
    values = {"atm30": 0.30, "skew30": skew, "term": 0.01}
    return {"smile": smile, "got": values, "truth": dict(values), "max_error": 0.0}


def _row(noise: float, smile: str, feature: str, failed: int) -> dict:
    return {
        "noise": noise,
        "draws": 4,
        "smile": smile,
        "feature": feature,
        "failed": failed,
        "summary": {
            "n": 4 - failed,
            "mean": 0.001,
            "std": 0.0002,
            "pct": [0.0, 0.0005, 0.001, 0.0015, 0.002],
        },
    }


def test_report_lists_both_smiles_and_both_noise_levels() -> None:
    clean = [_clean("mild", 0.01), _clean("steep", 0.03)]
    rows = []
    for noise in config.SYNTHETIC_NOISE:
        for smile in ("mild", "steep"):
            for feature in ("atm30", "skew30", "term"):
                rows.append(_row(noise, smile, feature, 0))
    text = synthetic_report.render(clean, rows)
    assert text.startswith("# Synthetic recovery\n")
    assert "Mild:" in text
    assert "Steep:" in text
    assert "seed 0" in text
    assert "## No noise" in text
    assert "Pass:" in text
    assert "## Price noise 2.5%" in text
    assert "## Price noise 5%" in text
    assert "4 draws." in text
    assert "| mild | ATM30 | 4 | 0 |" in text
    assert "| steep | TERM | 4 | 0 |" in text
    assert text.endswith("\n")


def test_tiny_negative_error_prints_as_zero() -> None:
    clean = [_clean("mild", 0.01), _clean("steep", 0.03)]
    clean[0]["got"] = dict(clean[0]["truth"])
    clean[0]["got"]["term"] = 0.01 - 1e-10
    text = synthetic_report.render(clean, [])
    assert "| TERM | 0.010000 | 0.010000 | 0.000000 |" in text


def test_a_missing_feature_leaves_the_error_cells_blank() -> None:
    clean = [_clean("mild", 0.01), _clean("steep", 0.03)]
    clean[0]["got"] = {"atm30": None, "skew30": None, "term": None}
    clean[0]["max_error"] = float("inf")
    rows = [_row(config.SYNTHETIC_NOISE[0], "mild", "atm30", 4)]
    rows[0]["summary"] = {"n": 0, "mean": None, "std": None, "pct": [None] * 5}
    text = synthetic_report.render(clean, rows)
    assert "Fail:" in text
    assert "| ATM30 | 0.300000 |  |  |" in text
    assert "| mild | ATM30 | 0 | 4 |" in text
