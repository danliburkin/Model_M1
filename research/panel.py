"""Load the pre-holdout stock table and mark usable rows and anchors."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from research.features import (
    FORWARD_SESSIONS,
    RV_WINDOWS,
    forward_log_return,
    log_returns,
    realized_vol,
    standardized_move,
)
from research.labels import abs10_label
from research.splits import is_anchor

HOLDOUT_START = "2026-05-01"
LOAD_SQL = """
SELECT date, ticker, close
FROM stock_daily
WHERE date < '2026-05-01'
"""
HOLDOUT_COUNT_SQL = """
SELECT COUNT(*)
FROM stock_daily
WHERE date >= '2026-05-01'
"""
MIN_USABLE_ROWS = 120
EXCLUDED_TICKER = "QQQ"
CALENDAR_FRACTION = 0.5
REASON_NAMES = {
    1: "incomplete_lookback",
    2: "incomplete_forward",
    3: "missing_close",
    4: "nonpositive_close",
    5: "nonpositive_rv",
}


class DataError(Exception):
    """The stock table is missing, locked, or not usable."""


@dataclass
class Study:
    first_date: pd.Timestamp
    last_date: pd.Timestamp
    n_calendar: int
    n_sessions: int
    tickers_used: tuple[str, ...]
    tickers_dropped: tuple[tuple[str, str], ...]
    gaps: tuple[str, ...]
    drop_reasons: dict[str, int]
    usable_before_universe: int
    usable_rows_excluded_by_universe: int
    rows: pd.DataFrame
    session_dates: pd.DataFrame


def load_prices(path: str | Path = Path("data/db.duckdb")) -> tuple[pd.DataFrame, int]:
    db_path = Path(path)
    if not db_path.is_file():
        raise DataError(f"stop: {db_path} is missing")
    if HOLDOUT_START not in LOAD_SQL or HOLDOUT_START not in HOLDOUT_COUNT_SQL:
        raise RuntimeError("holdout predicate drifted from HOLDOUT_START")
    try:
        connection = duckdb.connect(str(db_path), read_only=True)
    except duckdb.IOException as exc:
        raise DataError(f"stop: {db_path} is locked or unreadable: {exc}") from exc
    try:
        tables = {row[0] for row in connection.execute("SHOW TABLES").fetchall()}
        if "stock_daily" not in tables:
            raise DataError(f"stop: {db_path} has no stock_daily")
        prices = connection.execute(LOAD_SQL).fetchdf()
        # Count only: no holdout date or price is fetched.
        holdout_rows = int(connection.execute(HOLDOUT_COUNT_SQL).fetchone()[0])
    finally:
        connection.close()
    prices = prices.loc[:, ["date", "ticker", "close"]].copy()
    prices["date"] = pd.to_datetime(prices["date"]).dt.normalize()
    prices["ticker"] = prices["ticker"].astype(str)
    prices["close"] = prices["close"].astype(float)
    if (prices["date"] >= pd.Timestamp(HOLDOUT_START)).any():
        raise DataError("stop: a holdout price entered memory")
    return prices.sort_values(["date", "ticker"], kind="mergesort").reset_index(drop=True), holdout_rows


def global_calendar(prices: pd.DataFrame) -> pd.DatetimeIndex:
    counts = prices.groupby("date", sort=True)["ticker"].nunique()
    n_tickers = prices["ticker"].nunique()
    kept = counts[counts >= n_tickers * CALENDAR_FRACTION].index
    return pd.DatetimeIndex(pd.to_datetime(kept)).sort_values()


def _stamp(reason: np.ndarray, mask: np.ndarray, code: int) -> None:
    reason[(reason == 0) & mask] = code


def _reason_grid(frame: pd.DataFrame) -> tuple[np.ndarray, dict[str, pd.DataFrame]]:
    n_dates = len(frame)
    position = np.arange(n_dates)
    returns = log_returns(frame)
    vols = {window: realized_vol(returns, window) for window in RV_WINDOWS}
    forward = forward_log_return(frame)
    z = standardized_move(forward, vols[20])
    lookback = max(RV_WINDOWS)
    window_complete = frame.rolling(lookback + 1, min_periods=lookback + 1).count().eq(lookback + 1)
    forward_close = frame.shift(-FORWARD_SESSIONS)
    window_positive = frame.rolling(lookback + 1, min_periods=lookback + 1).min().gt(0)
    rv_positive = vols[5].gt(0) & vols[20].gt(0) & vols[60].gt(0)
    finite = np.isfinite(forward.to_numpy()) & np.isfinite(z.to_numpy())
    reason = np.zeros(frame.shape, dtype=np.int8)
    _stamp(reason, np.broadcast_to((position < lookback)[:, None], frame.shape).copy(), 1)
    _stamp(reason, np.broadcast_to((position + FORWARD_SESSIONS >= n_dates)[:, None], frame.shape).copy(), 2)
    _stamp(reason, ~(window_complete.to_numpy() & forward_close.notna().to_numpy()), 3)
    _stamp(reason, ~(window_positive.to_numpy() & forward_close.gt(0).to_numpy()), 4)
    _stamp(reason, ~(rv_positive.to_numpy() & finite), 5)
    parts = {
        "forward": forward,
        "z": z,
        "rv_5": vols[5],
        "rv_20": vols[20],
        "rv_60": vols[60],
        "close_fwd": forward_close,
    }
    return reason, parts


def _usable_rows(frame: pd.DataFrame, reason: np.ndarray, parts: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows_idx, cols_idx = np.nonzero(reason == 0)
    columns = np.asarray(frame.columns)
    rv5 = parts["rv_5"].to_numpy()[rows_idx, cols_idx]
    rv20 = parts["rv_20"].to_numpy()[rows_idx, cols_idx]
    rv60 = parts["rv_60"].to_numpy()[rows_idx, cols_idx]
    close = frame.to_numpy()[rows_idx, cols_idx]
    close_fwd = parts["close_fwd"].to_numpy()[rows_idx, cols_idx]
    built = pd.DataFrame(
        {
            "date": frame.index.to_numpy()[rows_idx],
            "ticker": columns[cols_idx],
            "close": close,
            "close_fwd": close_fwd,
            "r5": parts["forward"].to_numpy()[rows_idx, cols_idx],
            "rv_5": rv5,
            "rv_20": rv20,
            "rv_60": rv60,
            "z": parts["z"].to_numpy()[rows_idx, cols_idx],
            "ln_rv_5": np.log(rv5),
            "ln_rv_20": np.log(rv20),
            "ln_rv_60": np.log(rv60),
        }
    )
    built["date"] = pd.to_datetime(built["date"])
    built["abs10"] = abs10_label(built["close"].to_numpy(), built["close_fwd"].to_numpy())
    return built


def _assign_sessions(rows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if rows.empty:
        empty = rows.copy()
        empty["session"] = pd.Series(dtype=int)
        empty["anchor"] = pd.Series(dtype=bool)
        return empty, pd.DataFrame(columns=["session", "date"])
    ordered = rows.sort_values(["date", "ticker"], kind="mergesort").reset_index(drop=True)
    ordered["session"] = ordered["date"].rank(method="dense").astype(int)
    ordered["anchor"] = ordered["session"].map(is_anchor)
    session_dates = (
        ordered.loc[:, ["session", "date"]].drop_duplicates().sort_values("session").reset_index(drop=True)
    )
    return ordered, session_dates


def _gaps(wide: pd.DataFrame, tickers: list[str]) -> tuple[str, ...]:
    found: list[str] = []
    for ticker in tickers:
        series = wide[ticker]
        present = series.dropna()
        if present.empty:
            continue
        span = series.loc[present.index[0] : present.index[-1]]
        if bool(span.isna().any()):
            found.append(ticker)
    return tuple(found)


def build_study(prices: pd.DataFrame) -> Study:
    calendar = global_calendar(prices)
    wide = (
        prices.pivot(index="date", columns="ticker", values="close")
        .sort_index()
        .reindex(calendar)
    )
    non_qqq = [column for column in wide.columns if column != EXCLUDED_TICKER]
    if not non_qqq:
        raise DataError("stop: no ticker other than QQQ is in the loaded table")
    frame = wide.loc[:, non_qqq]
    reason, parts = _reason_grid(frame)
    drop_reasons = {
        name: int((reason == code).sum()) for code, name in REASON_NAMES.items()
    }
    usable_before = int((reason == 0).sum())
    expected = len(calendar) * len(non_qqq)
    if sum(drop_reasons.values()) + usable_before != expected:
        raise RuntimeError("usable-row census does not cover the calendar")
    usable = _usable_rows(frame, reason, parts)
    per_ticker = usable.groupby("ticker").size() if not usable.empty else pd.Series(dtype=int)
    keep = sorted(ticker for ticker in non_qqq if int(per_ticker.get(ticker, 0)) >= MIN_USABLE_ROWS)
    dropped: list[tuple[str, str]] = []
    if EXCLUDED_TICKER in wide.columns:
        dropped.append((EXCLUDED_TICKER, "excluded"))
    for ticker in non_qqq:
        if ticker not in keep:
            dropped.append((ticker, "fewer than 120 usable rows"))
    kept = usable[usable["ticker"].isin(keep)].copy()
    excluded_usable = usable_before - len(kept)
    rows, session_dates = _assign_sessions(kept)
    return Study(
        first_date=pd.Timestamp(prices["date"].min()),
        last_date=pd.Timestamp(prices["date"].max()),
        n_calendar=len(calendar),
        n_sessions=int(rows["session"].max()) if len(rows) else 0,
        tickers_used=tuple(keep),
        tickers_dropped=tuple(sorted(dropped)),
        gaps=_gaps(wide, keep),
        drop_reasons=drop_reasons,
        usable_before_universe=usable_before,
        usable_rows_excluded_by_universe=int(excluded_usable),
        rows=rows,
        session_dates=session_dates,
    )
