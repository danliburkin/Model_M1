"""One Stage 0 run: write the report and append one ledger line."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from research.features import FEATURE_COLUMNS, FORWARD_SESSIONS, RV_WINDOWS
from research.labels import ABS_THRESHOLD, LABELS, QUANTILES
from research.panel import (
    CALENDAR_FRACTION,
    EXCLUDED_TICKER,
    HOLDOUT_START,
    MIN_USABLE_ROWS,
    DataError,
    Study,
    build_study,
    load_prices,
)
from research.scores import (
    BOOTSTRAP_PERCENTILES,
    BOOTSTRAP_REPLICATES,
    BOOTSTRAP_SEED,
    LOGISTIC_C,
    LOGISTIC_MAX_ITER,
    MIN_EFFECTIVE_EVENTS,
    POPULATION_DDOF,
    TOP_QUANTILE,
    SingleClass,
    apply_label,
    fit_label_model,
    predict_probability,
    score_pooled,
)
from research.splits import (
    FIRST_TEST_START,
    FIRST_TRAIN_END,
    MIN_LAST_BLOCK_ANCHORS,
    MIN_SESSIONS,
    PURGE_SESSIONS,
    TEST_BLOCK,
    Fold,
    TooFewSessions,
    make_folds,
    slice_rows,
)

REPORT_PATH = Path("docs/stage0_report.md")
LEDGER_PATH = Path("research/ledger.jsonl")


def constants() -> dict[str, object]:
    return {
        "HOLDOUT_START": HOLDOUT_START,
        "rv_windows": list(RV_WINDOWS),
        "forward_sessions": FORWARD_SESSIONS,
        "min_usable_rows": MIN_USABLE_ROWS,
        "excluded_ticker": EXCLUDED_TICKER,
        "calendar_min_ticker_fraction": CALENDAR_FRACTION,
        "abs_threshold": ABS_THRESHOLD,
        "quantiles": dict(QUANTILES),
        "quantile_method": "linear",
        "label_comparison": "strictly_greater",
        "min_sessions": MIN_SESSIONS,
        "first_train_end": FIRST_TRAIN_END,
        "first_test_start": FIRST_TEST_START,
        "purge_sessions": PURGE_SESSIONS,
        "test_block": TEST_BLOCK,
        "min_last_block_anchors": MIN_LAST_BLOCK_ANCHORS,
        "anchor_rule": "session % 5 == 1",
        "logistic_C": LOGISTIC_C,
        "logistic_max_iter": LOGISTIC_MAX_ITER,
        "scaler": "StandardScaler",
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_percentiles": list(BOOTSTRAP_PERCENTILES),
        "top_score_quantile": TOP_QUANTILE,
        "top_rule": "score >= pooled quantile",
        "population_variance_ddof": POPULATION_DDOF,
        "min_effective_events": MIN_EFFECTIVE_EVENTS,
    }


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def session_day(study: Study, session: int) -> str:
    match = study.session_dates.loc[study.session_dates["session"] == session, "date"]
    return pd.Timestamp(match.iloc[0]).strftime("%Y-%m-%d")


def ticker_span(tickers: np.ndarray, labels: np.ndarray, universe: tuple[str, ...]) -> dict[str, float]:
    counts = pd.DataFrame({"ticker": tickers, "y": labels}).groupby("ticker")["y"].sum()
    counts = counts.reindex(list(universe), fill_value=0)
    return {
        "min": float(counts.min()),
        "median": float(np.median(counts.to_numpy())),
        "max": float(counts.max()),
    }


def quarter_counts(dates: np.ndarray, labels: np.ndarray) -> dict[str, int]:
    quarter = pd.Series(pd.to_datetime(dates)).dt.to_period("Q").astype(str)
    grouped = pd.DataFrame({"quarter": quarter, "y": labels}).groupby("quarter")["y"].sum()
    return {str(key): int(value) for key, value in grouped.items()}


def measure(study: Study) -> dict[str, object]:
    folds = make_folds(study.n_sessions)
    bags: dict[str, dict[str, list[np.ndarray]]] = {
        label: {"y": [], "b1": [], "b0": [], "date": [], "ticker": []} for label in LABELS
    }
    fold_records: list[dict[str, object]] = []
    for fold in folds:
        fold_records.append(_fit_fold(study, fold, bags))
    scores = {
        label: score_pooled(
            np.concatenate(bags[label]["y"]),
            np.concatenate(bags[label]["b1"]),
            np.concatenate(bags[label]["b0"]),
            np.concatenate(bags[label]["date"]),
        )
        for label in LABELS
    }
    census = _census(study, bags)
    return {"folds": fold_records, "scores": scores, "census": census}


def _fit_fold(
    study: Study, fold: Fold, bags: dict[str, dict[str, list[np.ndarray]]]
) -> dict[str, object]:
    train = slice_rows(study.rows, fold.train_start, fold.train_end, anchors_only=False)
    test = slice_rows(study.rows, fold.test_start, fold.test_end, anchors_only=True)
    k_values: dict[str, float | None] = {}
    train_positives: dict[str, int] = {}
    test_positives: dict[str, int] = {}
    train_base_rate: dict[str, float] = {}
    features = test.loc[:, FEATURE_COLUMNS].to_numpy()
    for label in LABELS:
        fitted = fit_label_model(train, label, fold.fold_id)
        y_train = apply_label(train, label, fitted.k)
        y_test = apply_label(test, label, fitted.k)
        b1 = predict_probability(fitted.scaler, fitted.model, features)
        b0 = np.full(len(test), fitted.base_rate)
        k_values[label] = fitted.k
        train_positives[label] = int(y_train.sum())
        test_positives[label] = int(y_test.sum())
        train_base_rate[label] = fitted.base_rate
        bags[label]["y"].append(y_test)
        bags[label]["b1"].append(b1)
        bags[label]["b0"].append(b0)
        bags[label]["date"].append(test["date"].to_numpy())
        bags[label]["ticker"].append(test["ticker"].to_numpy())
    return {
        "fold": fold.fold_id,
        "train_sessions": [fold.train_start, fold.train_end],
        "test_sessions": [fold.test_start, fold.test_end],
        "train_start_date": session_day(study, fold.train_start),
        "train_end_date": session_day(study, fold.train_end),
        "test_start_date": session_day(study, fold.test_start),
        "test_end_date": session_day(study, fold.test_end),
        "k": k_values,
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "train_positives": train_positives,
        "test_positives": test_positives,
        "train_base_rate": train_base_rate,
    }


def _census(study: Study, bags: dict[str, dict[str, list[np.ndarray]]]) -> dict[str, object]:
    usable = study.rows
    anchors = usable[usable["anchor"]]
    census: dict[str, object] = {
        "abs10_usable_positives": int(usable["abs10"].sum()),
        "abs10_anchor_positives": int(anchors["abs10"].sum()),
        "abs10_ticker_usable": ticker_span(
            usable["ticker"].to_numpy(), usable["abs10"].to_numpy(), study.tickers_used
        ),
        "abs10_quarter_usable": quarter_counts(usable["date"].to_numpy(), usable["abs10"].to_numpy()),
        "abs10_quarter_anchor": quarter_counts(anchors["date"].to_numpy(), anchors["abs10"].to_numpy()),
        "test": {},
    }
    test_census: dict[str, object] = {}
    for label in LABELS:
        tickers = np.concatenate(bags[label]["ticker"])
        labels = np.concatenate(bags[label]["y"])
        dates = np.concatenate(bags[label]["date"])
        test_census[label] = {
            "positives": int(labels.sum()),
            "ticker": ticker_span(tickers, labels, study.tickers_used),
            "quarter": quarter_counts(dates, labels),
        }
    census["test"] = test_census
    return census


def rule_r1() -> dict[str, object]:
    files = sorted(str(path) for path in Path("tests").glob("test_research_*.py"))
    if not files:
        return {"passed": False, "exit_code": 1, "summary": "no research tests found"}
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *files],
        capture_output=True,
        text=True,
    )
    lines = (result.stdout + "\n" + result.stderr).strip().splitlines()
    summary = lines[-1] if lines else ""
    return {"passed": result.returncode == 0, "exit_code": result.returncode, "summary": summary}


def data_summary(study: Study, holdout_rows: int) -> dict[str, object]:
    return {
        "tickers_used": list(study.tickers_used),
        "tickers_dropped": [
            {"ticker": ticker, "reason": reason} for ticker, reason in study.tickers_dropped
        ],
        "first_date_loaded": pd.Timestamp(study.first_date).strftime("%Y-%m-%d"),
        "last_date_loaded": pd.Timestamp(study.last_date).strftime("%Y-%m-%d"),
        "global_calendar_dates": study.n_calendar,
        "sessions": study.n_sessions,
        "session_first_date": session_day(study, 1) if study.n_sessions else None,
        "session_last_date": session_day(study, study.n_sessions) if study.n_sessions else None,
        "usable_rows": int(len(study.rows)),
        "usable_rows_excluded_by_universe": study.usable_rows_excluded_by_universe,
        "rows_dropped_by_reason": study.drop_reasons,
        "tickers_with_gaps": list(study.gaps),
        "holdout_rows_not_loaded": holdout_rows,
    }


def jsonable(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if np.isfinite(number) else None
    if isinstance(value, (pd.Timestamp, datetime)):
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    return str(value)


def append_ledger(record: dict[str, object]) -> None:
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(jsonable(record), separators=(",", ":"), sort_keys=True)
    with LEDGER_PATH.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def write_report(text: str) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(text, encoding="utf-8")


def _fmt(value: object, digits: int = 4) -> str:
    if value is None:
        return "undefined"
    if isinstance(value, (float, np.floating)) and not np.isfinite(float(value)):
        return "undefined"
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return f"{float(value):.{digits}f}"
    return str(value)


def _names(items: list[str] | tuple[str, ...]) -> str:
    return ", ".join(items) if items else "none"


def render_report(record: dict[str, object]) -> str:
    summary = record["data_summary"]
    scores = record["scores"]
    folds = record["folds"]
    census = record["census"]
    rules = record["rules"]
    assert isinstance(summary, dict)
    assert isinstance(scores, dict)
    assert isinstance(folds, list)
    assert isinstance(census, dict)
    assert isinstance(rules, dict)
    lines = [
        "# Stage 0 report",
        "",
        f"Run (UTC): {record['utc']}",
        f"Git commit: {record['git_commit']}",
        "",
        "Aggregates only. No row-level prices or predictions.",
        "",
        "## 1. Data",
        "",
        f"Tickers used ({len(summary['tickers_used'])}): {_names(summary['tickers_used'])}.",
        "",
        "Tickers dropped: "
        + (
            "; ".join(f"{item['ticker']} ({item['reason']})" for item in summary["tickers_dropped"])
            or "none"
        )
        + ".",
        "",
        f"Sessions: {summary['sessions']} "
        f"({summary['session_first_date']} to {summary['session_last_date']}). "
        f"Global calendar: {summary['global_calendar_dates']} dates.",
        f"Date range loaded: {summary['first_date_loaded']} to {summary['last_date_loaded']}.",
        f"Usable rows: {summary['usable_rows']}.",
        "Rows dropped by reason: "
        + ", ".join(f"{key} {value}" for key, value in summary["rows_dropped_by_reason"].items())
        + ".",
        "A dropped row is one ticker on one global-calendar date that is not usable. "
        "incomplete_lookback: t-60 is before the calendar. "
        "incomplete_forward: t+5 is after the loaded calendar. "
        "missing_close: a required close is absent. "
        "nonpositive_close: a required close is not positive. "
        "nonpositive_rv: a realized-vol window is not strictly positive.",
        f"Tickers with gaps ({len(summary['tickers_with_gaps'])}): {_names(summary['tickers_with_gaps'])}.",
        "A gap is a missing close on the global calendar between that ticker's first and last loaded close.",
        f"Holdout rows not loaded: {summary['holdout_rows_not_loaded']}.",
        "",
        "## 2. Labels",
        "",
        "`abs10` has no fitted k. A five-session simple return is large when its absolute value is above 0.10.",
        f"Positives in all usable rows: {census['abs10_usable_positives']}.",
        f"Positives in anchor rows: {census['abs10_anchor_positives']}.",
        "Positives per ticker on all usable rows (min, median, max): "
        f"{_fmt(census['abs10_ticker_usable']['min'], 0)}, "
        f"{_fmt(census['abs10_ticker_usable']['median'], 1)}, "
        f"{_fmt(census['abs10_ticker_usable']['max'], 0)}.",
        "",
        "Positives per calendar quarter, all usable rows, abs10:",
        "",
        _quarter_table(census["abs10_quarter_usable"]),
        "",
        "Positives per calendar quarter, anchor rows, abs10:",
        "",
        _quarter_table(census["abs10_quarter_anchor"]),
        "",
        "Quantile labels use one k per fold, fit on that fold's training rows. "
        "Training windows overlap, so those labels are not a single tag on every usable row.",
        "",
        _fold_table(folds),
        "",
        _base_rate_table(folds),
        "",
        "Pooled test anchor rows:",
        "",
    ]
    lines.extend(_test_census_lines(census["test"]))
    lines.extend(
        [
            "",
            "## 3. Dependence",
            "",
            "p is the pooled test base rate. var(p_w) is the population variance across anchor dates.",
            "",
            _dependence_table(scores),
            "",
            "## 4. Baseline",
            "",
            "AUC interval is the 2.5 and 97.5 percentiles of date-block bootstrap resamples. "
            "The top 5% is every pooled test score at or above the 95th percentile.",
            "",
            _baseline_table(scores),
            "",
            "## 5. Rules",
            "",
            f"R1: {'pass' if rules['R1']['passed'] else 'fail'}. "
            f"pytest tests/test_research_*.py exit {rules['R1']['exit_code']}. {rules['R1']['summary']}",
            f"R2: {'pass' if rules['R2']['passed'] else 'fail'}. "
            f"abs10 AUC lower bound is {_fmt(rules['R2']['auc_low'])}. "
            "The rule requires that bound to be above 0.50.",
        ]
    )
    if not rules["R2"]["passed"]:
        lines.append(
            "R2 failed. The pipeline is treated as broken. No feature, model setting, split, or threshold was changed."
        )
    lines.append(
        "R3: report only. Volatility is already divided out of z, so an AUC near 0.50 is a valid result."
    )
    for label in ("q70", "q90", "q95"):
        score = scores[label]
        lines.append(
            f"R3 {label}: AUC {_fmt(score['auc'])} "
            f"[{_fmt(score['auc_low'])}, {_fmt(score['auc_high'])}]."
        )
    for label in LABELS:
        score = scores[label]
        lines.append(
            f"R4 {label}: effective events {_fmt(score['effective_events'], 2)}. {score['r4']}."
        )
    anchor_dates = scores["abs10"]["anchor_dates"]
    lines.extend(
        [
            "",
            "## 6. What this stage cannot show",
            "",
            f"Pooled test anchor dates: {anchor_dates}.",
            "Effective events by label: "
            + ", ".join(f"{label} {_fmt(scores[label]['effective_events'], 2)}" for label in LABELS)
            + ".",
            "The table is too small to confirm a weak effect. "
            "Those two quantities are the limit of what this stage can show. "
            "A label with fewer than 400 effective events cannot be tested on this table.",
            "",
            "## 7. Deviations",
            "",
            "None of the definitions, splits, models, or thresholds were changed.",
            "Where the spec names an operation but not a library method, the ledger constants record the reading: "
            "numpy's linear quantile, population variance with divisor n, and the top 5% as scores at or above "
            "the pooled 95th percentile.",
            "",
        ]
    )
    return "\n".join(lines)


def _quarter_table(counts: dict[str, int]) -> str:
    lines = ["| Quarter | Positives |", "|---|---:|"]
    for quarter, count in counts.items():
        lines.append(f"| {quarter} | {count} |")
    return "\n".join(lines)


def _fold_table(folds: list[dict[str, object]]) -> str:
    lines = [
        "| Fold | Train sessions | Test sessions | Train dates | Test dates | k q70 | k q90 | k q95 |",
        "|---:|---|---|---|---|---:|---:|---:|",
    ]
    for fold in folds:
        k = fold["k"]
        assert isinstance(k, dict)
        lines.append(
            "| {fold} | {train} | {test} | {train_dates} | {test_dates} | {q70} | {q90} | {q95} |".format(
                fold=fold["fold"],
                train=f"{fold['train_sessions'][0]}..{fold['train_sessions'][1]}",
                test=f"{fold['test_sessions'][0]}..{fold['test_sessions'][1]}",
                train_dates=f"{fold['train_start_date']} to {fold['train_end_date']}",
                test_dates=f"{fold['test_start_date']} to {fold['test_end_date']}",
                q70=_fmt(k["q70"], 6),
                q90=_fmt(k["q90"], 6),
                q95=_fmt(k["q95"], 6),
            )
        )
    return "\n".join(lines)


def _base_rate_table(folds: list[dict[str, object]]) -> str:
    lines = [
        "| Fold | Train rows | Test rows | abs10 base rate | q70 base rate | q90 base rate | q95 base rate |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for fold in folds:
        rate = fold["train_base_rate"]
        assert isinstance(rate, dict)
        lines.append(
            f"| {fold['fold']} | {fold['train_rows']} | {fold['test_rows']} | "
            f"{_fmt(rate['abs10'])} | {_fmt(rate['q70'])} | {_fmt(rate['q90'])} | {_fmt(rate['q95'])} |"
        )
    return "\n".join(lines)


def _test_census_lines(test_census: dict[str, dict[str, object]]) -> list[str]:
    lines = [
        "| Label | Test positives | Per ticker min | Median | Max |",
        "|---|---:|---:|---:|---:|",
    ]
    for label in LABELS:
        item = test_census[label]
        span = item["ticker"]
        assert isinstance(span, dict)
        lines.append(
            f"| {label} | {item['positives']} | {_fmt(span['min'], 0)} | "
            f"{_fmt(span['median'], 1)} | {_fmt(span['max'], 0)} |"
        )
    lines.extend(["", "Positives per calendar quarter, pooled test anchor rows:", ""])
    for label in LABELS:
        lines.append(f"{label}:")
        lines.append("")
        lines.append(_quarter_table(test_census[label]["quarter"]))
        lines.append("")
    return lines


def _dependence_table(scores: dict[str, dict[str, object]]) -> str:
    lines = [
        "| Label | n | deff | rho | Effective observations | Effective events | Concentration |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for label in LABELS:
        score = scores[label]
        lines.append(
            f"| {label} | {_fmt(score['n'], 2)} | {_fmt(score['deff'], 3)} | {_fmt(score['rho'], 4)} | "
            f"{_fmt(score['effective_observations'], 1)} | {_fmt(score['effective_events'], 2)} | "
            f"{_fmt(score['concentration'])} |"
        )
    return "\n".join(lines)


def _baseline_table(scores: dict[str, dict[str, object]]) -> str:
    lines = [
        "| Label | AUC | Low | High | Skipped resamples | Brier B1 | Brier B0 | Top 5% hit rate | Base rate | Top 5% rows |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label in LABELS:
        score = scores[label]
        lines.append(
            f"| {label} | {_fmt(score['auc'])} | {_fmt(score['auc_low'])} | {_fmt(score['auc_high'])} | "
            f"{score['bootstrap_skipped']} | {_fmt(score['brier_b1'])} | {_fmt(score['brier_b0'])} | "
            f"{_fmt(score['top5_hit_rate'])} | {_fmt(score['base_rate'])} | {score['top5_rows']} |"
        )
    return "\n".join(lines)


def _record(
    commit: str,
    summary: dict[str, object],
    measured: dict[str, object] | None,
    rules: dict[str, object],
    note: str | None = None,
) -> dict[str, object]:
    record: dict[str, object] = {
        "utc": utc_now(),
        "git_commit": commit,
        "stage": "stage0",
        "constants": constants(),
        "data_summary": summary,
        "folds": [] if measured is None else measured["folds"],
        "scores": {} if measured is None else measured["scores"],
        "census": {} if measured is None else measured["census"],
        "rules": rules,
    }
    if note:
        record["note"] = note
    return record


def main() -> None:
    commit = git_commit()
    try:
        prices, holdout_rows = load_prices()
        if prices.empty:
            raise DataError("stop: stock_daily has no rows before the holdout")
        study = build_study(prices)
    except DataError as exc:
        print(exc)
        raise SystemExit(1) from exc
    summary = data_summary(study, holdout_rows)
    try:
        measured = measure(study)
    except TooFewSessions as exc:
        record = _record(commit, summary, None, {}, note=str(exc))
        text = (
            "# Stage 0 report\n\n"
            f"{exc}\n\nScoring did not run.\n"
        )
        write_report(text)
        append_ledger(record)
        print(exc)
        raise SystemExit(1) from exc
    except SingleClass as exc:
        record = _record(commit, summary, None, {}, note=str(exc))
        text = f"# Stage 0 report\n\n{exc}\n\nScoring did not finish. No settings were changed.\n"
        write_report(text)
        append_ledger(record)
        print(exc)
        raise SystemExit(1) from exc
    r1 = rule_r1()
    low = measured["scores"]["abs10"]["auc_low"]  # type: ignore[index]
    r2_passed = low is not None and float(low) > 0.50
    rules = {
        "R1": r1,
        "R2": {"passed": r2_passed, "auc_low": low},
        "R3": "report_only",
        "R4": {label: measured["scores"][label]["r4"] for label in LABELS},  # type: ignore[index]
    }
    record = _record(commit, summary, measured, rules)
    write_report(render_report(record))
    append_ledger(record)
    print(f"wrote {REPORT_PATH} and appended {LEDGER_PATH}")
    if not r2_passed:
        print(
            f"R2 failed: abs10 AUC lower bound {low} is not above 0.50. "
            "The pipeline is treated as broken. No tuning was done."
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
