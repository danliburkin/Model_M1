"""Fold fits and pooled scores. Scaler and logistic regression see training rows only."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from research.features import FEATURE_COLUMNS
from research.labels import LABELS, QUANTILES, above_k, abs10_label, quantile_k

LOGISTIC_C = 1.0
LOGISTIC_MAX_ITER = 1000
BOOTSTRAP_REPLICATES = 1000
BOOTSTRAP_SEED = 0
BOOTSTRAP_PERCENTILES = (2.5, 97.5)
TOP_QUANTILE = 0.95
MIN_EFFECTIVE_EVENTS = 400
POPULATION_DDOF = 0


class SingleClass(Exception):
    def __init__(self, label: str, fold_id: int) -> None:
        self.label = label
        self.fold_id = fold_id
        super().__init__(f"stop: {label} has one class in fold {fold_id} training rows")


@dataclass(frozen=True)
class FittedModel:
    k: float | None
    intercept: float
    coefficients: tuple[float, float, float]
    base_rate: float
    scaler: StandardScaler
    model: LogisticRegression


def training_label(train: pd.DataFrame, label: str) -> tuple[np.ndarray, float | None]:
    if label == "abs10":
        y = abs10_label(train["close"].to_numpy(), train["close_fwd"].to_numpy())
        return y, None
    k = quantile_k(train["z"].to_numpy(), QUANTILES[label])
    return above_k(train["z"].to_numpy(), k), k


def apply_label(frame: pd.DataFrame, label: str, k: float | None) -> np.ndarray:
    if label == "abs10":
        return abs10_label(frame["close"].to_numpy(), frame["close_fwd"].to_numpy())
    if k is None:
        raise RuntimeError(f"{label} is missing k")
    return above_k(frame["z"].to_numpy(), k)


def fit_logistic(
    features: np.ndarray, labels: np.ndarray
) -> tuple[StandardScaler, LogisticRegression]:
    scaler = StandardScaler()
    model = LogisticRegression(C=LOGISTIC_C, max_iter=LOGISTIC_MAX_ITER)
    model.fit(scaler.fit_transform(features), labels)
    return scaler, model


def predict_probability(
    scaler: StandardScaler, model: LogisticRegression, features: np.ndarray
) -> np.ndarray:
    proba = model.predict_proba(scaler.transform(features))
    column = list(model.classes_).index(1)
    return proba[:, column]


def fit_label_model(train: pd.DataFrame, label: str, fold_id: int) -> FittedModel:
    y, k = training_label(train, label)
    if np.unique(y).size < 2:
        raise SingleClass(label, fold_id)
    scaler, model = fit_logistic(train.loc[:, FEATURE_COLUMNS].to_numpy(), y)
    coef = tuple(float(value) for value in model.coef_.ravel())
    if len(coef) != 3:
        raise RuntimeError("logistic regression did not return three coefficients")
    return FittedModel(k, float(model.intercept_[0]), coef, float(y.mean()), scaler, model)


def brier_score(labels: np.ndarray, probabilities: np.ndarray) -> float:
    return float(np.mean((probabilities - labels) ** 2))


def bootstrap_auc(
    labels: np.ndarray, scores: np.ndarray, dates: np.ndarray
) -> tuple[float | None, float | None, float | None, int]:
    """Resample anchor dates as blocks so same-day dependence stays inside each draw."""
    if np.unique(labels).size < 2:
        return None, None, None, 0
    point = float(roc_auc_score(labels, scores))
    unique, inverse = np.unique(dates, return_inverse=True)
    groups = [np.flatnonzero(inverse == i) for i in range(len(unique))]
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    aucs: list[float] = []
    skipped = 0
    n_dates = len(groups)
    for _ in range(BOOTSTRAP_REPLICATES):
        draw = rng.choice(n_dates, size=n_dates, replace=True)
        idx = np.concatenate([groups[i] for i in draw])
        drawn = labels[idx]
        if drawn.min() == drawn.max():
            skipped += 1
            continue
        aucs.append(float(roc_auc_score(drawn, scores[idx])))
    if not aucs:
        return point, None, None, skipped
    low, high = np.percentile(np.asarray(aucs), list(BOOTSTRAP_PERCENTILES), method="linear")
    return point, float(low), float(high), skipped


def top_hit_rate(labels: np.ndarray, scores: np.ndarray) -> tuple[float | None, int]:
    """Top 5% means every score at or above the pooled 95th percentile."""
    if len(scores) == 0:
        return None, 0
    cutoff = float(np.quantile(scores, TOP_QUANTILE, method="linear"))
    chosen = scores >= cutoff
    count = int(chosen.sum())
    if count == 0:
        return None, 0
    return float(labels[chosen].mean()), count


def dependence(labels: np.ndarray, dates: np.ndarray) -> dict[str, float | None]:
    """Population variance of p_w, divisor equal to the number of dates."""
    frame = pd.DataFrame({"y": labels, "date": dates})
    by_date = frame.groupby("date", sort=True)["y"]
    p_w = by_date.mean()
    n = float(by_date.size().mean())
    p = float(frame["y"].mean())
    variance = float(np.var(p_w.to_numpy(), ddof=POPULATION_DDOF))
    denom = p * (1.0 - p)
    deff = None if denom == 0.0 else n * variance / denom
    rho = None if deff is None or n == 1.0 else (deff - 1.0) / (n - 1.0)
    if deff is None or deff == 0.0:
        effective_obs = None
        effective_events = None
    else:
        effective_obs = len(frame) / deff
        effective_events = p * effective_obs
    return {
        "p": p,
        "n": n,
        "deff": deff,
        "rho": rho,
        "effective_observations": effective_obs,
        "effective_events": effective_events,
    }


def concentration(labels: np.ndarray, dates: np.ndarray) -> float | None:
    frame = pd.DataFrame({"y": labels, "date": dates})
    totals = frame.groupby("date", sort=True)["y"].sum()
    positives = float(totals.sum())
    if positives == 0.0:
        return None
    return float(totals.nlargest(5).sum() / positives)


def score_pooled(
    labels: np.ndarray, b1: np.ndarray, b0: np.ndarray, dates: np.ndarray
) -> dict[str, float | int | str | None]:
    auc, low, high, skipped = bootstrap_auc(labels, b1, dates)
    hit, hit_n = top_hit_rate(labels, b1)
    dep = dependence(labels, dates)
    events = dep["effective_events"]
    marked = events is None or float(events) < MIN_EFFECTIVE_EVENTS
    return {
        "test_rows": int(len(labels)),
        "positives": int(labels.sum()),
        "base_rate": float(labels.mean()) if len(labels) else None,
        "anchor_dates": int(pd.unique(dates).size),
        "auc": auc,
        "auc_low": low,
        "auc_high": high,
        "bootstrap_skipped": skipped,
        "brier_b1": brier_score(labels, b1),
        "brier_b0": brier_score(labels, b0),
        "top5_hit_rate": hit,
        "top5_rows": hit_n,
        "n": dep["n"],
        "deff": dep["deff"],
        "rho": dep["rho"],
        "effective_observations": dep["effective_observations"],
        "effective_events": events,
        "concentration": concentration(labels, dates),
        "r4": "cannot be tested on this table" if marked else "ok",
    }
