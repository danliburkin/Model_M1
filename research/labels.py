"""Label rules. Quantile thresholds are fit on the rows passed in."""

from __future__ import annotations

import numpy as np

ABS_THRESHOLD = 0.10
QUANTILES = {"q70": 0.70, "q90": 0.90, "q95": 0.95}
LABELS = ("abs10", "q70", "q90", "q95")


def abs10_label(close: np.ndarray, close_forward: np.ndarray) -> np.ndarray:
    return (np.abs(close_forward / close - 1.0) > ABS_THRESHOLD).astype(int)


def quantile_k(z: np.ndarray, q: float) -> float:
    if not np.isfinite(z).all():
        raise RuntimeError("non-finite z in rows used to fit k")
    return float(np.quantile(z, q, method="linear"))


def above_k(z: np.ndarray, k: float) -> np.ndarray:
    return (z > k).astype(int)
