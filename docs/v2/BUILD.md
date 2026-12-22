# Model_M1 v2: build specification

Version 1 · 2026-12-17 · Owner: Dan · Written by Claude for a builder agent (Grok Build first; any CLI agent can continue).

- Approved by the owner: a one-off research build, and the stack in §2.1.
- Binding rules: `docs/protocol_v2.md`. On any conflict the protocol wins over this file.
- Live files, updated by the builder on every task:
  - `docs/v2/PLAN.md`: the tasks;
  - `docs/v2/STATE.md`: the state, so any LLM can resume;
  - `AGENTS.md`: commands, code rules, learnings.
- Loop prompt: `.ralph/PROMPT.md`. Owner's instructions: `docs/v2/RUNBOOK.md`.

---

## 0. Read first

### 0.1 What v2 is

A one-off research build:
1. Download the history once:
   - option contracts and daily option bars, from the first Alpaca option session in 2024 to 2026-04-30;
   - stock prices from 2011 to 2026-04-30;
   - Treasury rates;
   - SEC filings and company facts.
2. Build each company's daily volatility surface and three features: `ATM30`, `SKEW30`, `TERM`.
3. Run each pre-registered study once: H-V, H-S1, E1, E3 and E2 (protocol §4–§6), then Holm (§8).
4. Show the panel and the results in a local GUI.

Nothing runs daily. There is no scheduler, hosting or Docker. The holdout (2026-05-01 onward) is not downloaded in this build.

### 0.2 Roles

- **Builder**: an LLM agent in a Ralph loop (§7).
  - Writes code and tests in `~/Projects/M1/m1-build`.
  - Tests run offline.
  - Never runs a download, and never runs a study on real data.
- **Owner** (Dan):
  - Runs every job that uses keys, the network or real data, in `~/Projects/M1/Model_M1`.
  - Does the `[DAN]` tasks in PLAN.md.

### 0.3 Code the owner can read

The owner is new to Python and has 15 years of PL/SQL.
- **SQL vs Python.** SQL does joins, filters, window functions and the panel (`v2/sql/*.sql`). Python does HTTP, Black–Scholes, fits and regressions.
- **Plain functions.**
  - `@dataclass` only for records.
  - No inheritance, async, metaprogramming or ORM.
  - No decorators except Streamlit's `st.cache_data`.
- **Size.** One job per file, run as `python -m v2.<file>`. Files under ~200 lines, functions under ~40.
- **Names and comments.** Names say what things are. Comments only for non-obvious finance or maths.
- **Constants.** All of them live in `v2/config.py`.

### 0.4 Hard rules

1. **Keys.** Never read, print, log or commit them. They exist only in the owner's `.env` in `Model_M1`, never in the builder's folder.
2. **Network.**
   - Code under test never calls the network.
   - Every HTTP function takes a `get` argument (default `requests.get`), and tests pass a fake.
   - The builder runs no download job.
3. **Holdout.**
   - Every download ends on or before 2026-04-30.
   - `research.duckdb` holds no row dated 2026-05-01 or later. A test checks it.
4. **Raw data.** Raw tables store values as received. Adjusted prices come only from the provider's adjusted fields.
5. **No filling.** Never forward-fill a price, IV, fit or feature. No trade means no IV.
6. **Option prices.**
   - Never use `(open + close) / 2` as an option price.
   - Never use adjusted closes for moneyness.
   - Never extrapolate beyond traded strikes or expiries, with SABR or anything else.
7. **Studies.** Only the owner runs a study on real data, once each. The builder tests studies on simulated panels.
8. **No changes after outcomes.** Features, thresholds, models, windows and samples do not change after an outcome is computed (protocol §0 Runs, §9).

---

## 1. ERD

Two DuckDB files:
- `data/raw.duckdb`: written only by download jobs (`pull_*`, `calendar_job`, `members`, `ciks`). Values as received.
- `data/research.duckdb`: rebuilt by `export` from raw rows dated before 2026-05-01, plus derived tables. Read by the studies and the GUI.

```mermaid
erDiagram
  session ||--o{ member_day : date
  member_day ||--|| coverage : "ticker=underlying, date"
  option_contract ||--o{ option_bar : contract
  option_bar ||--o| option_iv : "contract, date"
  smile_fit ||--o{ option_iv : "underlying, date, expiry"
  surface_feature ||--o{ smile_fit : "underlying, date"
  coverage ||--o| surface_feature : "underlying, date"
  cik_map }o--o{ sec_filing : cik
  sec_filing ||--o| sec_document : accession
  sec_filing ||--o| event : accession
  event ||--o| surprise : accession
  cik_map }o--o{ sec_fact : cik
```

### 1.1 Raw tables (`v2/sql/raw_schema.sql`)

| Table | Primary key | Other columns | Source |
|---|---|---|---|
| `session` | date DATE | prev_date, next_date | exchange_calendars XNYS, 2010-01-04 → 2026-04-30 |
| `member_day` | date, ticker | — | `nasdaq-100-ticker-history` at commit 4ce8525 (protocol §1.1): every session 2011-01-03 → 2026-04-30 |
| `ticker_alias` | member_symbol, source, valid_from | query_symbol, valid_to, note | owner's `data/ticker_alias.csv` (renamed or reused symbols) |
| `cik_map` | ticker, valid_from | valid_to, cik BIGINT, company, origin (`sec_tickers` or `manual`) | SEC `company_tickers.json` + owner's `data/cik_manual.csv` |
| `alpaca_stock_bar` | ticker, date, adjustment | open, high, low, close, volume, vwap, trades | Alpaca `/v2/stocks/bars`; `adjustment` is `raw` or `all` |
| `tiingo_daily` | ticker, date | open, high, low, close, volume, adj_open, adj_high, adj_low, adj_close, adj_volume, div_cash, split_factor | Tiingo daily prices |
| `option_contract` | contract | underlying, expiry, type (`C` or `P`), strike, root_symbol, size, kept BOOLEAN, drop_reason | Alpaca `/v2/options/contracts?status=inactive` |
| `option_bar` | contract, date | open, high, low, close, volume, vwap, trades | Alpaca `/v1beta1/options/bars`, `timeframe=1Day` |
| `treasury_curve` | date | bill_3m (percent, as published) | Treasury daily par yield curve CSV, column `3 Mo` |
| `sec_filing` | accession | cik, form, items, filing_date, report_date, acceptance_json (text as published), primary_document | SEC submissions JSON, forms `8-K` and `8-K/A` |
| `sec_document` | accession | acceptance_header (`<ACCEPTANCE-DATETIME>` text), exhibit_type, release_date, exhibit_head (first 5,000 characters of the exhibit text, spaces collapsed), parse_status | Full submission text file of each Item 2.02 filing in the F7.2 window |
| `sec_fact` | cik, tag, unit, start_date, end_date, accession | value, fy, fp, form, filed | SEC companyfacts, tags in §5.20 |
| `http_log` | — | called_at, source, url_without_key, status, n_items | every request |
| `job_log` | — | job, args, started_at, finished_at, rows_written, status, note | every job run |

### 1.2 Research tables (`v2/sql/research_schema.sql`, `v2/sql/export.sql`)

**Copies.** These raw tables are copied, rows before 2026-05-01 only:
- `session`, `member_day`, `ticker_alias`, `cik_map`, `alpaca_stock_bar`, `tiingo_daily`, `option_bar`, `treasury_curve`;
- `option_contract`, kept contracts with at least one copied bar;
- `sec_filing` and `sec_document`, acceptance before the holdout;
- `sec_fact`, `filed` before the holdout.

**Derived:**

| Table | Primary key | Other columns | Built by |
|---|---|---|---|
| `option_iv` | contract, date | underlying, expiry, type, strike, days, t_years, spot_vwap, r, q, forward, k, price, volume, iv, status | `surface.build_iv` |
| `smile_fit` | underlying, date, expiry | days, t_years, a, b, c, n_points, n_left, n_right, k_min, k_max, dispersion, dividend_in_window, status | `surface.build_fits` |
| `surface_feature` | underlying, date | atm30, skew30, term, atm60, status | `surface.build_features` |
| `coverage` | underlying, date | usable, usable_count_60, eligible | `v2/sql/coverage.sql` |
| `event` | accession | cik, ticker, fiscal_period_end, acceptance_ny, day0, release_date, keep, drop_reason | `events` |
| `surprise` | accession | eps, eps_from_annual, sue, surge, n_quarters, status | `surprises` |

**Views** (`v2/sql/views.sql`):
- `stock_day`: per ticker and session.
  - Columns: raw close and VWAP (`alpaca_stock_bar`, `raw`), adjusted close (`all`), volume, dollar volume = VWAP × volume.
  - Returns use the adjusted close: d = ln(adj_close_t / adj_close_prev).
- `dividend_yield`: q per ticker and session (§5.7).
- `panel_day`: one row per member session in the option window. Columns: surface features, coverage flags, the member flag, and the earnings day-0 flag (dates only).

**Ledger files** (append only): `research/ledger.jsonl`, `research/fits.jsonl`.

---

## 2. Components

### 2.1 Stack (approved)

- **Language:** Python 3.11+.
- **Database:** DuckDB, pinned `duckdb==1.1.3`. The owner's laptop CPU has no AVX, and DuckDB 2.x crashes on import (seen 2026-12-18); the `panel` branch used 1.1.3 on the same laptop.
- **Libraries:** pandas, numpy, scipy, statsmodels, scikit-learn, requests.
  - Pin `scikit-learn>=1.4,<1.14`. The protocol's `LogisticRegression(C=1.0)` is deprecated from 1.10 (with `alpha = 1/C` as the equivalent) and removed in 1.14. The warning was seen running the Stage 0 tests on 2026-12-17.
- **GUI:** streamlit, plotly.
- **Helpers:** python-dotenv; exchange_calendars; `nasdaq-100-ticker-history @ git+https://github.com/jmccarrell/n100tickers@4ce85254b67f27540abedbb93a109687eafe39f0`.
- **Tests:** pytest.

Nothing else. A new package needs the owner: write the request in STATE.md under "Open problems" and stop.

### 2.2 Files and what calls what

```
v2/config.py        constants: dates, paths, protocol numbers, pacing, URLs
v2/db.py            connect(name, read_only=False); run_sql_file(con, path)
v2/http.py          get_json(url, params, headers, source, pace_s, get=requests.get); get_text(...)
v2/ledger.py        protocol_commit(); code_commit(); snapshot(con); append(path, record)
v2/calendar_job.py  -> session
v2/members.py       -> member_day
v2/ciks.py          -> cik_map; prints unmapped tickers
v2/pull_stocks.py   -> alpaca_stock_bar
v2/pull_tiingo.py   -> tiingo_daily
v2/pull_options.py  -> option_contract, option_bar
v2/pull_rates.py    -> treasury_curve
v2/pull_sec.py      filings | documents | facts -> sec_filing, sec_document, sec_fact
v2/checks.py        prices | membership | pilot-pick | pilot | gaps | sec | coverage | events
                    -> docs/v2/checks/*.md
v2/export.py        raw.duckdb -> research.duckdb (+ research_schema.sql, views.sql)
v2/bs.py            bs_price(); implied_vol(); forward()
v2/surface.py       -> option_iv, smile_fit, surface_feature, coverage
v2/synthetic.py     synthetic chains and the recovery report (protocol §3.7)
v2/events.py        -> event
v2/surprises.py     -> surprise
v2/study_hv.py      H-V   -> ledger line, fits.jsonl
v2/study_hs1.py     H-S1  -> ledger line (reuses research/features.py, splits.py, scores.py)
v2/study_e1e3.py    E1, E3 -> ledger lines
v2/study_e2.py      E2 and placebos -> ledger line
v2/holm.py          Holm over the five p-values -> ledger line
v2/results.py       -> docs/v2/RESULTS.md from the ledger
v2/sql/*.sql        raw_schema, research_schema, export, views, coverage
app/gui.py          streamlit run app/gui.py
tests/test_<module>.py, tests/fixtures/
```

**Dependencies:**
- `pull_*`, `members`, `ciks`, `calendar_job` → `http`, `db`, `config`.
- `export` → `db`, sql.
- `surface` → `bs`, `db`; `synthetic` → `bs`, `surface`.
- `study_*` → `db`, `ledger`; `study_hs1` also uses `research.*`.
- `holm`, `results` → `ledger`.
- `gui` → `db` (research, read-only) and the ledger.

**Key functions** (types in signatures only):
- `bs.bs_price(spot, strike, t_years, r, q, sigma, kind) -> float`. Black–Scholes, European, continuous dividend yield.
- `bs.implied_vol(price, spot, strike, t_years, r, q, kind) -> float | None`. `scipy.optimize.brentq` on σ ∈ [0.01, 5.0], xtol 1e-8; None when there is no root.
- `surface.fit_smile(k, iv, weights) -> tuple[float, float, float]`. Weighted least squares for IV = a + b·k + c·k².
- `surface.iv_at(fit, z) -> float | None`. None outside [k_min, k_max].
- `surface.interpolate_total_variance(t1, w1, t2, w2, t) -> float`.
- `surface.features_for_day(fits) -> dict`.
- `events.day0(acceptance_ny, sessions) -> date`.
- `surprises.standardized_surprise(values_by_quarter, quarter) -> float | None`.
- `study_*.run(con) -> dict`. Pure computation; `main()` writes the ledger.

---

## 3. Use cases

| # | Actor | Goal | Steps |
|---|---|---|---|
| UC1 | Owner | Freeze v1 and start v2 | Tag `v1-final`, branch `v2`, add the bootstrap files, push (RUNBOOK §2) |
| UC2 | Owner | Qualify the data sources | Run `calendar_job`, `members`, `ciks`, `checks prices`, `checks membership`; fill the manual CSVs; commit `docs/v2/checks/` |
| UC3 | Owner | Run the pilot | Pick the median member; pull the pilot data; `export`; `surface`; `checks pilot`; look at the Surface page; proceed or commit a §3 amendment before any outcome |
| UC4 | Owner | Download everything | `pull_*` jobs in RUNBOOK order; `checks gaps`, `checks sec`; `export` |
| UC5 | Owner | Build the surface | `surface` for all names; `checks coverage` |
| UC6 | Owner | Browse the panel | GUI: Surface, Panel map and Company pages; option side only before the runs |
| UC7 | Owner | Build the earnings inputs | `events`, `surprises`, `checks events` (no outcomes) |
| UC8 | Owner | Run the studies | Tag `v2-runs`; H-V, H-S1, E1/E3, E2 once each; then `holm` |
| UC9 | Owner | Read the results | GUI Results page; `results` writes `docs/v2/RESULTS.md` |
| UC10 | Builder | Finish one task | One Ralph iteration (§7) |
| UC11 | Any LLM | Resume the build | Read STATE.md → PLAN.md → AGENTS.md → `.ralph/PROMPT.md`; continue |

---

## 4. Flows

### F1. Calendar and membership
1. `session`: XNYS sessions 2010-01-04 → 2026-04-30, with prev_date and next_date.
2. `member_day`: for each session from 2011-01-03, `tickers_as_of(y, m, d)` → one row per ticker.
3. `ciks`:
   - Load SEC `company_tickers.json`, then `data/cik_manual.csv`; the manual file wins on overlap.
   - Print the member symbols that have no CIK for some day of their membership.

### F2. Price-source checks (protocol §2.4) → `docs/v2/checks/prices.md`
1. **Feed.** One Alpaca stock-bar request for AAPL on 2026-04-30 with `feed=sip`. A refusal is FAIL, and protocol §2.3 applies.
2. **Volume.** Ratio of Alpaca `raw` volume to Tiingo volume for AAPL, the 10 sessions ending 2026-04-30.
   - Median within 0.7–1.3: PASS.
   - Below 0.15: FAIL, single-exchange feed.
   - Otherwise: explain before use.
3. **Split.** NVDA 10:1, effective 2024-06-10, in Alpaca (`raw` vs `all`) and in Tiingo (`close` vs `adj_close`, `split_factor`).
   - The raw series jumps.
   - The adjusted series is continuous.
   - The factor is 10.
4. **Delisted name.** CELG in Tiingo: history up to its last session in 2019. FAIL means the protocol §1.3 fallback applies to S2.
5. **Output.** Every request is listed (URL without key, status, row count) next to the numbers.

### F3. Options (per underlying U in the S1 symbols: members on any session 2024-01-02 → 2026-04-30, plus QQQ and SPY)
1. **Expiries E.** Standard monthly: the third Friday, or the previous session if that is not an XNYS session. Expiries 2024-01-19 → 2026-08-21.
2. **List.** `GET {ALPACA_TRADING}/v2/options/contracts`:
   - parameters `underlying_symbols=U`, `status=inactive`, `expiration_date=E`, `limit=10000`;
   - follow `page_token`.
3. **Keep standard contracts only:**
   - the symbol matches `^{U}\d{6}[CP]\d{8}$`;
   - `root_symbol` equals U;
   - size is 100;
   - the strike is a multiple of $0.50.

   Every other contract gets `kept = false` and a `drop_reason`.
4. **Bars.** Kept contracts in batches of 100:
   - `GET {ALPACA_DATA}/v1beta1/options/bars` with `timeframe=1Day`, `start = max(2024-01-02, E − 120 days)`, `end = min(E − 1 day, 2026-04-30)`, `limit=10000`;
   - follow `next_page_token`;
   - the bar date is the New York date of `t`.
5. **Store.** `INSERT OR REPLACE`, then one `job_log` row per (U, E). A rerun skips (U, E) pairs whose status is `ok`.
6. **Command line.** `--tickers A,B` or `--universe s1`, plus `--start` and `--end` (defaults 2024-01-02 and 2026-04-30).
   - The dates bound both the expiries (E in [start + 7 days, end + 120 days]) and the bar dates (bars in [start, end] only).
   - `--universe s1` = members on any session in [start, end], plus QQQ and SPY.

### F4. Stocks (Alpaca)
- **Symbols and dates.** S1 symbols, 2023-01-01 → 2026-04-30.
- **Requests.** Up to 100 symbols per request, `timeframe=1Day`, `feed` from the check, once with `adjustment=raw` and once with `adjustment=all`.
- **Aliases.** `ticker_alias` maps a member symbol to the query symbol where needed.
- **Command line.** Same as F3.6. `--universe s1` = members on any session in [start, end], plus QQQ and SPY.

### F5. Tiingo
- **Symbols.** S2 symbols: members on any session 2012-01-03 → 2026-04-30, plus SPY and QQQ.
- **Request.** One request per symbol for 2011-01-01 → 2026-04-30, with the header `Authorization: Token <key>`.
- **Aliases.** A `tiingo` row in `data/ticker_alias.csv` gives the query symbol of a renamed member. For a symbol that another company uses now, the query symbol is the old company's Tiingo permaTicker (for example `US000000000217`); the prices endpoint accepts it on the free plan (tested 2026-12-22).
- **Pacing.** Paced by `TIINGO_PACE_S` (default 75 s). Resumable.
- **Command line.** `--tickers A,B` or `--universe s2` (members on any session 2012-01-03 → 2026-04-30, plus SPY and QQQ).
- **Limits.** The free plan's hourly and monthly limits were not verified here. The owner checks his account page and sets `TIINGO_PACE_S` accordingly.

### F6. Rates
- One CSV per year, 2023–2026.
- URL pattern in `config.TREASURY_URL`. Confirm the format on the first run; if it differs, stop and record it.
- Store `3 Mo` per date. Rows dated after 2026-04-30 are dropped before storing (§0.4 rule 3, §10).

### F7. SEC (header `User-Agent` from the owner's `.env`; at most 10 requests a second, paced at 0.15 s)
1. **Filings.** `https://data.sec.gov/submissions/CIK##########.json` plus each file listed under `filings.files`. Keep forms `8-K` and `8-K/A`. Only CIKs that `cik_map` maps to a member ticker on at least one membership day. A filing whose filing date or acceptance date is on or after the holdout is not stored.
2. **Documents.** For each filing whose `items` contains `2.02`, filed from 2011-12-01 to 2026-04-30, whose CIK maps to a member ticker on a membership day within 7 calendar days of the filing date, the full submission text file `https://www.sec.gov/Archives/edgar/data/{cik}/{accession without dashes}/{accession}.txt`:
   - header `<ACCEPTANCE-DATETIME>`;
   - the first document whose `<TYPE>` starts with `EX-99`;
   - its text with tags removed;
   - with spaces collapsed, the first date written "Month D, YYYY" in the first 3,000 characters is the release date. The month may be in full or abbreviated (Jan., Feb., Mar., Apr., Jun., Jul., Aug., Sep., Sept., Oct., Nov., Dec., with or without the period). A date that follows "ended", "ending" or "as of" within 20 characters, with no other date in between, is skipped. If there is none, the status is `unreadable`. Amended 2026-12-20 under P§9, before any S2 outcome (reason in STATE.md);
   - `exhibit_head` keeps the first 5,000 characters of that text, so the rule can be re-run without a new download.
3. **Facts.** `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json`, tags in §5.20. Member CIKs only, as in F7.1. A 404 means the company has no XBRL facts: it is logged `empty` with note `404 no data` (§10.4).

### F8. Export
- Recreate `research.duckdb` from scratch:
  - apply `research_schema.sql`;
  - copy with the rules in §1.2;
  - apply `views.sql`.
- Print row counts and last dates per table.
- A holdout row is impossible by construction, and the test proves it.

### F9. Surface (per underlying U and session t, protocol §3)
1. **Inputs.** Bars of kept contracts with 7 ≤ days to expiry ≤ 120.
   - S = U's session VWAP (`raw`).
   - r and q from §5.6–5.7.
   - Filters: trades ≥ 10, VWAP ≥ $0.10, 0.75 ≤ K/S ≤ 1.25.
2. **Forward and moneyness.** F = S·e^((r−q)T); k = ln(K/F).
   - Out of the money only: puts with K < F, calls with K > F. A strike exactly at F is skipped.
   - IV from the bar VWAP. No root gives status `no_solution`.
3. **Per expiry.**
   - With fewer than 3 points, the status is `too_few_points`.
   - Fit IV = a + b·k + c·k² by weighted least squares on all the expiry's points; weights = volume.
   - σ_ATM = a. If a ≤ 0, the status is `bad_fit`.
   - z = k/(σ_ATM·√T) for every point. The fit is kept only with at least 2 points in −1.5 ≤ z < 0 and 2 in 0 < z ≤ 1.5 (protocol §3.2). Otherwise the status is `too_few_points` and the fit is not used.
   - Store a, b, c; k_min and k_max of the points; dispersion = √(Σ w·res² / Σ w).
   - `dividend_in_window` = an ex-date in (t, expiry].
4. **Features.** For target days D ∈ {30, 60} and target z* ∈ {0, −0.674, +0.674}:
   - Bracketing fits: the largest days ≤ D and the smallest days ≥ D. One fit if days = D.
   - For each fit j: k_j = z*·a_j·√T_j. It must lie in [k_min_j, k_max_j]; otherwise NULL with status `outside_fit`. With a missing bracket, NULL with status `no_bracket`.
   - IV_j = a_j + b_j·k_j + c_j·k_j²; w_j = IV_j²·T_j; w is linear in T; IV(D) = √(w/T_D).
   - `ATM30` = IV(z=0, 30); `SKEW30` = IV(−0.674, 30) − IV(+0.674, 30); `ATM60` = IV(0, 60); `TERM` = `ATM60` − `ATM30`.
5. **Coverage** (SQL):
   - `usable` = all three features non-NULL.
   - `eligible` on t = usable on at least 36 of the 60 previous sessions (t−60 … t−1) of the S1 calendar.
   - QQQ and SPY get features but are never universe members.

### F10. Events and surprises (protocol §6.1–§6.7)
1. **Event.** An Item 2.02 filing of a CIK mapped to a member ticker on the filing date.
2. **acceptance_ny.** The `<ACCEPTANCE-DATETIME>` header value, read as New York local time. `acceptance_json` is UTC: `checks sec` converts it to New York time and reports any difference.
3. **Day 0.** Accepted before 16:00 New York: that session (the next session if the day is not a session). At 16:00 or later: the next session.
4. **Drop rule.** Acceptance more than one business day after `release_date`, or an unreadable release date.
5. **Fiscal quarter.** The latest quarterly EPS period end (from `sec_fact`) that falls before the filing date and within 120 days of it. When several filings match one quarter, keep the first.
6. **SUE and SURGE** exactly as protocol §6.4–§6.7, with split adjustment from the Tiingo `split_factor` history.

### F11. Studies (owner, once each, in this order)
H-V (§6.1), H-S1 (§6.2), E1 and E3 (§6.3), E2 (§6.4), then `holm` and `results`.

### F12. GUI
`streamlit run app/gui.py` reads `research.duckdb` read-only (§9).

---

## 5. Build-level choices (not fixed by the protocol; committed with it, so they are pre-registered)

1. **Expiries.** Standard monthly expiries only; every strike is downloaded. Reason: a bounded download, and no contract is chosen by price, so there is no selection leak.
2. **Days to expiry** used in fits: 7–120 calendar days (surface method, revision 2).
3. **Strikes** used in fits: 0.75 ≤ K/S ≤ 1.25 (surface method, revision 2).
4. **Standard contract** as in F3.3.
5. **Time to expiry.** T = calendar days to expiry ÷ 365.
6. **Rate.** r = 2·ln(1 + y/200), with y the `3 Mo` par yield in percent: the latest published value on or before t.
7. **Dividend yield** (protocol §3.1: trailing 12-month dividends ÷ spot).
   - Trailing dividends: Σ over ex-dates in (t − 365 days, t] of `div_cash` ÷ the product of the Tiingo `split_factor` values on split dates after that ex-date, up to t. Dividing by the later splits puts old dividends on today's share basis.
   - Spot S is the session VWAP.
8. **Forward.** F = S·e^((r−q)T), with S the stock's session VWAP (Alpaca `raw`).
9. **Inversion.** European Black–Scholes; brentq on [0.01, 5.0].
10. **Standardized moneyness.** z uses σ_ATM = a from the same expiry's fit, both for the two-each-side rule and for reading features.
11. **Fit weights.** Option volume (contracts).
12. **Inside a fit.** A point is inside a fit when its k is within [k_min, k_max] of that fit's points.
13. **Time interpolation** at fixed z, as in F9.4.
14. **Eligibility.** At least 36 usable sessions out of the previous 60 (protocol: 60%).
15. **Pilot median member.**
    - Members on 2025-01-31.
    - Each is ranked by Σ VWAP × volume over the January 2025 sessions, ascending.
    - Take position ⌊n/2⌋, counting from 0.
16. **Bar dates.** A bar's session date is the New York date of its timestamp.
17. **Release date** as in F7.2, amended 2026-12-20 under P§9 before any S2 outcome.
18. **Fiscal quarter match** as in F10.5.
19. **Units.** Features are stored as decimals: 0.30 means 30%.
20. **SEC tags.**
    - `EarningsPerShareDiluted` (USD/shares).
    - Revenue tags in the protocol §6.6 order.
    - `WeightedAverageNumberOfDilutedSharesOutstanding` (shares).
21. **Pseudo-events for Placebo A.**
    - Candidate dates: same stock, same weekday, no Item 2.02 day 0 within ±5 sessions, rv_20 within ±20% of the event's, inside the option window.
    - One draw per event; seed 0.
22. **E3 p-value.**
    - sup-F against the simulated asymptotic null for one restriction: the supremum over π ∈ [0.20, 0.80] of W°(π)² / (π(1−π)), W° a Brownian bridge.
    - 10,000 paths on a grid of 1,000 steps, seed 0.
    - Newey–West lags = ⌊4·(n/100)^(2/9)⌋.
23. **H-V refits** on session indices 120, 141, 162, … of the S1 calendar (counting from 0). Forecasts are scored from index 120.
24. **Returns by study.**
    - S1 (H-V, H-S1): log returns on Alpaca adjusted closes.
    - S2 event studies (E1, E3): simple returns on Tiingo `adj_close`.

---

## 6. Study specifications (what the code computes; the protocol defines the tests)

### 6.1 H-V (`study_hv.py`, protocol §4)
1. **Rows** (ticker i, session t):
   - i is a member on t, not QQQ or SPY, `eligible`, `atm30` non-NULL;
   - N_i(t) is defined (250 returns);
   - t is not in the pilot month;
   - t + h ≤ 2026-04-30.
2. **Regressors and target.**
   - d = log return on adjusted closes.
   - x_d = d_t², x_w = mean(d²) over t−4 … t, x_m = mean(d²) over t−21 … t, N = mean(d²) over t−249 … t.
   - Target y = RV_h(t)/N; regressors scaled by N; the challenger adds (`atm30`²·h/252)/N.
3. **Fit.** OLS with an intercept, on rows s ≤ r − h at each refit index r (§5.23). The fit at r scores t ∈ [r, r+20].
4. **Losses.**
   - Level forecast = max(F, 1e-8)·N.
   - QLIKE and MSE as protocol §4.5.
   - D_t = mean over tickers of (baseline loss − challenger loss).
   - t-statistic from OLS of D_t on a constant with Newey–West, h lags. One-sided p = 1 − Φ(t).
5. **Ledger.** For each h: n_dates, n_rows; QLIKE mean differential, t, p; MSE differentials, scaled and levels.
   - The earnings-window split is descriptive.
   - Each refit's coefficients and in-sample R² go to `fits.jsonl`.

### 6.2 H-S1 (`study_hs1.py`, protocol §5)
1. **Rows.** As in 6.1 (without N), with the `abs10` label from adjusted closes.
   - Session index = position in the S1 calendar, starting at 1.
   - Folds come from `research.splits.make_folds(n_sessions)`; anchors from `research.splits.is_anchor`.
   - Pilot-month rows are removed; the calendar is unchanged.
2. **Models.**
   - B1 = `research.features` ln rv_5, ln rv_20, ln rv_60.
   - B1S = B1 + `atm30` + (`atm30`_t − `atm30`_{t−5}).
   - B1SB and B1SW as protocol §5.6.
   - `StandardScaler` + `LogisticRegression(C=1.0, max_iter=1000)` per fold.
3. **Scores and gate.**
   - AUC on test anchors, pooled over folds.
   - Paired anchor-date bootstrap of ΔAUC: 10,000 resamples, seed 0. p = share ≤ 0.
   - Effective events from `research.scores.dependence`.
   - The gate as protocol §5.4.
   - Brier, calibration and top-5% hit rate from `research.scores`.

### 6.3 E1 and E3 (`study_e1e3.py`, protocol §6.8–§6.10)
1. **Returns.** Simple returns on Tiingo `adj_close`, with SPY as the market.
   - Market model over sessions [−250, −21] of day 0, excluding sessions within [−1, +2] of the stock's other events.
   - At least 150 sessions.
   - CAR = AR₀ + AR₁.
2. **E1.**
   - OLS with calendar-quarter dummies.
   - Two-way clustered errors (statsmodels, `cov_type="cluster"` with two group columns: firm, quarter).
   - Within-quarter R².
   - Per-company slopes for companies with at least 20 releases: median and IQR.
3. **E3.**
   - Per complete calendar quarter 2012Q1–2026Q1 with at least 30 events: b₁ from OLS of CAR on SUE and SURGE.
   - The test follows §5.22, trimming 0.20.

### 6.4 E2 (`study_e2.py`, protocol §6.11–§6.16)
- X, ΔTERM_resid and the OLS exactly as written there.
- **Permutation.** Shuffle SUE within the calendar quarter of day 0; 10,000 draws, seed 0. p = (1 + #{|c*| ≥ |c|}) / (1 + 10,000).
- **Placebo A** as §5.21.

### 6.5 Holm (`holm.py`, protocol §8)
- Reads the five p-values from the ledger lines carrying the current protocol commit.
- Applies Holm at 0.05 and appends one ledger line with the decisions.

---

## 7. The loop (Ralph)

1. **One iteration = one task.** `ralph.sh` runs the agent with `.ralph/PROMPT.md`. The agent does the first unchecked `[AGENT]` task of the current stage, then stops.
   - Grok runs with `--always-approve --sandbox strict`: no prompts, no network for commands, no reading or writing outside the repository folder.
   - Every package is pre-installed by the owner. The builder never runs pip.
2. **State lives in files, not in the chat:**
   - PLAN.md: tasks;
   - STATE.md: where things stand, decisions, deviations, open problems;
   - AGENTS.md: commands, rules, learnings.

   A new model resumes by reading those three.
3. **Tests are the backpressure.** A task is done only when `python -m pytest -q` passes. The loop script stops on a red test run.
4. **Stop conditions.** Each one is written to `.ralph/STOP`:
   - the next task is `[DAN]`;
   - the stage is done;
   - a question for the owner;
   - a conflict between documents.

   The owner removes the file to continue.

---

## 8. Git rules (builder)

- **Branch.** Branch `v2` only. Never `main`.
- **History.** Never rewrite history: no rebase, no amend of a pushed commit, no force push.
- **Commits.** One commit per task: `S<stage>.<task> <summary>`, made only when the tests pass. Do not push; the owner pushes.
- **Never commit:**
  - `.env`;
  - `data/*.duckdb*`;
  - `.ralph/STOP`, `.ralph/loop.log`;
  - anything under `data/` except `data/cik_manual.csv` and `data/ticker_alias.csv`.
- **Read-only.**
  - Never edit `docs/protocol_v2.md`.
  - Edit this file only for a typo, and log it in STATE.md.
  - PLAN.md, STATE.md and AGENTS.md are updated on every task.

---

## 9. GUI (`app/gui.py`, Streamlit + Plotly)

1. **Surface** (Stage 2):
   - **Controls.** Ticker; date slider over sessions with features.
   - **3D surface.** x = z on a grid −1.5 … 1.5, y = days to expiry of each valid fit, value = IV from that fit. NaN outside each fit's range: no interpolation drawn beyond the data.
   - **Smiles.** One chart per expiry: contract IVs as dots, the fitted curve as a line.
   - **Table.** Features and statuses.
2. **Panel map** (Stage 4):
   - **Choice.** A feature (`atm30`, `skew30`, `term`) or a flag (`usable`, `eligible`).
   - **Heatmap.** Tickers × dates, with a date range filter.
3. **Company** (Stage 4): `atm30`, `skew30` and `term` over time, with day-0 dates as vertical lines.
4. **Results** (Stage 7):
   - the ledger numbers per study;
   - H-V coefficient paths from `fits.jsonl`;
   - the Holm table.

**Rules:**
- **Read-only.** The GUI opens `research.duckdb` read-only.
- **No outcomes before the runs.** It shows no returns, realized variance, labels or CARs for a study before that study's ledger line exists.
- **Cache.** Queries are cached with `st.cache_data`.
- **Charts.** Figure-building functions are plain functions, tested without Streamlit.

---

## 10. Review rules (owner, 2026-12-21)

From the M1 code review (`claude/CODE_REVIEW_M1_d960af4.md` in the project). Every task follows them, and `docs/v2/REVIEW.md` checks them.

1. **No clock.** No `date.today()` chooses a data date. `datetime.now()` only for log timestamps. `--end` defaults to 2026-04-30. Test: a source scan.
2. **Failures.** One `job_log` row per unit, with status `ok`, `empty` or `error`. A job that ends with any `error` unit exits non-zero, after it has tried the other units. A database write error raises. No `except` returns an empty result. Test: a fake GET that returns 500.
3. **Retries.** `http` retries 429, 5xx and network errors with backoff, honours `Retry-After`, uses a retry budget set in `config.py`, and raises when the budget is spent. Every attempt is an `http_log` row.
4. **Reruns.** The contract listing uses `status=inactive` only. A rerun requests every unit that is not `ok`, including `empty` ones. A 200 with zero rows, or zero listed contracts, is `empty`, never `ok`. `checks gaps` lists `empty` and `error` units.
5. **Missing values.** A stored non-NULL value is never overwritten with NULL. Missing input gives NULL plus a status, never 0, a constant or a forward fill. No `fillna` under `v2/`.
6. **Timing.** `option_iv`, `smile_fit`, `surface_feature`, `coverage` and `panel_day` are built twice in a test: once from the full fixture and once with every row after a date t removed. Rows dated t or earlier must match. `smile_fit.dividend_in_window` is exempt: P§3.1 defines it from ex-dates after t, and it is only reported, so no feature, label, filter or study may read it (owner, 2026-12-22).
7. **Purge and gap.** Units are sessions, not calendar days. `src/model.py` PurgedKFold is not used. Label lengths: H-V 5 and 21 sessions, H-S1 5. H-S1 gap: 6 sessions. A test checks `PURGE_SESSIONS ≥ FORWARD_SESSIONS`, and `research/splits.py` uses `FORWARD_SESSIONS`. If that test fails on Stage 0 code, stop (§7.4).
8. **Tests and DDL.** Tests set no environment variables or keys. DDL lives only in `v2/sql/*.sql`. `python -m pytest -q` passes with an empty environment.
9. **Progress.** Every `pull_*` job prints a start line before its first request (units planned, already done, to pull), one line per unit it pulls (time, unit number out of the units to pull, the `job_log` args, the status, the rows received from the provider and the rows written to each raw table, plus rows deleted or dropped as holdout when there are any) and an end line (units by status, totals, minutes). Lines carry counts, unit names, times and `job_log` notes only: no data values, headers or keys. Each line is flushed at once, so a piped log shows it. Test: captured output on fixtures. The same events go to `data/progress.jsonl` (git-ignored), one JSON line each, and the download dashboard reads only that file (owner, 2026-12-22).
10. **Symbol changes.** A Tiingo return is never computed across two query symbols. On the first session of a new `ticker_alias` segment the return is NULL. FOX moves from Twenty-First Century Fox to Fox Corp on 2019-03-19: a return across that date compares two companies (owner, 2026-12-22).

Holdout in raw: no download stores a row dated after 2026-04-30 (§0.4 rule 3). Rates rows after that date are dropped before storing. A filing or document is stored only with an acceptance date on or before 2026-04-30, and a fact only with a filed date on or before it. Events keep day 0 on or before 2026-04-29 (P§6.1). Contract listing metadata (expiry dates) is exempt.

## Appendix A. Endpoints and response shapes for fixtures

Source: provider documentation and the 2026-12-16 probe (`claude/NOTE_OPTION_DATA_SOURCES.md`). Values in the examples are illustrative. The shapes were not confirmed by a live call while this file was written. The pilot (S2.9) and the first full run confirm them. If a real response differs, the owner records it in STATE.md, and the builder fixes the parser and the fixture together.

**Base URLs** (`v2/config.py`):
- `ALPACA_TRADING = "https://paper-api.alpaca.markets"`
- `ALPACA_DATA = "https://data.alpaca.markets"`
- `TIINGO = "https://api.tiingo.com"`
- `SEC_DATA = "https://data.sec.gov"`
- `SEC_WWW = "https://www.sec.gov"`
- `TREASURY_URL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}"`

**Alpaca headers:** `APCA-API-KEY-ID`, `APCA-API-SECRET-KEY`.

**Alpaca option contracts:** `GET /v2/options/contracts`
```json
{"option_contracts": [{"symbol": "AAPL240315C00170000", "status": "inactive",
  "expiration_date": "2024-03-15", "root_symbol": "AAPL", "underlying_symbol": "AAPL",
  "type": "call", "style": "american", "strike_price": "170", "size": "100",
  "open_interest": "1234", "open_interest_date": "2024-03-14"}],
 "next_page_token": null}
```

**Alpaca option bars:** `GET /v1beta1/options/bars`. Stock bars (`/v2/stocks/bars`) have the same shape, keyed by stock symbol.
```json
{"bars": {"AAPL240315C00170000": [{"t": "2024-03-01T05:00:00Z", "o": 2.1, "h": 2.6,
  "l": 2.0, "c": 2.5, "v": 1520, "n": 310, "vw": 2.33}]},
 "next_page_token": null}
```

**Tiingo daily:** `GET /tiingo/daily/{ticker}/prices?startDate=2011-01-01&endDate=2026-04-30`, header `Authorization: Token <key>`.
```json
[{"date": "2024-06-10T00:00:00.000Z", "open": 120.37, "high": 123.1, "low": 117.01,
  "close": 121.79, "volume": 314162700, "adjOpen": 120.35, "adjHigh": 123.08,
  "adjLow": 116.99, "adjClose": 121.77, "adjVolume": 314162700, "divCash": 0.0,
  "splitFactor": 10.0}]
```

**SEC tickers:** `GET {SEC_WWW}/files/company_tickers.json`
```json
{"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}}
```

**SEC submissions:** `GET {SEC_DATA}/submissions/CIK0000320193.json`
- Older filings are in each `filings.files[].name`, fetched from `{SEC_DATA}/submissions/<name>`. Those files have the same arrays at the top level.

```json
{"cik": "320193", "filings": {
  "recent": {"accessionNumber": ["0000320193-24-000006"], "filingDate": ["2024-02-01"],
             "reportDate": ["2024-02-01"], "acceptanceDateTime": ["2024-02-01T21:30:55.000Z"],
             "form": ["8-K"], "items": ["2.02,9.01"], "primaryDocument": ["aapl-20240201.htm"]},
  "files": [{"name": "CIK0000320193-submissions-001.json"}]}}
```

**SEC full submission text:** `GET {SEC_WWW}/Archives/edgar/data/320193/000032019324000006/0000320193-24-000006.txt`
```
<SEC-HEADER>0000320193-24-000006.hdr.sgml : 20240201
<ACCEPTANCE-DATETIME>20240201163055
...
<DOCUMENT>
<TYPE>EX-99.1
<SEQUENCE>2
<FILENAME>a8-kex991.htm
<TEXT>
<html>... Apple reports first quarter results ... February 1, 2024 ...</html>
</TEXT>
</DOCUMENT>
```

**SEC company facts:** `GET {SEC_DATA}/api/xbrl/companyfacts/CIK0000320193.json`
```json
{"cik": 320193, "facts": {"us-gaap": {"EarningsPerShareDiluted": {"units": {"USD/shares": [
  {"start": "2023-10-01", "end": "2023-12-30", "val": 2.18, "accn": "0000320193-24-000012",
   "fy": 2024, "fp": "Q1", "form": "10-Q", "filed": "2024-02-02"}]}}}}}
```

**Treasury CSV:** header `Date,1 Mo,2 Mo,3 Mo,4 Mo,6 Mo,1 Yr,...`, dates as `MM/DD/YYYY`. Read the `3 Mo` column by name, because the set of columns changed over the years.
