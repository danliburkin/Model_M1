# Stage 0 protocol

Date: 2026-11-16

Git commit: bfecebb42fa6863139e495492712e55229071c43

The sections below are the rules fixed before the run.

## Definitions (all logs natural)

- Global calendar: the sorted distinct dates in `stock_daily` before `HOLDOUT_START` on which at least half of the tickers have a row. Every ticker is reindexed on it; a missing close is NaN.
- `d[t] = ln(close[t] / close[t-1])`
- `rv_n[t]` = sample standard deviation (ddof=1) of `d[t-n+1 .. t]`, for n = 5, 20, 60
- `r5[t] = ln(close[t+5] / close[t])` (five sessions, close to close)
- `z[t] = |r5[t]| / (rv_20[t] * sqrt(5))`
- Usable row (ticker, t): every close it needs (`t-60 .. t` and `t+5`) is present and every `rv_n[t]` is above zero. Dropped rows are counted by reason.
- Universe: every ticker except QQQ with at least 120 usable rows.
- Session calendar: the dates of the global calendar on which at least one row is usable, numbered 1, 2, 3, ...
- Anchor dates: sessions 1, 6, 11, ... Anchor rows: usable rows on anchor dates. They form non-overlapping five-session windows aligned across tickers.

Labels (1 = big move):

| Name | Rule |
|---|---|
| `abs10` | `abs(close[t+5] / close[t] - 1) > 0.10`. No fitted threshold |
| `q70`, `q90`, `q95` | `z[t] > k`, with `k` the 0.70, 0.90 or 0.95 quantile of `z` over the fold's training rows. One `k` for all tickers |

Features: `ln(rv_5[t])`, `ln(rv_20[t])`, `ln(rv_60[t])`.

## Splits (walk-forward, expanding, purged in sessions)

- Fold 1 trains on sessions 1..165 and tests on sessions 171..205. Each next fold tests on the next 35 sessions and trains on every session up to 6 before its first test session.
- Training uses all usable rows of the training sessions. Testing uses anchor rows only.
- A last block with fewer than 3 anchor dates is dropped. If the session calendar has fewer than 240 sessions: stop and report the count.

## Models (fitted per fold and per label)

- B0: predicted probability = the label's base rate in the fold's training rows.
- B1: `StandardScaler` then `LogisticRegression(C=1.0, max_iter=1000)` on the three features.

## Scores (per label, test anchor rows pooled over folds)

- Test rows, positives, base rate, number of anchor dates.
- AUC of B1 with a 95% interval: bootstrap over anchor dates (resample dates with replacement, keep all tickers of a date together, 1,000 resamples, seed 0, percentiles 2.5 and 97.5; skip one-class resamples and count them).
- Brier score of B1 and of B0.
- Hit rate among the top 5% of B1 scores, against the base rate.
- Dependence: `p` = base rate; `p_w` = share of positives on anchor date w; `n` = mean tickers per anchor date; `deff = n * var(p_w) / (p * (1 - p))` with population variance over dates; `rho = (deff - 1) / (n - 1)`; effective observations = test rows / `deff`; effective events = `p` * effective observations.
- Concentration: share of all positives that fall on the 5 anchor dates with the most positives.

## Rules fixed before the run

- R1: all tests pass.
- R2: for `abs10`, the lower bound of B1's AUC interval is above 0.50. If not, treat the pipeline as broken: stop, do not tune, report.
- R3: for `q70`, `q90`, `q95`: report only. Volatility is already divided out of `z`, so an AUC near 0.50 is a valid result.
- R4: a label with fewer than 400 effective events is marked "cannot be tested on this table".
- One run. No change to features, model settings, splits or thresholds after results are seen. A rerun after a bug fix is a new ledger line that states the reason.
