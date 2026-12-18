# Protocol v2 (draft)

Date: 2026-12-17. Status: **draft**. It becomes binding when committed to the repo as `docs/protocol_v2.md` on branch `v2`. Every ledger line records that commit (`git log -1 --format=%H -- docs/protocol_v2.md`).
Code base at drafting: `main` at `d960af4` (2026-12-16). v2 code is built on branch `v2` from `docs/v2/BUILD.md`.
Stage 0 (`docs/protocol_stage0.md`) and its ledger line stand unchanged.
Draft revised 2026-12-17 (evening, then late evening after an external review; before commit): see the change log at the end.

The rules below are fixed before any v2 data is pulled. Labels: [S] taken from a source named in the line; [M] a number or rule chosen here, without a source.

---

## 0. Scope, order, holdout

**Three studies, with separate data:**

| Study | Tests | Window | Data |
|---|---|---|---|
| S1 Surface | H-V, H-S1 | Option window: first Alpaca option session in 2024 through 2026-04-30 | Alpaca option bars and contract lists; consolidated stock bars |
| S2 Earnings reaction | E1, E3 | Events 2012-01-01 → 2026-04-30; prices from 2011-01-01 for estimation windows | Consolidated daily prices; SEC EDGAR filings and company facts |
| S3 Footprint | E2 | Option window | S1 features plus S2 events |

**Order of work:**
1. Commit this protocol.
2. Price-source checks (§2) and the membership spot-check (§1).
3. S1 pilot (§3).
4. Loaders.
5. Full pulls.
6. One run per study.

The S1 pilot does not need the 2012 prices, and S2 does not need the surface.

**Holdout.**
- No row dated 2026-05-01 or later enters any table used for fitting, scoring or inspection. Only row counts and last dates may be printed.
- Outcomes must end on or before 2026-04-30: H-V targets, H-S1 labels and event-window returns alike.
- Stage 0 disclosure [S: `claude/RESULT_STAGE0.md`]: on 2026-11-16 one aggregate touched holdout dates. It was the median of `realized_vol_20d` over all dates to 2026-11-10, printed as 0.3227. No holdout close, return, label or score was printed.

**Information timing.**
- Every input to a forecast for date t uses only data dated t or earlier: variance scales, trailing means, coverage status, scaler fits, earlier-event medians.
- Winsor cutoffs for SUE and SURGE use the pooled pre-holdout sample. E1 and E2 are explanatory regressions, not forecasts [M].

**Not tested under v2.**
- H-S2: direction from `SKEW30` and `TERM` on all days.
- Footprint tests on price residuals.
- Any coefficient-path rule.
- Any LLM component.

**Runs.** One run per study. A rerun after a bug fix is a new ledger line that states the reason. No change to features, models, windows, thresholds or samples after results are seen.

**Build-level choices.** `docs/v2/BUILD.md` §5 is committed with this protocol. Its choices bind like [M] rules and change only by amendment (§9).

---

## 1. Universe and membership

1. **Membership is point-in-time Nasdaq-100.** The source is the package `nasdaq-100-ticker-history` (repo `jmccarrell/n100tickers`), pinned at commit `4ce8525` (2026-11-20, MIT licence). Its stated coverage runs from 2003-01-01 to at least 2026-11-17, and it uses contemporaneous symbols [S: package README]. A (ticker, date) row is in the universe when the ticker is a member on that date.
2. **Spot-check before use.** Compare 15 membership changes, one per calendar year 2012–2026, against Nasdaq's own announcements [M]. The package's 2007–2014 entries were checked against Wikipedia, so errors would cluster by year. Any mismatch: stop and record it.
3. **Fallback.** Used only if the price source fails the delisted-name check in §2.
   - The S2 universe becomes the members on 2026-04-30.
   - Every S2 result then carries this sentence: "Estimated on firms that were Nasdaq-100 members on 2026-04-30 (survivor sample)."
4. **S1 and S3 universe:** members on each date that clear the coverage floor (§3). QQQ and SPY are references, not universe members.
5. **Symbol-to-CIK mapping.** A documented table maps each contemporaneous symbol to its SEC CIK, including renamed and delisted firms.
6. **Unbalanced panel.** The data are a panel of companies × sessions.
   - Companies enter and leave with membership and coverage. No rows are filled, and every statistic uses only rows that exist.
   - Each analysis states which variation it uses: between companies, within a company over time, or both.
   - Counts at the time of drafting, from the pinned membership file: 236 symbols over 2012-01-01 → 2026-04-30 (100–109 members on any day; 135 not members on 2026-04-30), and 120 symbols over 2024-02-01 → 2026-04-30 (101–102 on any day). Symbols are not companies: renames and share classes count separately.

---

## 2. Price-source rule

1. **Consolidated only.** Use only consolidated-tape daily prices. IEX-only bars are excluded: one exchange would distort announcement-day returns.
2. **Long sample (S2).** Tiingo's free end-of-day data advertises 30+ years and 500 symbols a month [S: project report D3, pricing page]. It qualifies only after the checks below.
3. **Option window (S1).** Spot and VWAP come from Alpaca stock bars on the consolidated feed, if the free plan accepts that feed for historical queries.
   - Alpaca's plan page confirms history "Since 2016" and a restriction on the latest 15 minutes. It does not confirm the feed parameter [S: Alpaca docs, read 2026-12-17].
   - If no consolidated VWAP source qualifies, S1 stops until an amendment is committed (§9).
4. **Checks, run on the laptop before any full pull.** Save each request and response to `docs/price_source_check.md`.
   1. AAPL, the 10 sessions ending 2026-04-30: the median ratio of the source's daily volume to the consolidated volume from a second, independent source lies within 0.7–1.3 [M]. Below 0.15 the source is a single-exchange feed and fails. Between 0.15 and 0.7, or above 1.3, it does not qualify until the gap is explained in the check file.
   2. One split, NVDA 10:1 effective 2024-06-10. The adjusted series is continuous across it, the raw series shows the jump, and the factor is 10.
   3. One delisted former member, CELG, returns history up to its last trading session in 2019. If it fails: the §1.3 fallback applies to S2.
5. **Split basis.**
   - Returns use closes adjusted for splits and dividends.
   - Per-share accounting values (EPS, revenue per share) are adjusted with the same split factors. As-filed EPS is never compared with prices on a different split basis.

---

## 3. Surface features (S1)

Construction: `docs/v2/BUILD.md` §4 (F9) and §5, which implement the method of `claude/HANDOVER_VOL_SURFACE.md`, revision 2 (project docs). The fixed numbers:

1. **Contract IV.**
   - Option session VWAP against the stock's consolidated session VWAP.
   - Out-of-the-money contracts only: puts with strike below the forward, calls above.
   - European Black–Scholes inversion.
   - r = 3-month Treasury bill from Treasury's own file; q = trailing 12-month dividends divided by spot.
   - Keep a contract-day only if it has at least 10 trades [M; the repo's `MIN_TRANSACTIONS_FOR_IV = 10` in `settings.py`] and VWAP ≥ $0.10 [M]. Report the contract-days removed by each filter.
   - `dividend_in_window` is set when an ex-dividend date falls before expiry. Those expiries are reported separately.
2. **Smile fit per expiry.**
   - IV = a + b·k + c·k², with k = ln(K/F), volume-weighted.
   - Fit only when there are at least 2 strikes on each side of F within |z| ≤ 1.5 [M], where z = k / (σ_ATM·√T).
   - Store dispersion as the volume-weighted RMSE of the residuals.
3. **Time interpolation.** Total variance σ²T, linear in T, between the two bracketing expiries. No extrapolation in strike or time.
4. **Features per (ticker, date):**
   - `ATM30`: IV at k = 0, 30 calendar days.
   - `SKEW30`: IV30 at z = −0.674 minus IV30 at z = +0.674 [M]. These are the 25-delta put and call to first order; the exact 25-delta points sit about σ√T/2 higher in z (0.04 for a 30-day option at 30% volatility).
   - `TERM`: ATM60 − ATM30.

   A feature is NULL, with a status, when its points are not inside both bracketing fits.
5. **Coverage floor.**
   - A (ticker, date) row is usable when all three features are non-NULL.
   - A (ticker, date) row enters the S1 tests when the ticker was usable on at least 60% of the previous 60 sessions [M]. The rule looks only backward, so tickers are never selected on future coverage.
6. **Pilot.**
   - AAPL, MSFT, NVDA, QQQ and SPY, plus the member with the median stock dollar volume over January 2025 (from consolidated daily bars), sessions 2025-02-03 to 2025-02-28 [M]. The median member shows where coverage starts to fail.
   - Features and coverage only; no returns are computed.
   - The pilot month is excluded from H-V, H-S1 and E2.
   - The pilot may stop the build. It changes nothing in place: if coverage fails, one amendment of §3 numbers is committed under §9, citing the pilot coverage figure that forced it, before any outcome is computed.
7. **Synthetic recovery test.**
   - Chains are priced from two known smiles, mild IV = 0.30 − 0.10·k + 0.30·k² and steep IV = 0.30 − 0.30·k + 0.30·k², each with ATM60 − ATM30 = +0.01 [M].
   - Pass: `ATM30`, `SKEW30` and `TERM` are recovered within 0.1 vol point with no noise, for both smiles.
   - Report the error distribution with price noise of 2.5% and 5%.

---

## 4. H-V: variance forecast (S1)

1. **Target.** RV_h(t) = Σ d[t+j]² for j = 1..h, with h ∈ {5, 21} sessions. d is the daily log return on adjusted consolidated closes.
2. **Baseline (HAR, levels)** [S: Corsi 2009]. Regressors: d[t]², the mean of d² over the last 5 sessions, and the mean over the last 22.
3. **Challenger.** Baseline plus `ATM30`² × h/252.
   - **Scaling (panel).** Every variance quantity of company i at date t is divided by N_i(t), the company's mean of d² over sessions t−249 … t [M]. That covers the target, the three HAR regressors and the challenger term. N_i(t) comes from consolidated closes, which exist before the option window.
   - Dividing is this protocol's choice [M]: each company's relative errors count equally in the fit, which is what QLIKE scores. It is not the estimator of Bollerslev, Hood, Huss & Pedersen (2018), the nearest published panel HAR: they share slopes across assets but subtract an expanding mean from both sides [S]. QLIKE is unchanged by the division; MSE is not, so §4.5 reports MSE both ways.
4. **Estimation.**
   - Pooled across tickers, OLS, expanding window, refit every 21 sessions. A forecast is made for every session; a refit only updates the coefficients.
   - The fit that scores date t uses only rows s with s ≤ t − h, so every training target is observed by t.
   - Burn-in: 120 sessions [M].
   - Scaled forecasts are floored at 1e-8.
5. **Losses** [S: Patton 2011].
   - QLIKE = RV/F − ln(RV/F) − 1; MSE = (RV − F)².
   - QLIKE depends only on RV/F, so it is the same number on scaled values and on levels.
   - MSE is reported twice: on scaled values (every company counts equally) and on levels (scaled values × N_i(t)), the usual convention.
   - Loss differential = baseline minus challenger, averaged across tickers per date.
   - t-statistic with Newey–West, h lags.
   - For nested models this test is conservative: under the null, the challenger's extra estimated coefficient only adds noise to its forecasts [S: Clark & West 2007, shown for squared error]. A significant result stands; a non-significant one is weak evidence against `ATM30`.
   - Giacomini & White (2006) tests are not used: they require a rolling estimation window [S], and v2 refits on expanding windows only (§7).
   - The in-sample t-statistic of the `ATM30`² coefficient is never reported as evidence.
6. **Decision.** H-V is supported at horizon h when the QLIKE differential is positive and significant after Holm (§8). MSE is reported.
7. **Descriptive split.** Report windows with an Item 2.02 event in [t+1, t+h] separately from the rest. This uses realized filing dates for reporting only, never as a model input.

---

## 5. H-S1: big moves (S1)

1. **Label.** `abs10` as in Stage 0: |close[t+5] / close[t] − 1| > 0.10.
2. **Models.**
   - B1: the Stage 0 features ln rv_5, ln rv_20, ln rv_60.
   - B1S: B1 plus `ATM30` plus its 5-session change.
   - Both: `StandardScaler`, then `LogisticRegression(C=1.0, max_iter=1000)`.
3. **Splits, anchors and effective events** as in Stage 0. Folds of 35 sessions, expanding, with training ending 6 sessions before each test block. Scores use anchor dates only (non-overlapping 5-session windows), so no two scored labels overlap.
4. **Gate.** All three:
   - ΔAUC (B1S − B1) ≥ 0.03;
   - at least 400 effective events; fewer: "cannot be tested on this table";
   - the paired anchor-date bootstrap significant after Holm (§8).
   - **Bootstrap.** Resample anchor dates with replacement, all companies of a date together; recompute both AUCs on each resample; 10,000 resamples, seed 0 [M]. One-sided p = share of resamples with ΔAUC ≤ 0.
   - DeLong is not used: it treats rows as independent, and companies on the same date are not.
5. **Report:** Brier scores, a 10-bin calibration table, and the top-5% hit rate.
6. **Between and within (reported, not a gate).**
   - M_i(t): mean of `ATM30` over company i's previous 120 sessions, defined when at least 60 of them are non-NULL [M].
   - B1SB (between companies): B1 plus M_i(t).
   - B1SW (within a company): B1 plus `ATM30` − M_i(t), plus the 5-session change of `ATM30`.
   - Report ΔAUC against B1 for B1S, B1SB and B1SW, all on the rows where M_i(t) is defined.
   - A lift in B1SB without one in B1SW comes from differences between companies, not from timing. This closes the open item in `claude/RESULT_STAGE0.md`.

---

## 6. Earnings events (S2, S3)

**Events.**
1. Every Form 8-K with Item 2.02 filed by a universe member, by point-in-time membership, with day 0 from 2012-01-01 to 2026-04-29. Each is matched to one fiscal quarter; when there are several, keep the first filing.
2. **Day 0** comes from the EDGAR acceptance timestamp, in New York time [S: Berkman & Truong 2009 for after-hours releases].
   - Accepted before 16:00: day 0 is that session.
   - Accepted at 16:00 or later: day 0 is the next session.
3. **Drop rule.** Drop the event when acceptance is more than one business day after the release date printed on the press-release exhibit. Also drop it when that date cannot be read. Count every drop by reason.

**Surprises.**
4. **Quarterly EPS.**
   - Diluted EPS for the fiscal quarter, using the earliest-filed value for that period in EDGAR company facts (as first reported), split-adjusted.
   - When only an annual figure exists, Q4 = annual − (Q1 + Q2 + Q3). Flag it.
   - Assumption, flagged: the value filed in the 10-Q/10-K is the value released on day 0.
5. **SUE** [S: seasonal random walk with drift as in Jegadeesh & Livnat].
   - SUE_q = (EPS_q − EPS_{q−4} − μ_q) / σ_q.
   - μ_q and σ_q are the mean and standard deviation of (EPS_j − EPS_{j−4}) over the 8 quarters j = q−8 … q−1. Jegadeesh & Livnat word σ differently; this protocol fixes σ as stated.
   - At least 12 prior quarters required. σ = 0: drop.
6. **SURGE.** The same construction on revenue per share: revenue divided by diluted weighted shares.
   - Tag priority: `Revenues`, then `RevenueFromContractWithCustomerExcludingAssessedTax`, then `SalesRevenueNet`.
   - Margins are not used.
7. **Winsorizing.** SUE and SURGE at the 1st and 99th percentiles of the pooled pre-holdout sample [M].

**Abnormal returns.**
8. **Market model on SPY.** Estimated over sessions [−250, −21] around day 0, excluding sessions within [−1, +2] of the stock's other events. At least 150 valid sessions [M].
   - AR = R − α̂ − β̂·R_SPY; CAR = AR over [0, +1].

**E1, earnings reaction (descriptive, contemporaneous on purpose).**
9. OLS: CAR[0,+1] = a_q + b₁·SUE + b₂·SURGE + e, over 2012-01-01 → 2026-04-30. a_q is a fixed effect for the calendar quarter of day 0, so b₁ and b₂ compare firms within the same quarter.
   - Standard errors two-way clustered by firm and calendar quarter [S: Cameron, Gelbach & Miller 2011].
   - Report b₁, b₂ and the within-quarter R²: the share of CAR variation inside quarters that the two surprises explain. No target R².
   - Descriptive only: per-company b₁ and b₂ for companies with at least 20 releases [M]; report the median and interquartile range.
   - Context only, not an expectation [S]: Jegadeesh & Livnat, Table 5, window [−2, +1], firms above the NYSE median size: SURGE 0.1511, SUE 0.4479. Different window, sample and period.

**E3, one break test.**
10. **Series.** For each complete calendar quarter 2012Q1–2026Q1 with at least 30 events [M]: b₁ from OLS of CAR[0,+1] on SUE and SURGE inside that quarter. At most 57 values; quarters dropped for too few events are counted.
    - Bai–Perron sup-F test for one break in the mean of the b₁ series, robust to heteroskedasticity and autocorrelation, trimming 20% [M].
    - Support, not yet checked against the paper: the external review cites Bai & Perron 2003, §5.5, for 0.15 when the error variance may differ across segments and 0.20 when serial correlation is allowed, for samples of about 120. Kejriwal & Perron 2010 use 0.20 in their size simulations at T = 120 and 240.
    - This series has at most 57 values, fewer than either.
    - One value per quarter means firms reporting in the same quarter are not counted as independent.
    - Report the statistic, the break quarter and its 95% interval.
    - Reported only; never turned into a rule. The break date is not used to split any sample or define any variable.

**E2, footprint (S3).**
11. **Sample.**
    - Events with day 0 in the option window, outside the pilot month.
    - Usable S1 features on sessions −6 and −1 for both the stock and QQQ.
    - At least 4 earlier events of the same stock inside the option window, each with usable features on sessions −6 and −1 [M]. Events in the pilot month are not tested but count as earlier events.
12. **Regressor.** X = [SKEW30(−1) − SKEW30(−6)], minus the median of the same change over the stock's earlier events, minus [QQQ SKEW30(−1) − QQQ SKEW30(−6)].
13. **Control.** The ΔTERM over the same sessions, minus the stock's own earlier-event median.
14. **Regression.** SUE = a + c·X + g·ΔTERM_resid + e.
    - The decision p-value for c is the Placebo B permutation p-value, two-sided. Nothing else decides E2.
    - The standard error clustered by company (about 100 groups) is reported, not used for the decision.
    - Quarter clusters are not used: with 4 earlier events required, the testable events fall in about 4 to 5 seasons, mostly from Q2 2025, too few clusters for reliable standard errors [S: Cameron, Gelbach & Miller 2008, over-rejection with five to thirty clusters].
15. **Placebo A, pseudo-events.**
    - For each event, one date for the same stock: same weekday, no Item 2.02 filing in [−5, +5], and rv_20 within ±20% of the event's [M].
    - Compute X there and report the difference in mean and variance against the events.
16. **Placebo B, permutation.** Permute SUE across events within the same calendar quarter, 10,000 draws, seed 0 [M]. This permutation p-value is the E2 p-value used in §8.

**Ban.**
17. No filing variable, surprise, abnormal return or event label enters the H-V or H-S1 models.

---

## 7. Re-estimation and logging

- Prediction models (H-V, H-S1) refit on expanding windows only. No window search, no averaging across windows.
- Every fit's coefficients and in-sample R² are appended to `research/fits.jsonl`. This is for monitoring only; there is no rule based on coefficient paths.
- E3 is the only break test.

---

## 8. Multiple testing

- Family of five p-values, with Holm at 5%:
  - H-V at h = 5;
  - H-V at h = 21;
  - H-S1, anchor-date bootstrap;
  - E2, c (permutation p-value);
  - E3, sup-F on the quarterly series of b₁.
- E1 is descriptive and outside the family.

---

## 9. Amendments

- Allowed only before any outcome of the affected study has been computed.
- Each amendment is dated, committed, and states its reason.
- The pilot-based change to §3 is allowed once, only to restore coverage (§3.6).

---

## 10. Ledger

- Each run appends one line to `research/ledger.jsonl`. It contains:
  - the protocol commit and the code commit;
  - the data snapshot (row counts and last dates per table);
  - the results;
  - the drop counts by reason.

---

## 11. What each result may claim

| Result | May claim | May not claim |
|---|---|---|
| H-V supported | `ATM30` improves variance forecasts in this window, for these names | Anything about 10% moves or direction |
| H-S1 below 400 events | "cannot be tested on this table" | Any effect, either way |
| E1 | How much of the announcement reaction the two surprises explain for these firms, 2012–2026 | Causality; the share of all news |
| E2 | Whether pre-release skew changes relate to the coming earnings surprise | Informed trading in general |
| E3 | Whether the SUE reaction slope shifted once | Any trading rule |

---

## Sources

- `docs/protocol_stage0.md`; `claude/RESULT_STAGE0.md`; `claude/HANDOVER_VOL_SURFACE.md` (revision 2); `claude/REPORT_DL_INPUTS_STOCK_MOVES.md` (D2, D3, D6, D19)
- nasdaq-100-ticker-history: https://github.com/jmccarrell/n100tickers
- Alpaca market data plans: https://docs.alpaca.markets/docs/about-market-data-api
- Jegadeesh & Livnat, "Revenue Surprises and Stock Returns": https://pages.stern.nyu.edu/~jlivnat/JAE%20submission.pdf
- Berkman & Truong 2009: https://ideas.repec.org/a/bla/joares/v47y2009i1p71-103.html
- Corsi 2009: https://ideas.repec.org/a/oup/jfinec/v7y2009i2p174-196.html
- Patton 2011: https://econpapers.repec.org/RePEc:eee:econom:v:160:y:2011:i:1:p:246-256
- Cameron, Gelbach & Miller 2008: https://econpapers.repec.org/RePEc:tpr:restat:v:90:y:2008:i:3:p:414-427
- Cameron, Gelbach & Miller 2011, multiway clustering: https://econpapers.repec.org/RePEc:taf:jnlbes:v:29:y:2011:i:2:p:238-249
- Bollerslev, Hood, Huss & Pedersen 2018, "Risk Everywhere" (panel HAR, §3.2, Eq. 3; out-of-sample R², Table 5): https://research-api.cbs.dk/ws/portalfiles/portal/57308061/lasse_heje_pedersen_et_al_risk_everywhere_publishersversion.pdf
- Clark & West 2007: https://econpapers.repec.org/RePEc:eee:econom:v:138:y:2007:i:1:p:291-311
- Giacomini & White 2006: https://econpapers.repec.org/RePEc:ecm:emetrp:v:74:y:2006:i:6:p:1545-1578 (working-paper text: https://escholarship.org/content/qt5jk0j5jh/qt5jk0j5jh.pdf)
- Bai & Perron 2003: https://ideas.repec.org/a/jae/japmet/v18y2003i1p1-22.html
- Kejriwal & Perron 2010, JBES 28(4), §6.1 (trimming 0.20 in size simulations): https://apps.it.purdue.edu/sites/Home/DirectoryApi/Files/f8a543e1-3e5a-4041-872e-3758b0e92b19/Download

---

## Change log (draft, before commit)

2026-12-17, evening. Agreed with the owner:
1. Membership spot-check raised from 10 changes to 15, one per calendar year.
2. Coverage floor made backward-looking: at least 60% usable over the previous 60 sessions.
3. Pilot adds the member with the median stock dollar volume over January 2025.
4. Synthetic test adds a second, steeper smile.
5. H-V burn-in cut from 250 to 120 sessions, to lengthen the test period.
6. Permutations raised from 1,000 to 10,000.
7. Panel handling:
   - H-V variances scaled by each company's trailing 250-session mean, with MSE on the scaled values.
   - H-S1 gets a within-company diagnostic.
   - E1 reports the per-company slope spread.
   - E2 standard errors clustered by company, with the permutation p-value as the decision.
   - An unbalanced-panel statement and the symbol counts are added to §1.

2026-12-17, late evening. After an external review of this draft:
1. §0: information-timing rule added.
2. §2: the volume check uses the median ratio over the 10 sessions ending 2026-04-30, band 0.7–1.3, single-exchange fail below 0.15. The old check used one recent session, which would have read holdout-period data.
3. §3: trade floor raised from 1 to 10; `SKEW30` moved from z = ±0.5 to ±0.674 (about 25 delta); the pilot changes nothing in place.
4. §4: BHHP named as the source of the panel structure; MSE reported on scaled values and on levels; the test labelled conservative for nested models; Giacomini–White excluded with its reason; the in-sample t-statistic barred as evidence.
5. §5: DeLong replaced by a paired anchor-date bootstrap; explicit between-company and within-company models.
6. §6: E1 gets calendar-quarter fixed effects and the within-quarter R²; E3 runs on the quarterly series of SUE slopes; E2 needs 4 earlier events; the clustered standard error in E2 is descriptive.
7. §8, §9, §11: names and wording follow the above.

Considered and not adopted:
- Scoring on levels instead of scaled values: QLIKE is the same number either way.
- Giacomini–White tests: they need a rolling window.
- Refitting the 5-session model every 5 sessions: a forecast is already made every session; refits only update coefficients.
- Replacing E3 in the Holm family with a joint test of E1: E1 stays descriptive. A joint E1 test would free a threshold only if its p-value were the smallest; on large firms the earnings slope is smaller, so it could instead tighten the bar for the other tests or stop Holm's step-down.
- Past-only winsor cutoffs for SUE and SURGE: E1 and E2 are not forecasts.

2026-12-17, 21:00. Corrections relayed by the owner from the external review:
1. §4.3: the division is labelled [M]. Bollerslev, Hood, Huss & Pedersen is cited only as the nearest published panel HAR, which subtracts an expanding mean from both sides.
2. §6.10: trimming 0.15 → 0.20 [M], because the test allows serial correlation. The cited Bai & Perron 2003, §5.5 recommendation is not yet checked against the paper; the value stands as this protocol's choice.
3. The Holm reason in the "not adopted" list is corrected. A joint E1 test frees a threshold only when its p-value is the smallest.

2026-12-17, 22:00. Owner's decisions: a one-off research build; the stack in `docs/v2/BUILD.md` §2.1.
1. Header: the protocol binds on branch `v2`; ledger lines record its commit.
2. §0: the build-level choices in `docs/v2/BUILD.md` §5 bind like [M] rules.
3. §3: construction points to `docs/v2/BUILD.md`, which is in the repo.
