"""Synthetic checks for the Stage 0 definitions. No market data."""

from __future__ import annotations

import inspect

import duckdb
import numpy as np
import pandas as pd
import pytest

from research.features import forward_log_return, log_returns, realized_vol
from research.labels import abs10_label, quantile_k
from research.panel import HOLDOUT_COUNT_SQL, LOAD_SQL, build_study, load_prices
from research.scores import brier_score, dependence, fit_label_model
from research.splits import Fold, TooFewSessions, make_folds, slice_rows
from research.run_stage0 import data_summary, measure, render_report

LABELS = ("abs10", "q70", "q90", "q95")


def _series(values: list[float]) -> pd.DataFrame:
    return pd.DataFrame({"A": values})


def synthetic_prices(n_dates: int = 320, n_tickers: int = 6, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-02", periods=n_dates)
    shocks = rng.normal(0.0, 0.02, size=(n_dates, n_tickers + 1))
    closes = 50.0 * np.exp(np.cumsum(shocks, axis=0))
    # Training-window jumps so abs10 has both classes. Test sessions start later.
    for index in (80, 100, 120, 140, 160, 180, 200, 220):
        closes[index, :] *= 1.30
    names = [f"T{i}" for i in range(n_tickers)] + ["QQQ"]
    wide = pd.DataFrame(closes, index=dates, columns=names)
    long = wide.stack().rename("close").reset_index()
    long.columns = ["date", "ticker", "close"]
    return long


def test_r5_and_rv_depend_only_on_their_windows() -> None:
    closes = _series([float(value) for value in range(1, 40)])
    r5 = forward_log_return(closes, 5)
    t = 10
    original = float(r5.iloc[t, 0])
    shifted = closes.copy()
    shifted.iloc[:t, 0] *= 3
    shifted.iloc[t + 1 : t + 5, 0] *= 3
    shifted.iloc[t + 6 :, 0] *= 3
    assert float(forward_log_return(shifted, 5).iloc[t, 0]) == pytest.approx(original)
    moved = closes.copy()
    moved.iloc[t + 5, 0] *= 1.5
    assert float(forward_log_return(moved, 5).iloc[t, 0]) != pytest.approx(original)

    rng = np.random.default_rng(1)
    path = _series(list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 40)))))
    rv = realized_vol(log_returns(path), 5)
    t = 20
    original_rv = float(rv.iloc[t, 0])
    outside = path.copy()
    outside.iloc[: t - 5, 0] *= 1.7
    outside.iloc[t + 1 :, 0] *= 1.7
    assert float(realized_vol(log_returns(outside), 5).iloc[t, 0]) == pytest.approx(original_rv)
    inside = outside.copy()
    inside.iloc[t - 5, 0] *= 1.3
    assert float(realized_vol(log_returns(inside), 5).iloc[t, 0]) != pytest.approx(original_rv)

    assert int(abs10_label(np.array([100.0]), np.array([109.0]))[0]) == 0
    assert int(abs10_label(np.array([100.0]), np.array([112.0]))[0]) == 1
    z = np.array([1.0, 2.0, 3.0])
    assert quantile_k(z, 0.5) == pytest.approx(2.0)


def test_future_prices_do_not_change_features_thresholds_or_coefficients() -> None:
    prices = synthetic_prices()
    before = build_study(prices)
    row = before.rows.iloc[0]
    later = prices.copy()
    later.loc[later["date"] > row["date"], "close"] *= 1.5
    after = build_study(later)
    key = ["date", "ticker"]
    columns = ["ln_rv_5", "ln_rv_20", "ln_rv_60"]
    left = before.rows.set_index(key).loc[(row["date"], row["ticker"]), columns].to_numpy()
    right = after.rows.set_index(key).loc[(row["date"], row["ticker"]), columns].to_numpy()
    assert np.array_equal(left, right)

    touched = prices.copy()
    touched.loc[(touched["date"] == row["date"]) & (touched["ticker"] == row["ticker"]), "close"] *= 1.2
    changed = build_study(touched)
    other = changed.rows.set_index(key).loc[(row["date"], row["ticker"]), columns].to_numpy()
    assert not np.array_equal(left, other)

    fold = Fold(1, 1, 165, 171, 205)
    test_dates = set(
        before.rows.loc[
            (before.rows["session"] >= fold.test_start) & (before.rows["session"] <= fold.test_end),
            "date",
        ]
    )
    perturbed = prices.copy()
    perturbed.loc[perturbed["date"].isin(test_dates), "close"] *= 1.5
    rebuilt = build_study(perturbed)
    assert session_date(before, fold.train_end) == session_date(rebuilt, fold.train_end)
    for label in LABELS:
        original_fit = fit_label_model(training_rows(before, fold), label, fold.fold_id)
        rebuilt_fit = fit_label_model(training_rows(rebuilt, fold), label, fold.fold_id)
        if label == "abs10":
            assert original_fit.k is None and rebuilt_fit.k is None
        else:
            assert original_fit.k == pytest.approx(rebuilt_fit.k)
        assert original_fit.coefficients == pytest.approx(rebuilt_fit.coefficients)
        assert original_fit.intercept == pytest.approx(rebuilt_fit.intercept)


def test_loader_returns_no_holdout_rows(tmp_path) -> None:
    path = tmp_path / "toy.duckdb"
    connection = duckdb.connect(str(path))
    connection.execute("CREATE TABLE stock_daily (date DATE, ticker VARCHAR, close DOUBLE)")
    connection.execute(
        """
        INSERT INTO stock_daily VALUES
            (DATE '2026-04-30', 'AAPL', 10.0),
            (DATE '2026-05-01', 'AAPL', -12345.0),
            (DATE '2026-05-02', 'MSFT', -12345.0)
        """
    )
    connection.close()
    prices, holdout_rows = load_prices(path)
    assert holdout_rows == 2
    assert list(prices.columns) == ["date", "ticker", "close"]
    assert len(prices) == 1
    assert prices["date"].max() < pd.Timestamp("2026-05-01")
    assert -12345.0 not in set(prices["close"])
    assert "date < '2026-05-01'" in LOAD_SQL
    assert "COUNT(*)" in HOLDOUT_COUNT_SQL
    assert "close" not in HOLDOUT_COUNT_SQL.lower()
    assert "read_only=True" in inspect.getsource(load_prices)


def test_every_fold_purges_five_sessions() -> None:
    with pytest.raises(TooFewSessions) as raised:
        make_folds(239)
    assert raised.value.n_sessions == 239
    folds = make_folds(342)
    assert folds[0] == Fold(1, 1, 165, 171, 205)
    assert folds[1] == Fold(2, 1, 200, 206, 240)
    for fold in folds:
        assert fold.train_end + 5 < fold.test_start
    short = make_folds(312)
    assert short[-1].test_end == 310
    assert all(fold.test_start != 311 for fold in short)
    kept = make_folds(321)
    assert kept[-1] == Fold(kept[-1].fold_id, 1, 305, 311, 321)


def test_anchor_rows_of_one_ticker_are_five_sessions_apart() -> None:
    study = build_study(synthetic_prices())
    assert "QQQ" not in study.tickers_used
    assert ("QQQ", "excluded") in study.tickers_dropped
    assert study.n_sessions >= 240
    ticker = study.tickers_used[0]
    sessions = sorted(study.rows.loc[study.rows["ticker"] == ticker, "session"])
    anchors = [session for session in sessions if session % 5 == 1]
    assert anchors
    assert all(right - left >= 5 for left, right in zip(anchors, anchors[1:]))
    accounted = sum(study.drop_reasons.values()) + study.usable_before_universe
    n_candidates = study.n_calendar * len(study.tickers_used)
    # QQQ is not a candidate row. usable_before counts every non-QQQ ticker.
    n_non_qqq = len(study.tickers_used) + sum(
        1 for _ticker, reason in study.tickers_dropped if reason != "excluded"
    )
    assert accounted == study.n_calendar * n_non_qqq
    assert n_candidates <= accounted


def test_design_effect_on_independent_and_identical_labels() -> None:
    n_tickers = 8
    n_dates = 40
    dates = np.repeat(np.arange(n_dates), n_tickers)
    by_date = np.array([0, 1] * (n_dates // 2))
    identical = np.repeat(by_date, n_tickers)
    same = dependence(identical, dates)
    assert same["deff"] == pytest.approx(n_tickers)
    assert same["rho"] == pytest.approx(1.0)

    rng = np.random.default_rng(0)
    n_tickers = 12
    n_dates = 500
    dates = np.repeat(np.arange(n_dates), n_tickers)
    independent = (rng.random(n_dates * n_tickers) < 0.35).astype(int)
    scattered = dependence(independent, dates)
    assert scattered["deff"] == pytest.approx(1.0, abs=0.3)

    labels = np.array([0, 0, 1, 1], dtype=float)
    probabilities = np.array([0.5, 0.5, 0.5, 0.5])
    assert brier_score(labels, probabilities) == pytest.approx(0.25)


def training_rows(study, fold: Fold) -> pd.DataFrame:
    return slice_rows(study.rows, fold.train_start, fold.train_end, anchors_only=False)


def session_date(study, session: int) -> pd.Timestamp:
    match = study.session_dates.loc[study.session_dates["session"] == session, "date"]
    return pd.Timestamp(match.iloc[0])


def test_synthetic_measure_runs() -> None:
    study = build_study(synthetic_prices())
    measured = measure(study)
    assert measured["scores"]["abs10"]["auc"] is not None
    assert measured["folds"][0]["train_sessions"] == [1, 165]
    record = {
        "utc": "2026-11-16T00:00:00Z",
        "git_commit": "abc",
        "data_summary": data_summary(study, 3),
        "scores": measured["scores"],
        "folds": measured["folds"],
        "census": measured["census"],
        "rules": {
            "R1": {"passed": True, "exit_code": 0, "summary": "ok"},
            "R2": {"passed": True, "auc_low": 0.6},
        },
    }
    text = render_report(record)
    assert "Holdout rows not loaded: 3" in text
    assert "R2: pass" in text
