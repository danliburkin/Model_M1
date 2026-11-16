# Stage 0 report

Run (UTC): 2026-11-16T03:29:58Z
Git commit: 31165d21e36bc6d3d4bb8c464df3139841c8c52d

Aggregates only. No row-level prices or predictions.

## 1. Data

Tickers used (100): AAPL, ABNB, ADBE, ADI, ADP, ADSK, AEP, ALNY, AMAT, AMD, AMGN, AMZN, APP, ARM, ASML, AVGO, AXON, BKNG, BKR, CCEP, CDNS, CEG, CHTR, CMCSA, COST, CPRT, CRWD, CSCO, CSX, CTAS, CTSH, DASH, DDOG, DXCM, EXC, FANG, FAST, FER, FTNT, GEHC, GILD, GOOG, GOOGL, HON, IDXX, INSM, INTC, INTU, ISRG, KDP, KHC, KLAC, LIN, LITE, LRCX, MAR, MCHP, MDLZ, MELI, META, MNST, MPWR, MRVL, MSFT, MSTR, MU, NFLX, NVDA, NXPI, ODFL, ORLY, PANW, PAYX, PCAR, PDD, PEP, PLTR, PYPL, QCOM, REGN, ROP, ROST, SBUX, SHOP, SNDK, SNPS, STX, TMUS, TRI, TSLA, TTWO, TXN, VRSK, VRTX, WBD, WDAY, WDC, WMT, XEL, ZS.

Tickers dropped: QQQ (excluded).

Sessions: 342 (2024-12-10 to 2026-04-23). Global calendar: 407 dates.
Date range loaded: 2024-09-16 to 2026-04-30.
Usable rows: 34097.
Rows dropped by reason: incomplete_lookback 6000, incomplete_forward 500, missing_close 103, nonpositive_close 0, nonpositive_rv 0.
A dropped row is one ticker on one global-calendar date that is not usable. incomplete_lookback: t-60 is before the calendar. incomplete_forward: t+5 is after the loaded calendar. missing_close: a required close is absent. nonpositive_close: a required close is not positive. nonpositive_rv: a realized-vol window is not strictly positive.
Tickers with gaps (0): none.
A gap is a missing close on the global calendar between that ticker's first and last loaded close.
Holdout rows not loaded: 13501.

## 2. Labels

`abs10` has no fitted k. A five-session simple return is large when its absolute value is above 0.10.
Positives in all usable rows: 2822.
Positives in anchor rows: 587.
Positives per ticker on all usable rows (min, median, max): 0, 18.5, 123.

Positives per calendar quarter, all usable rows, abs10:

| Quarter | Positives |
|---|---:|
| 2024Q4 | 55 |
| 2025Q1 | 578 |
| 2025Q2 | 537 |
| 2025Q3 | 375 |
| 2025Q4 | 452 |
| 2026Q1 | 592 |
| 2026Q2 | 233 |

Positives per calendar quarter, anchor rows, abs10:

| Quarter | Positives |
|---|---:|
| 2024Q4 | 9 |
| 2025Q1 | 99 |
| 2025Q2 | 160 |
| 2025Q3 | 72 |
| 2025Q4 | 101 |
| 2026Q1 | 114 |
| 2026Q2 | 32 |

Quantile labels use one k per fold, fit on that fold's training rows. Training windows overlap, so those labels are not a single tag on every usable row.

| Fold | Train sessions | Test sessions | Train dates | Test dates | k q70 | k q90 | k q95 |
|---:|---|---|---|---|---:|---:|---:|
| 1 | 1..165 | 171..205 | 2024-12-10 to 2025-08-08 | 2025-08-18 to 2025-10-06 | 1.021710 | 1.822552 | 2.403047 |
| 2 | 1..200 | 206..240 | 2024-12-10 to 2025-09-29 | 2025-10-07 to 2025-11-24 | 0.996693 | 1.802422 | 2.374796 |
| 3 | 1..235 | 241..275 | 2024-12-10 to 2025-11-17 | 2025-11-25 to 2026-01-15 | 1.003723 | 1.815826 | 2.388571 |
| 4 | 1..270 | 276..310 | 2024-12-10 to 2026-01-08 | 2026-01-16 to 2026-03-09 | 1.003723 | 1.824102 | 2.374796 |
| 5 | 1..305 | 311..342 | 2024-12-10 to 2026-03-02 | 2026-03-10 to 2026-04-23 | 1.022818 | 1.863513 | 2.427560 |

| Fold | Train rows | Test rows | abs10 base rate | q70 base rate | q90 base rate | q95 base rate |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 16397 | 700 | 0.0807 | 0.3000 | 0.1000 | 0.0500 |
| 2 | 19897 | 700 | 0.0773 | 0.3000 | 0.1000 | 0.0500 |
| 3 | 23397 | 700 | 0.0767 | 0.3000 | 0.1000 | 0.0500 |
| 4 | 26897 | 700 | 0.0756 | 0.3000 | 0.1000 | 0.0500 |
| 5 | 30397 | 700 | 0.0806 | 0.3000 | 0.1000 | 0.0500 |

Pooled test anchor rows:

| Label | Test positives | Per ticker min | Median | Max |
|---|---:|---:|---:|---:|
| abs10 | 285 | 0 | 2.0 | 20 |
| q70 | 1031 | 6 | 10.0 | 15 |
| q90 | 375 | 1 | 4.0 | 7 |
| q95 | 168 | 0 | 2.0 | 4 |

Positives per calendar quarter, pooled test anchor rows:

abs10:

| Quarter | Positives |
|---|---:|
| 2025Q3 | 38 |
| 2025Q4 | 101 |
| 2026Q1 | 114 |
| 2026Q2 | 32 |

q70:

| Quarter | Positives |
|---|---:|
| 2025Q3 | 168 |
| 2025Q4 | 358 |
| 2026Q1 | 417 |
| 2026Q2 | 88 |

q90:

| Quarter | Positives |
|---|---:|
| 2025Q3 | 65 |
| 2025Q4 | 126 |
| 2026Q1 | 158 |
| 2026Q2 | 26 |

q95:

| Quarter | Positives |
|---|---:|
| 2025Q3 | 26 |
| 2025Q4 | 56 |
| 2026Q1 | 72 |
| 2026Q2 | 14 |


## 3. Dependence

p is the pooled test base rate. var(p_w) is the population variance across anchor dates.

| Label | n | deff | rho | Effective observations | Effective events | Concentration |
|---|---:|---:|---:|---:|---:|---:|
| abs10 | 100.00 | 2.583 | 0.0160 | 1354.9 | 110.32 | 0.2737 |
| q70 | 100.00 | 4.574 | 0.0361 | 765.2 | 225.40 | 0.2250 |
| q90 | 100.00 | 4.471 | 0.0351 | 782.7 | 83.87 | 0.3093 |
| q95 | 100.00 | 3.061 | 0.0208 | 1143.3 | 54.88 | 0.3333 |

## 4. Baseline

AUC interval is the 2.5 and 97.5 percentiles of date-block bootstrap resamples. The top 5% is every pooled test score at or above the 95th percentile.

| Label | AUC | Low | High | Skipped resamples | Brier B1 | Brier B0 | Top 5% hit rate | Base rate | Top 5% rows |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| abs10 | 0.7720 | 0.7373 | 0.8069 | 0 | 0.0676 | 0.0749 | 0.3314 | 0.0814 | 175 |
| q70 | 0.5998 | 0.5689 | 0.6293 | 0 | 0.2027 | 0.2078 | 0.4057 | 0.2946 | 175 |
| q90 | 0.6533 | 0.6116 | 0.6934 | 0 | 0.0932 | 0.0957 | 0.2229 | 0.1071 | 175 |
| q95 | 0.6694 | 0.6130 | 0.7189 | 0 | 0.0450 | 0.0457 | 0.1029 | 0.0480 | 175 |

## 5. Rules

R1: pass. pytest tests/test_research_*.py exit 0. 7 passed in 24.79s
R2: pass. abs10 AUC lower bound is 0.7373. The rule requires that bound to be above 0.50.
R3: report only. Volatility is already divided out of z, so an AUC near 0.50 is a valid result.
R3 q70: AUC 0.5998 [0.5689, 0.6293].
R3 q90: AUC 0.6533 [0.6116, 0.6934].
R3 q95: AUC 0.6694 [0.6130, 0.7189].
R4 abs10: effective events 110.32. cannot be tested on this table.
R4 q70: effective events 225.40. cannot be tested on this table.
R4 q90: effective events 83.87. cannot be tested on this table.
R4 q95: effective events 54.88. cannot be tested on this table.

## 6. What this stage cannot show

Pooled test anchor dates: 35.
Effective events by label: abs10 110.32, q70 225.40, q90 83.87, q95 54.88.
The table is too small to confirm a weak effect. Those two quantities are the limit of what this stage can show. A label with fewer than 400 effective events cannot be tested on this table.

## 7. Deviations

None of the definitions, splits, models, or thresholds were changed.
Where the spec names an operation but not a library method, the ledger constants record the reading: numpy's linear quantile, population variance with divisor n, and the top 5% as scores at or above the pooled 95th percentile.
