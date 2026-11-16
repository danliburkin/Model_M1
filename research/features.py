"""Realized volatility and the three log-vol features. No fitting."""

from __future__ import annotations

import numpy as np
import pandas as pd

RV_WINDOWS = (5, 20, 60)
FORWARD_SESSIONS = 5
FEATURE_COLUMNS = ("ln_rv_5", "ln_rv_20", "ln_rv_60")


def _same_frame(values: np.ndarray, template: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(values, index=template.index, columns=template.columns)


def log_returns(closes: pd.DataFrame) -> pd.DataFrame:
    ratio = closes / closes.shift(1)
    return _same_frame(np.log(ratio.to_numpy()), ratio)


def realized_vol(returns: pd.DataFrame, window: int) -> pd.DataFrame:
    return returns.rolling(window, min_periods=window).std(ddof=1)


def forward_log_return(
    closes: pd.DataFrame, horizon: int = FORWARD_SESSIONS
) -> pd.DataFrame:
    ratio = closes.shift(-horizon) / closes
    return _same_frame(np.log(ratio.to_numpy()), ratio)


def standardized_move(forward: pd.DataFrame, rv20: pd.DataFrame) -> pd.DataFrame:
    return _same_frame(
        np.abs(forward.to_numpy()) / (rv20.to_numpy() * np.sqrt(FORWARD_SESSIONS)),
        forward,
    )


def log_vol(rv: pd.DataFrame) -> pd.DataFrame:
    return _same_frame(np.log(rv.to_numpy()), rv)
