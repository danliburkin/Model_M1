# STATE (live)

The builder rewrites "Now", "Last task" and "Next" on every task, and appends to the other sections.
Keep this file under ~150 lines; move old "Last task" entries into "History" as one line each.

## How to resume (any LLM, any tool)
1. Read, in order: this file, `docs/v2/PLAN.md`, `AGENTS.md`, `.ralph/PROMPT.md`.
2. Binding rules: `docs/protocol_v2.md`. Its commit is `git log -1 --format=%H -- docs/protocol_v2.md`. Spec: `docs/v2/BUILD.md`.
3. If `.ralph/STOP` exists, read it. A `[DAN]` task or a question is waiting for the owner. Do not continue until he removes it.
4. Otherwise do the first unchecked `[AGENT]` task of the current stage, following `.ralph/PROMPT.md`.

## Now
- Stage: 3.
- S3.0a is done. `pull_options` resumes by underlying, expiry, start and end. A February ok row does not skip a wider window.

## Last task
- 2026-12-19: S3.0a. Option resume keys `job_log` by underlying, expiry, start and end. An old row without a window never matches. A refetch deletes that pair's bars in the window, then inserts. Files: `v2/pull_options.py`, `v2/option_batch.py`, `v2/option_expiry.py`, `tests/test_pull_options.py`, `tests/test_option_expiry.py`, `docs/v2/PLAN.md`, `docs/v2/STATE.md`, `AGENTS.md`. Tests: 242 passed.

## Next
- S3.0 [AGENT]. `checks cik-candidates` writes `docs/v2/checks/cik_candidates.md` for each unmapped member symbol. Then STOP for S3.0b.

## Test status
- 2026-12-19: `python -m pytest -q` — 242 passed, 21 warnings. The warnings are the known scikit-learn `LogisticRegression(C=...)` deprecation and joblib falling back to serial mode in the sandbox.

## Decisions (builder level, beyond BUILD.md §5)
- Distribution name `model-m1`, version `2.0.0`. §2.1 lists the stack and does not name the distribution.
- setuptools is the build backend so RUNBOOK `pip install -e ".[dev]"` installs packages `v2`, `app` and `research`. The code does not import setuptools.
- pytest is the `dev` extra. §2.1 libraries are the main dependencies, unpinned except the two pins in §2.1.
- v1 dependencies (polygon, yfinance, fredapi, beautifulsoup4, py_vollib, lightgbm, shap, rich, pytest-cov, ruff) are not in §2.1, so they are no longer listed. Pip was not run.
- SQL types BUILD does not name: prices, volumes, yields and fact values are DOUBLE; trades, `n_items`, `rows_written` and every `cik` are BIGINT; clock columns are TIMESTAMP; text is VARCHAR. Volume is DOUBLE so an adjusted Tiingo volume is not cut off.
- `adjustment`, option `type`, `cik_map.origin` and `sec_filing.form` are NOT NULL plus a CHECK for the values named in §1.1. A CHECK alone would still allow NULL.
- `http_log` and `job_log` have no primary key (§1.1 marks them "—"). Each request or run is a new row.
- `MEMBERSHIP_PACKAGE_COMMIT` is the full hash from BUILD §2.1. The protocol cites the prefix `4ce8525`.
- `SYNTHETIC_TOLERANCE` is 0.001. The protocol says 0.1 vol point; features are decimals (BUILD §5.19) and PLAN S2.6 says 0.001.
- `HTTP_MAX_TRIES` = 4 and `HTTP_WAIT_429_S` = 60 are the S0.5 numbers. No wait after a 5xx is stated, so none is stored.
- Stage 0's `HOLDOUT_START` in `research/panel.py` stays put. `config.HOLDOUT_START` is the same date, and a test checks that.
- `get_json` and `get_text` also take `con`, `sleep` and `clock`. `clock` returns a naive UTC datetime. A test's `sleep` advances that clock.
- Pacing is per `source`, from one request start to the next. The first call of a source does not wait.
- A 429 that will be retried sleeps `HTTP_WAIT_429_S`, and the next try still obeys `pace_s`, so the gap is the longer of the two. Other 4xx are not retried. A `requests.RequestException` is logged with NULL status and is not retried. After 4 tries the call raises `RuntimeError`. There is no custom exception class.
- `http_log` is a plain INSERT, one row per try. The logged URL drops the fragment and any query name containing key, token, secret, password or authorization, and replaces secret header values of length 8 or more with `REDACTED`. The outgoing request still sends the key. `User-Agent` is not a secret.
- `n_items` is the list length, the `option_contracts` length, or the number of rows under `bars`. Any other JSON object counts as 1. Text counts as 1, or 0 when empty. Unparseable JSON logs NULL.
- `HTTP_TIMEOUT_S` is 60. BUILD states no timeout.
- `code_commit` is `git rev-parse HEAD`. Protocol §10 gives the git command only for the protocol commit.
- `record(con, results, drop_counts)` builds one line. Keys: `protocol_commit`, `code_commit`, `snapshot`, `results`, `drop_counts` (reason → count, `{}` when omitted).
- `snapshot` lists base tables in schema `main`, not views. `last_date` is the latest calendar date among DATE and TIMESTAMP columns, or null. Text columns such as `acceptance_json` are not parsed.
- `append` writes one compact JSON line and does not read the file. The same function writes `fits.jsonl`. A non-finite float becomes null. Any other non-JSON value raises `TypeError`. `research/run_stage0.py` keeps its own writer so the Stage 0 line stays unchanged.
- `get_calendar` is called with `SESSION_START` and `SESSION_END`. The library default window is today minus 20 years through today plus 1 year, so a later run would otherwise drop 2010.
- `prev_date` and `next_date` are the previous and next stored sessions. The first row's `prev_date` and the last row's `next_date` are NULL. A date outside 2010-01-04 → 2026-04-30, including the holdout, is not stored.
- A run removes session dates that are not in that calendar, then `INSERT OR REPLACE`. `calendar_job` does not call `http`. `job_log` gets one row per run: `args` is `start=2010-01-04 end=2026-04-30`, `status` is `ok` or `error`, `rows_written` is the session count (0 on error), times are naive UTC, and `note` is the error text or NULL.
- The membership spot-check row is the first package change of each calendar year 2012–2026. Protocol §1.2 requires one change per year and does not say which. 2026's first change only adds VSNT on 2026-01-05; the package removes VSNT on 2026-01-09. The row stays the first change.
- SEC `company_tickers.json` has no dates. Each ticker is stored from `MEMBER_START` with `valid_to` NULL, `origin` `sec_tickers`, `company` from `title`, and `cik` from `cik_str`. The ticker is stripped and uppercased. A repeated ticker keeps the last row.
- Manual dates are `YYYY-MM-DD`. A blank `valid_to` is NULL. `note` is not a `cik_map` column, so it stays in the CSV. A manual range replaces SEC coverage on those calendar days, and the SEC row is cut around it. A ticker that is only in the manual file is stored as written. Overlapping manual ranges for one ticker raise, and `cik_map` is left as it was.
- A run deletes `cik_map`, then inserts the resolved rows. `member_day` must already have rows. An empty table, or an empty `SEC_USER_AGENT`, raises before the request and does not delete `cik_map`. Unmapped means a member symbol with at least one membership day outside every stored range. Those symbols are printed one per line, sorted. No line means every membership day has a CIK.
- `data/ticker_alias.csv` is a header-only template (`member_symbol`, `source`, `valid_from`, `query_symbol`, `valid_to`, `note`). `ciks` does not load it.
- The CIK request is `GET {SEC_WWW}/files/company_tickers.json` with header `User-Agent` from `SEC_USER_AGENT`, source `sec`, pace `SEC_PACE_S`. `main()` loads dotenv. The value is not printed.
- DuckDB 1.1.3 still enforces a primary key that was deleted in the same transaction, so the `cik_map` DELETE and INSERT each commit. If the INSERT fails, the table can be empty until the next successful run. A bad manual file is rejected before that DELETE.
- `checks membership` reads the package change list, so the effective date is the package date and the file can be written before `member_day` exists. A rerun keeps a Nasdaq announcement already written for the same year and effective date.
- `members` reads sessions from `session`. RUNBOOK runs `calendar_job` first. An empty window raises and does not delete `member_day`. The rows load in one INSERT from a DataFrame: DuckDB 1.1.3 `executemany` of this table takes about a minute, and a frame column of dtype `str` is rejected.
- Stock `--start` and `--end` default to 2023-01-01 and 2026-04-30. The flags match F3.6: `--tickers` or `--universe s1` (members on any session in the window, plus QQQ and SPY). Explicit tickers are not expanded.
- The stock feed is `sip` (`ALPACA_STOCK_FEED`), the feed F2 requests. `ALPACA_PACE_S` is 0 because F4 states no Alpaca wait. A 429 still waits 60 s.
- `GET {ALPACA_DATA}/v2/stocks/bars` uses `timeframe=1Day`, `limit` `PAGE_LIMIT` (10000), and `adjustment` `raw` then `all`. The next request's `page_token` is the previous `next_page_token`. At most `BAR_BATCH` (100) symbols share a request.
- A bar's session date is the `America/New_York` date of `t`. A bar outside the segment is not stored. The stored ticker is the member symbol.
- Alias source `alpaca` (the CSV source is lowercased; symbols are uppercased) is the query symbol on those dates. A day with no row uses the member symbol. The CSV replaces all of `ticker_alias`, every source. A blank `valid_to` is open. Overlapping rows for one member and source raise before the DELETE. Empty Alpaca keys raise before that DELETE.
- Resume is one `job_log` row per ticker, query, adjustment, start and end. Status `ok` is skipped, including a segment Alpaca returned with no bars (`rows_written` 0). Status `error` is tried again. A refetch deletes that segment, then inserts. A window that touches the holdout, or a start after the end, raises before any request.
- Tiingo asks for `PRICE_HISTORY_START` through `LAST_INCLUDED_DATE`. F5 gives no `--start` or `--end`. `--universe s2` is members on any session from `S2_MEMBER_START` through `MEMBER_END`, plus QQQ and SPY. Explicit tickers are not expanded.
- The stored date is the UTC calendar date of Tiingo's `date`. Appendix A stamps the session at midnight UTC (`2024-06-10T00:00:00.000Z` is 2024-06-10). A New York conversion would store the previous day.
- Price-check words are PASS, FAIL and EXPLAIN. EXPLAIN is a volume median outside 0.7–1.3 but not below 0.15, or fewer than 10 ratios. A missing session is not the single-exchange FAIL. The median of 10 values is the average of the 5th and 6th.
- A raw close ratio jumps when it is within 15% of 10 (`SPLIT_MOVE_BAND`). An adjusted ratio is continuous when it is within 15% of 1. Tiingo `split_factor` on 2024-06-10 must be within 1e-6 of 10. Alpaca's implied factor is the raw ratio divided by the adjusted ratio, and it uses the same 15% band. The previous session is the XNYS day before 2024-06-10, which is 2024-06-07. Volume uses Alpaca raw `v` and Tiingo `volume`.
- Superseded 2026-12-18 by S1.7. An earlier reading passed a CELG history whose latest date was 2019-11-19, 2019-11-20 or 2019-11-21. That window no longer applies.
- CELG's last session is 2019-11-20 (Nasdaq alert ECA2019-65, PLAN S1.7). PASS needs at least 100 rows and a row on that date. Later dates are listed once, sorted, as `Stray row after 2019-11-20: ...` (`rows` when there are several). A rewrite copies each line that starts with `EXPLAIN (owner` to just after the Status line of the same `## ` heading. A note under a heading this run does not write is dropped.
- The feed check is one `adjustment=raw` request for AAPL on 2026-04-30 with `feed=sip`. Any HTTP error or a missing bar is FAIL, and the file quotes protocol §2.3. A CELG FAIL quotes protocol §1.3.
- Source `tiingo` in `ticker_alias` is the query symbol on those dates; the stored ticker is the member. With no alias there is one request. Resume is one `job_log` row per ticker, query, start and end. Status `ok` is skipped, including a response with no rows. Status `error` is tried again. A refetch deletes that segment, then inserts. The header is `Authorization: Token <key>`. An empty key raises before the alias DELETE. A bad alias file raises before that DELETE.
- 2026-12-18 (owner, after seeing the check): CELG treated as covered. Tiingo has CELG through its last trading date 2019-11-20, plus one stray row on 2019-11-22. S2 stays point-in-time; no survivor fallback. Do not rerun `checks prices` until its CELG rule matches protocol §2.4.3. S1.7 is that match. The builder does not rerun the check. The owner may.
- 2026-12-18 (owner, membership spot-check, docs/v2/checks/membership.md): one mismatch. The package moves LMCA out and STRZA in on 2013-01-15; the companies traded under the new symbols from 2013-01-14. Kept as pinned (one member, one session); no override.
- 2026-12-18 (owner): the package keys members by ticker, so one ticker can name different securities on different dates: LMCA (old Liberty Media until 2013-01-11; the spun-off Liberty Media later), FOXA and FOX (Twenty-First Century Fox until 2019-03-18; Fox Corporation from 2019-03-19), GOOG (Class A until 2014-04-02; Class C from 2014-04-03). LMCA and FOX join the reused-ticker list for S3.2. S3.0 to S3.2 must map member tickers to securities by date.
- 2026-12-18 (owner): VSNT (2026-01-05) is consistent with Versant's 8-K and the Nasdaq-100 spin-off rule; no Nasdaq notice found. Accepted: four sessions as a member.
- 2026-12-19 (owner, S2.9, after the pilot): proceed with the P§3 numbers unchanged. Pilot (`docs/v2/checks/pilot.md`): AAPL, MSFT, NVDA, QQQ and SPY usable on 18 of 19 sessions; the median member TEAM on 0 of 19 (too few points under `MIN_TRADES` = 10, and no_bracket on 18 sessions). The one pilot-based change to P§3 (P§3.6, P§9) is decided at S4.3 from the full coverage table, before any S1 or S3 outcome, only to restore coverage, citing these pilot figures. The Surface page is checked at S4.3 with all names.
- 2026-12-19 (owner): `pull_options` resume ignores the date window (see the S2.1 resume line above), so a full download would skip every underlying and expiry the pilot fetched and keep only February 2025 for them. S3.0a fixed it.
- Option drop reasons, first failure only, in F3.3 order: `symbol`, `root_symbol`, `size`, `strike`. A strike is on the $0.50 grid when its cent price is within `STRIKE_CENT_TOLERANCE` (1e-4) of a multiple of 50. `call` and `put` are stored as `C` and `P`. `style` is not a filter. The stored underlying is the requested symbol. `expiration_date` must equal that expiry or the pair raises. Symbol and root are uppercased.
- Expiries come from the XNYS calendar (`sessions_covering`), including dates after 2026-04-30, and are not written into `session`. The list is clipped to `EXPIRY_FIRST`..`EXPIRY_LAST` and to [start + 7 days, end + 120 days]. Those 7 and 120 are `OPTION_LIST_LAG_DAYS`, `OPTION_LIST_LEAD_DAYS` and `OPTION_BAR_LOOKBACK_DAYS`, not `MIN_DAYS` or `MAX_DAYS`. Bars are clipped to the command window, `OPTION_START`..`OPTION_END`, and [E − 120 days, E − 1 day].
- Superseded 2026-12-19 by S3.0a. Resume skips an ok `job_log` row `underlying=<U> expiry=<E>`. The date window is not part of the key. `rows_written` is the number of option bars. This job does not read `ticker_alias` and does not send `feed` or `adjustment`. Contract and bar pages both send `page_token` set to the previous `next_page_token`. Status is `inactive`. Pace is `ALPACA_PACE_S` (0).
- Resume skips an ok `job_log` row `underlying=<U> expiry=<E> start=<start> end=<end>`. An old row without a window never matches. A refetch deletes that pair's bars in `[start, end]`, then inserts. A contract absent from the new list with no remaining bar is removed. `rows_written` is the bars written. This job does not read `ticker_alias` and does not send `feed` or `adjustment`. Pages send `page_token` from the previous `next_page_token`. Status is `inactive`. Pace is `ALPACA_PACE_S` (0).
- `sessions_covering` reads the calendar's own sessions, so a closed start such as 2023-12-25 does not raise. `session_dates` is unchanged and still requires its endpoints to lie inside that calendar.
- F6 states no Treasury wait, so `TREASURY_PACE_S` is 0. A 429 still waits 60 s. There is no API key and no User-Agent, and `main()` does not load dotenv.
- The CSV is read by the header names `Date` and `3 Mo`. Extra tenors are ignored. Quotes and a leading BOM are accepted. A date must be `MM/DD/YYYY` and must fall in the requested year. The last copy of a date wins. `bill_3m` stays the published percent; r = 2·ln(1 + y/200) is §5.6 and is not applied here. A blank, `N/A`, or any non-finite `3 Mo` raises `RuntimeError` (`format differs`). That is the F6 stop when the live file is not the Appendix A shape.
- Resume is one `job_log` row per year, `args` `year=YYYY`. Status `ok` is skipped, including a header with no data rows. Status `error` is tried again. The parse runs before the delete, so a bad file leaves the stored year in place. The delete and the `INSERT OR REPLACE` are separate statements. If the insert fails, that year is empty until the next successful pull.
- `--years` is required. A year outside 2023-2026, or a repeated year, raises before any request.
- A date on or after 2026-05-01 in the 2026 CSV is stored in raw `treasury_curve`. Export (S2.3, §1.2) copies only rows before that date.
- Export deletes `research.duckdb` and its `.wal`, then creates the file again. It prints `rows` and `last_date` per base table and does not write `job_log`. `http_log` and `job_log` are not copied.
- A `session` `prev_date` or `next_date` on or after the holdout is stored as NULL, so 2026-04-30 remains. `ticker_alias` and `cik_map` with `valid_from` before the holdout are copied; a `valid_to` on or after it is cut to 2026-04-30; a blank `valid_to` stays NULL.
- `option_bar` copies every bar before the holdout. `option_contract` is copied only when `kept` is true and a copied bar exists. `expiry` may be after 2026-04-30, so that table's printed last date can be the expiry.
- `sec_filing` needs the UTC date in the first 10 characters of `acceptance_json` before the holdout, and `filing_date` and `report_date` null or before it. `sec_document` uses the New York date in the first 8 digits of `acceptance_header`. `sec_fact` needs `filed`, `start_date` and `end_date` all before the holdout. Unparsed acceptance is left out.
- `stock_day` is one row per ticker and session with a raw or adjusted bar. Raw close, VWAP and volume come from `raw`. Adjusted close comes from `all`. `dollar_volume` is VWAP × volume. `log_return` is ln(adj_close / the previous session's adj_close), and is null when either close is missing or not positive.
- `dividend_yield.q` sums `div_cash` on ex-dates in (t − 365 calendar days, t], each divided by the product of later `split_factor` values through t, then divides by the raw session VWAP. A factor that is null, not positive, or 1 is not a split. A split on the ex-date is not applied. No dividend gives q = 0. A missing or non-positive VWAP gives no row.
- `panel_day` is `member_day` from `OPTION_START` through `OPTION_END`, with surface features, coverage, `member` true, and `is_day0` when a kept event has that `day0`. `eps_from_annual` is BOOLEAN.
- `bs` kind is `C` or `P`. Any other string raises ValueError. BUILD names `kind`; the option table stores those two letters.
- `forward(spot, t_years, r, q)` is F = S·e^((r−q)T). BUILD names the function and §5.8 gives the formula, not the parameter order.
- The standard normal CDF is `math.erf`. BUILD names `brentq` and does not name the CDF.
- A price equal to the model price at 0.01 or at 5 returns that end. A price outside those two model prices returns None.
- A bar that fails trades, then VWAP, then K/S, or is not strictly OTM, is not stored. `option_iv.status` is NULL when a vol exists and `no_solution` when the bracket has no root. A strike equal to the forward is not stored.
- A smile is used only when its status is NULL. `bad_fit` is a ≤ 0, decided before the side counts. A zero-volume point still counts toward the sides and the k range. A negative volume, or weights that sum to 0, is `too_few_points` and is not fitted. A null volume is treated as 0.
- Feature status is `no_bracket` when any of ATM30, the two 30-day wings or ATM60 has no time bracket. Otherwise it is `outside_fit` when any of those reads is outside [k_min, k_max] or the total variance is not positive. Features that did resolve are kept. Days equal to the target use that one fit.
- Eligible counts usable sessions among the previous 60 S1 sessions, not including t. Those sessions are `session` dates from `OPTION_START` through `OPTION_END`. A day with no feature row is not usable. Usable needs ATM30, SKEW30 and TERM. QQQ and SPY are not forced ineligible. Each run deletes `coverage` and rebuilds it from every feature row.
- No positive raw VWAP, no `dividend_yield` row, or no Treasury bill on or before t skips the bar. A bill at or below −200 is skipped. r = 2·ln(1 + y/200) uses the latest stored bill on or before t.
- `dividend_in_window` is an ex-date in (t, expiry] whose `div_cash` is not null and not zero.
- Synthetic chains use spot 100, r = 0 and q = 0, so the forward equals the spot, and every contract has volume 1. Strikes run from 88 to 112 in steps of 2. Expiries are exactly 30 and 60 calendar days, so each feature is read from one fit. The 60-day smile keeps b and c and adds SYNTHETIC_TERM to the level. Price noise multiplies the model price by a uniform factor from 1−ε up to but not including 1+ε. Each smile and each noise level restarts numpy Generator seed 0. Error is recovered minus true. The report gives the sample standard deviation and percentiles 5, 25, 50, 75 and 95 over 400 draws. A NULL feature is counted as failed and left out of that distribution.
- `pilot-pick` reads raw `member_day` and raw Alpaca bars, because RUNBOOK runs it before export. `checks pilot` reads research. January dollar volume is raw VWAP × volume on sessions from 2025-01-01 through 2025-01-31. No bar counts as 0. Ties break by ticker. The index is floor(n/2). Usable share is `coverage` over the pilot sessions; a day with no coverage row is not usable. A NULL feature status is shown as kept. Bar drops follow `bar_skip` (days, market, trades, vwap, strike, otm). `no_solution` is read from `option_iv`. Contract drops are `kept = false` with expiry from the pilot start plus 7 days through the pilot end plus 120 days. An `EXPLAIN (owner` line is kept.
- `SURFACE_Z_STEP` is 0.1 and `SMILE_CURVE_POINTS` is 41. BUILD §9.1 names the z window and not the step. The smile x-axis is k = ln(K/F). The line is a + b·k + c·k² from k_min to k_max. A NULL status is shown as kept. The table is ATM30, SKEW30, TERM, ATM60 and status. The slider starts on the latest feature session. A rejected smile is still a chart. The 3D chart uses only kept smiles. Queries stay cached for the Streamlit session; restart the app after a new surface run. The page does not show returns, realized variance, labels or CARs.

## Deviations from BUILD.md or the protocol
- BUILD §2.2 sketches `get_json(url, params, headers, source, pace_s, get=requests.get)` without `con`, `sleep` or `clock`. Those arguments write `http_log` and let tests pace on a fake clock.
- BUILD §2.2 names `protocol_commit`, `code_commit`, `snapshot` and `append`. `record` is added so one call fills the protocol §10 line.
- BUILD §7 lists "the stage is done" as a `.ralph/STOP` reason. PLAN S0.8 says "No STOP: continue with Stage 1", so this run advances the current stage to 1 and does not write a stop file.
- F3.6 names command-line date defaults of 2024-01-02 and 2026-04-30. Stock defaults are 2023-01-01 and 2026-04-30 because F4 states those symbol dates. The flag names are the ones F3.6 uses.
- F5 says one request per symbol. A `tiingo` alias is one request per query segment, so a renamed symbol is not asked for under one name for the whole window. RUNBOOK §6.3 fills `ticker_alias.csv` and reruns the pull.
- Protocol §2.4 names `docs/price_source_check.md` and says to save each response. The check file is `docs/v2/checks/prices.md` (BUILD F2, PLAN, RUNBOOK). Each request is listed as the URL without a key, the status and the row count (F2.5). The response body is not copied in.
- RUNBOOK §6.1 says the price command writes three checks. F2 also lists the feed, so `prices.md` has four.
- Protocol §2.4.3 requires CELG history up to its last session in 2019 and does not mention a later row. PLAN S1.7 PASSes when 2019-11-20 is present and lists later rows as stray.
- F6 says store `3 Mo` per date and does not mention the holdout. Dates on or after 2026-05-01 are stored in raw `treasury_curve`. Protocol §0 keeps them out of tables used for fitting, scoring or inspection; BUILD §1.2 drops them at export.
- BUILD §9.1 asks for a 3D surface. One kept smile has no second expiry, so that day is a 3D line with gaps outside the fit. Two or more kept smiles are a surface.
- BUILD F3.5 stores one `job_log` row per (U, E) and a rerun skips ok pairs. PLAN S3.0a keys that row by the command start and end as well, so a February pilot row does not skip the full download.

## Open problems and questions for the owner
- (none yet)

## Stage summaries
- Stage 2 (pilot), 2026-12-19. What exists: option contracts and bars (S2.1), Treasury 3-month yields (S2.2), the research copy (S2.3), Black–Scholes price and implied vol (S2.4), surface features and coverage (S2.5), the synthetic test (S2.6), the pilot checks (S2.7) and the Surface page (S2.8). How to run: RUNBOOK §6.2. Known limits: the median member TEAM had no usable pilot session (owner decision 2026-12-19); option resume ignores the date window until S3.0a. Tests: 239 passed.
- Stage 1 (sources and checks), 2026-12-18. What exists: `member_day` (`python -m v2.members`); `cik_map` (`python -m v2.ciks`, templates `data/cik_manual.csv` and `data/ticker_alias.csv`); `alpaca_stock_bar` (`python -m v2.pull_stocks`); `tiingo_daily` (`python -m v2.pull_tiingo`); `python -m v2.checks membership` and `python -m v2.checks prices`. How to run: `source .venv/bin/activate`, then `python -m pytest -q`. The owner runs RUNBOOK §6.1. Known limits: sessions end 2026-04-30, so the holdout is not stored. `cik_manual.csv` is still the template (CIK gaps are S3.0). `ticker_alias.csv` is header-only. The membership spot-check keeps the 2013-01-15 LMCA/STRZA row as pinned. `docs/v2/checks/prices.md` is still the S1.6 run, with CELG FAIL under the old window and the owner's EXPLAIN line. The code now PASSes a row on 2019-11-20 and lists 2019-11-22 as stray; the owner refreshes the file with `python -m v2.checks prices`, and that rewrite keeps the EXPLAIN line. No options, rates, export or surface yet. Tests: 140 passed.
- Stage 0 (setup), 2026-12-18. What exists: `pyproject.toml` (distribution `model-m1` 2.0.0; packages `v2`, `app`, `research`); `v2/config.py`; `v2/db.py` with `v2/sql/raw_schema.sql`; `v2/http.py` (`get_json`, `get_text`, `http_log`); `v2/ledger.py` (`record`, `append`, snapshot of base tables); `v2/calendar_job.py` (XNYS rows in `session` plus one `job_log` row). The README section "v2: how to run" points at RUNBOOK. How to run: `source .venv/bin/activate`, then `python -m pytest -q`. The owner runs `python -m v2.calendar_job` (no date arguments; the window is 2010-01-04 through 2026-04-30), which writes `data/raw.duckdb`. Known limits: no membership, CIK map, downloads, research schema, surface, studies or GUI yet. Sessions stop at 2026-04-30, so the holdout is not stored; 2025-04-18 is absent; the first `prev_date` and the last `next_date` are NULL. Applying `raw_schema.sql` again does not alter a table that already exists. HTTP tries at most 4 times, waits 60 s on 429, and adds no extra wait after a 5xx. Tests: 43 passed. The scikit-learn `LogisticRegression(C=...)` warning and joblib's serial fallback in the sandbox are expected.

## History
- 2026-12-17 Bootstrap files written by Claude (BUILD, PLAN, STATE, AGENTS, prompt, ralph.sh, RUNBOOK, protocol draft).
- 2026-12-18 S0.3: `pyproject.toml` for the v2 stack, README run section, `v2` and `app` package inits. 10 tests passed.
- 2026-12-18 S0.4: `v2/config.py`, `v2/db.py` and `v2/sql/raw_schema.sql`. 20 tests passed.
- 2026-12-18 S0.5: `v2/http.py` pacing, retries, and `http_log` without keys. 33 tests passed.
- 2026-12-18 S0.6: `v2/ledger.py` appends one JSON line and does not rewrite earlier lines. 37 tests passed.
- 2026-12-18 S0.7: `v2/calendar_job.py` writes XNYS sessions from 2010-01-04 through 2026-04-30. 43 tests passed.
- 2026-12-18 S0.8: Stage 0 summary. Current stage set to 1. No code change. 43 tests passed.
- 2026-12-18 S1.1: `member_day` for each session 2011-01-03 through 2026-04-30, and `checks membership` writes the 15 yearly changes. 50 tests passed.
- 2026-12-18 S1.2: `cik_map` from SEC `company_tickers.json` plus `data/cik_manual.csv`; unmapped member symbols are printed. 59 tests passed.
- 2026-12-18 S1.3: `pull_stocks` writes `alpaca_stock_bar` with pages, New York dates, aliases and resume. 87 tests passed.
- 2026-12-18 S1.4: `pull_tiingo` writes `tiingo_daily` with aliases, UTC dates and resume. 112 tests passed.
- 2026-12-18 S1.5: `checks prices` writes `docs/v2/checks/prices.md`. 137 passed.
- 2026-12-18 S1.7: CELG passes when 2019-11-20 is present; a later date is a stray row. Stage 1 summary. Current stage set to 2. 140 passed.
- 2026-12-18 S2.1: `pull_options` writes `option_contract` and `option_bar`. April 2025 expiry is 2025-04-17. 157 passed.
- 2026-12-18 S2.2: `pull_rates` stores the Treasury `3 Mo` yield in `treasury_curve`. 175 passed.
- 2026-12-18 S2.3: `export` rebuilds `research.duckdb` from raw rows before 2026-05-01, then `stock_day`, `dividend_yield` and `panel_day`. 185 passed.
- 2026-12-18 S2.4: `bs` prices a European call or put and inverts it. 190 passed.
- 2026-12-18 S2.5: surface writes option_iv, smile_fit, surface_feature and coverage. 203 passed.
- 2026-12-18 S2.6: synthetic recovery within 0.001, and the noise report. 211 passed.
- 2026-12-18 S2.7: pilot-pick ranks the median member; checks pilot writes pilot.md. 228 passed.
- 2026-12-19 S2.8: Surface page with ticker, session slider, 3D IV, smile charts and the feature table. 239 passed. S2.9: owner proceeded; coverage decision moved to S4.3.
