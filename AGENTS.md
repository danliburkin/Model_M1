# AGENTS.md: how to work in this repository (v2)

Read first: `docs/v2/STATE.md`, then `docs/v2/PLAN.md`. Spec: `docs/v2/BUILD.md`. Binding rules: `docs/protocol_v2.md`.

## Commands
- Activate: `source .venv/bin/activate`
- Packages: pre-installed in `.venv` by the owner. The loop runs in Grok's `strict` sandbox: no network for commands, no reading or writing outside this folder. Never run pip. A missing package goes to STATE.md "Open problems", then stop.
- Imports: `python -m pytest -q` from the repository root finds `v2`, `app` and `research` without an install.
- All tests: `python -m pytest -q`
- One file: `python -m pytest -q tests/test_surface.py`
- A job: `python -m v2.<module> [args]`. Jobs that download or read real data are run by the owner only.
- GUI: `streamlit run app/gui.py`

## Code rules (the owner is new to Python and has 15 years of PL/SQL)
- **SQL vs Python.** SQL files in `v2/sql/` do joins, filters, windows and panel views. Python does HTTP, Black–Scholes, fits and regressions.
- **Plain functions.**
  - `@dataclass` only for records.
  - No inheritance, async, metaprogramming or ORM.
  - No decorators except `st.cache_data` in the GUI.
- **Jobs.**
  - One job per file, with `main()` and `if __name__ == "__main__": main()`.
  - Arguments via `argparse`, with plain names (`--tickers`, `--start`, `--end`).
- **Size.** Files under ~200 lines, functions under ~40. Split a file before it grows past that.
- **Names, comments, hints.** Names say what things are. Comments only for non-obvious finance or maths. Type hints on signatures only.
- **Constants and dependencies.**
  - Every constant lives in `v2/config.py`.
  - Dependencies are only those in `pyproject.toml`. A new one needs the owner (STATE.md, Open problems).
- **HTTP.** Every function takes `get=requests.get`; tests pass a fake. Keys come from environment variables loaded by `python-dotenv` in `main()` only. Never log or print them.
- **Database.** Raw provider writes use `db.upsert_keep` (`ON CONFLICT` with `COALESCE` from a DataFrame), so a NULL does not replace a stored value. Research rebuilds still use `INSERT OR REPLACE`. A rerun never duplicates rows.
- **Tests.**
  - Every module has `tests/test_<module>.py`.
  - Tests never use the network or files under `data/`.
  - Fixtures live in `tests/fixtures/`.
  - Never delete or weaken a test to make it pass.

## Git
- Branch `v2`.
- One commit per task: `S<stage>.<task> <summary>`, only with green tests.
- No push, rebase, amend or force.
- Never commit `.env`, `data/*.duckdb*`, `.ralph/STOP` or `.ralph/loop.log`.

## Learnings
<!-- Append short durable facts: a library quirk, an API detail, a test trick. One line each, with the date. -->
- 2026-12-18: the owner's laptop CPU has no AVX. DuckDB is pinned to 1.1.3; 2.x crashes on import. Keep the pin in pyproject.toml.
- 2026-12-18: git cannot read ~/.gitconfig in the sandbox. Commit with GIT_CONFIG_GLOBAL=/dev/null and GIT_CONFIG_SYSTEM=/dev/null. user.name is already in .git/config. Do not change git config.
- 2026-12-18: DuckDB 1.1.3 `execute` runs a whole script. `run_sql_file` is one call. `raw_schema.sql` is `CREATE TABLE IF NOT EXISTS`, so a second apply does not error and does not alter a table that already exists.
- 2026-12-18: `v2.http` paces per source in `_last_call` (tests clear it). Pass `sleep` and `clock` together; `sleep` must advance the clock. A 429 waits 60 s and the next try still obeys `pace_s`. `http_log` drops query names containing key, token, secret, password or authorization.
- 2026-12-18: `v2.ledger` git calls need `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_SYSTEM=/dev/null`. Snapshot `last_date` is the latest DATE or TIMESTAMP calendar date per base table; views are omitted. `append` does not read the file.
- 2026-12-18: `exchange_calendars` XNYS defaults to today minus 20 years through today plus 1 year. Pass `start` and `end` or 2010 drops out later. Session labels are naive midnights; `.date()` is the session date. 2025-04-17's next session is 2025-04-21.
- 2026-12-18: S0.8 writes the stage summary and sets Current stage to 1 with no `.ralph/STOP`. `calendar_job` takes no dates; the window is `SESSION_START` through `SESSION_END`.
- 2026-12-18: `members` reads `session` (run `calendar_job` first) and loads `member_day` from a DataFrame. DuckDB 1.1.3 `executemany` of ~400k rows takes about a minute, and a frame column of dtype `str` is rejected: use `to_datetime` and `.astype("string")`. `changes_before` is reverse and inverse (swap the sets, then reverse) before `changes_since`. The spot-check row is the first change of each year 2012–2026. A rerun of `checks membership` keeps a Nasdaq note already stored for the same year and date.
- 2026-12-18: `ciks` stores SEC tickers from `MEMBER_START` with a NULL `valid_to`. A manual range cuts that interval on calendar days; a blank `valid_to` is open. Unmapped is a `member_day` outside every `cik_map` row. DuckDB 1.1.3 still enforces a primary key deleted in the same transaction, so the `cik_map` DELETE and INSERT must not share one. A second `sec` call waits `SEC_PACE_S` unless the test passes `sleep`.
- 2026-12-18: Alpaca daily `t` is UTC. The session date is that instant in America/New_York (05:00Z is midnight in winter, 04:00Z in summer). Stock pages send `page_token` equal to the previous `next_page_token`. Resume is a `job_log` ok row per ticker, query, adjustment and date segment. `alias_rows` loads every source in `ticker_alias.csv`; source `alpaca` is the query symbol and the stored ticker is the member.
- 2026-12-18: Tiingo `date` is midnight UTC of the session (`2024-06-10T00:00:00.000Z` stays 2024-06-10; New York would store the 9th). One request per query segment, paced by `TIINGO_PACE_S`. Resume is a `job_log` ok row per ticker, query, start and end. Source `tiingo` is the query symbol; the stored ticker is the member.
- 2026-12-18: `checks prices` reuses `stock_batch._params` and `tiingo_store._url`. A weekend start is not a session: build XNYS with that window and call `sessions_in_range` from `first_session`. A raw close ratio within 15% of 10 jumps; an adjusted ratio within 15% of 1 is continuous. The CELG 19–21 November window in this line was superseded by S1.7. The first Tiingo call does not wait; each later call waits `TIINGO_PACE_S`.
- 2026-12-18: CELG passes when the dates include 2019-11-20 and there are at least `DELISTED_MIN_ROWS`. A later date is a stray row in the detail and does not fail. `write_prices` copies lines that start with `EXPLAIN (owner` back under the same `## ` heading. A second write does not duplicate them.
- 2026-12-18: Option expiries use `sessions_covering` (XNYS through 2026-08-21), not the `session` table, which stops on 2026-04-30. April 2025 moves to 2025-04-17 (Good Friday); June 2026 moves to 2026-06-18 (Juneteenth). Fill `CONTRACT_SYMBOL` with `replace`: `format` treats `{6}` as a field. Resume is one ok `job_log` row per underlying, expiry, start and end (S3.0a). Bars are batched by `BAR_BATCH` (100).
- 2026-12-18: Treasury CSV is `get_text` on `TREASURY_URL` (`{year}` is filled twice). Read `3 Mo` by header name; dates are `MM/DD/YYYY`. Resume is one ok `job_log` row `year=YYYY`. Pace is `TREASURY_PACE_S` (0). A format error is raised before that year's DELETE.
- 2026-12-18: `export` deletes `research.duckdb`, attaches raw read-only, then detaches before the views. Config dates are written into the view text; a DuckDB variable would vanish on the next connection. `dividend_yield` multiplies split factors with exp(sum(ln(...))); a factor of 1 is not a split. `option_contract.expiry` may be after 2026-04-30.
- 2026-12-18: `bs.implied_vol` searches [IV_MIN, IV_MAX] with xtol IV_XTOL. Same-sign or non-finite ends return None. kind is C or P. call − put = e^(−rT)(F − K). A price under MIN_VWAP can be a float zero, so the root is not identified; the surface filters those before the inversion.
- 2026-12-18: A kept smile has NULL status. Feature status prefers `no_bracket` over `outside_fit`. Eligible counts the previous 60 option-window sessions and does not include today. `date_diff('day', bar, expiry)` is the day count. `coverage.sql` deletes `coverage` and rebuilds it from every `surface_feature` row.
- 2026-12-18: synthetic prices with `bs_price`, inverts with `implied_vol`, then calls `fit_points` and `features_for_day`. Expiries are exactly 30 and 60 days, so the read uses one fit. Each smile and noise level restarts `numpy` Generator(0). `uniform` includes the low end and excludes the high end.
- 2026-12-18: `checks pilot-pick` reads raw (it runs before export). `checks pilot` reads research. Usable share is `coverage` over the pilot sessions. Bar drops call `surface_points.bar_skip`. A NULL feature status is printed as kept.
- 2026-12-19: Surface figures live in `app/surface_figures.py` and are tested without Streamlit. `app/gui.py` caches queries with `st.cache_data` and opens research read-only. z uses `SURFACE_Z_STEP`. One kept smile is a Scatter3d line (`connectgaps` false); two or more are a Surface. Smile x is k. A NULL status is shown as kept.
- 2026-12-19: `pull_options` resume is an ok `job_log` row `underlying=<U> expiry=<E> start=<start> end=<end>`. An old row without the window never matches. A refetch deletes that pair's bars in `[start, end]`, then inserts. The 2026-12-18 line that keyed resume by underlying and expiry only is superseded.
- 2026-12-19: `checks cik-candidates` reuses `ciks.unmapped_tickers`. Tiingo meta is `/tiingo/daily/<ticker>` (no `/prices`). SEC lookup lines are `NAME:CIK:`. Normalise before matching: `/XX/` tag, punctuation, one legal suffix. A 404 is written as no Tiingo row; the file is still written.
- 2026-12-19: Panel map and Company figures live in `app/panel_figures.py` and queries in `app/panel_query.py`; tests do not start Streamlit. The map reads `panel_day` (members only). Company tickers union `surface_feature` so QQQ and SPY appear. Day-0 lines need `event.keep`. A null feature is NaN and the line does not connect across it. `app/gui.py` is at the ~200 line limit; split a page before adding Results.
- 2026-12-19: `checks coverage` reads research. Counts come from `v2/sql/coverage_counts.sql`: members on membership days, QQQ and SPY on every option-window session. A missing coverage row is not usable and not eligible. Rewrite keeps `EXPLAIN (owner`. The owner writes `coverage.md` at S4.3.
- 2026-12-19: `pull_sec` reads CIKs from `cik_map` (superseded 2026-12-20: member CIKs only). Submissions `filings.files[].name` is fetched from `{SEC_DATA}/submissions/<name>`; older files have the arrays at the top level. Item 2.02 is a comma token. The first `<TYPE>` that starts with `EX-99` is tag-stripped; the release date is the first `Month D, YYYY` in 3,000 characters. companyfacts stores every unit of the §5.20 tags. Resume is `filings cik=`, `facts cik=`, `documents accession=`.
- 2026-12-19: `checks gaps` reads raw. Counts come from `v2/sql/gap_counts.sql`. Alpaca needs raw and all. An option name is listed only when it has no bar on any expected day. `checks sec` compares Item 2.02 JSON and header clocks as published digits and reuses `ciks.unmapped_tickers`. Rewrite keeps `EXPLAIN (owner`. The option all-or-nothing rule was superseded by S3.Fd.
- 2026-12-19: `checks reused` reads raw. `v2/sql/reused_years.sql` maps each membership day to `cik_map` by date and lists a CIK with no `sec_periodic` filing that calendar year. One 20-F is enough. Unmapped days stay in `checks sec`. Known tickers are always listed. Rewrite keeps `EXPLAIN (owner`.
- 2026-12-20: `pull_sec` member CIKs come from `v2/sql/sec_member_ciks.sql`. Documents use `sec_document_filings.sql` and `has_item`. Empty `member_day` raises. Acceptance holdout uses the first 10 characters of `acceptanceDateTime`. Each job prints the remaining count before the first request.
- 2026-12-20: `http` retries `requests.RequestException` like a 5xx (4 tries, no extra wait) and then raises `RuntimeError`. A 404 is still one try. `pull_sec` logs that 404 `ok` with note `404 no data`. `pull_tiingo` logs it `error` with note `404`, prints the member tickers, and a rerun asks again. `checks sec` reads `v2/sql/sec_404_ciks.sql`.
- 2026-12-20: Release date: collapse spaces, then take the first full or abbreviated `Month D, YYYY` in 3,000 characters. Skip a date when the previous 20 characters contain `ended`, `ending` or `as of`. `exhibit_head` is the first 5,000 collapsed characters. An old `sec_document` table gains the column from `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` in `raw_schema.sql`. `parse_submission` returns five values, including `exhibit_head`.
- 2026-12-20: `checks gaps` lists an option name when any expected day has no bar, same columns as stocks. `pull_stocks` skips resume only when an ok `job_log` row has `rows_written` > 0. A `bars: null` page logs `ok` with 0 rows and is requested again. RUNBOOK §6.3: `reused.md` years are candidates; edit `cik_manual.csv` only when the CIK is the wrong company.
- 2026-12-20: `dividend_yield.q` is NULL with no Tiingo row in (t − 365 days, t]; Tiingo rows and no dividend give 0. `bar_skip` then returns `no_dividend_data`. `surface` writes `surface_month`; `checks coverage` prints those ticker totals. `BAR_SKIP_REASONS` now includes `no_dividend_data`, so the pilot drop table has one extra column.
- 2026-12-20: `surface` writes one calendar month at a time and inserts with `db.replace_rows`. Convert text columns with `.astype("string")` then back to object `None`; StringDtype otherwise stores missing status as the text `<NA>`. Coverage is rebuilt once after the last month.
- 2026-12-20: `checks sec` Missing documents reuses `sec_scope.document_filings`. A filing outside the F7.2 window stays out of that list even when it has no `sec_document` row. An empty `cik_map` raises.
- 2026-12-20: S3.Fh skip-by-end-of-word conflicts with the S3.Fc tests: February 1 is 20 characters after `ended` in `ended December 30, 2023. February 1, 2024.`, and May 3 is 16 characters after `ending`. Stop until the owner chooses.
- 2026-12-21: Release-date skip uses the last `ended`, `ending` or `as of` that ends at or before the date. Skip when that end is at most 20 characters before the date and no other `Month D, YYYY` lies in between. `ended` + 15 dots + ` January 28, 2024` is a 16-character gap and is skipped. Option gap rows add Longest run from `gap_counts.sql` (`day_n - kind_n` islands).
- 2026-12-21: `surface.run` widens `--start`/`--end` to whole months clipped to the option window, so a one-day run rebuilds that month. `http` waits `HTTP_WAIT_NETWORK_S` (30) before retrying a `RequestException`; the next try still obeys `pace_s`. 429 stays 60 s; 5xx still has no extra wait.
- 2026-12-21: `rate_rows` drops a Treasury date after `LAST_INCLUDED_DATE` after parsing it. `write_document` returns 0 and stores nothing when the acceptance header date is later. Filings and facts already skip holdout dates. RUNBOOK §6.3 rates are `--years 2023 2024 2025`; 2026 is S3.4. The parse-then-drop of `3 Mo` was superseded by S3.Fr.
- 2026-12-21: `job_units.done` skips only the latest `ok` row with rows and without note `404 no data`. A 200 with 0 rows and a download 404 are `empty`. After an `error` unit the job tries the rest, then raises `N <job> units failed`. `checks gaps` lists those units from `gap_units.sql`.
- 2026-12-21: `http` retries 429, 5xx and network errors with backoff `min(60, 30 * 2^(attempt-1))`. A numeric `Retry-After` replaces that wait. The wait budget is 180 s and 4 tries. A fake response with no `headers` uses backoff. URL redaction is `http_url.url_without_key`; `http.url_without_key` still works.
- 2026-12-21: Raw provider writes use `db.upsert_keep`. COALESCE keeps a stored value when the new field is NULL. `kept`, `drop_reason` and `parse_status` are replaced even when NULL. A refetch still drops keys missing from the new payload. `keys.read` is the key reader; tests patch it and do not call `monkeypatch.setenv`. DDL lives in `v2/sql`, including `session_stage.sql`. `datetime.now` stays inside `_utc_now` or Stage 0 `utc_now`.
- 2026-12-21: B§10.6 truncating rows after t leaves `option_iv`, `surface_feature`, `coverage` and `panel_day` unchanged. `smile_fit.dividend_in_window` follows F9 and reads an ex-date in (t, expiry], so a later dividend changes that flag. Stop until the owner chooses.
- 2026-12-22: S3.Fn timing test lists `smile_fit` columns and leaves out `dividend_in_window` (owner choice A). The fixture keeps a dividend after t, so putting the flag back into the match fails. `panel_day` is a view; `surface.run` does not write it.
- 2026-12-22: `research/splits.py` uses `FORWARD_SESSIONS` from `research.features` for the purge (`train_end + FORWARD_SESSIONS < test_start`) and for `is_anchor`. `PURGE_SESSIONS` is 6. H-S1 reuses `make_folds`, so the gap is `HS1_FOLD_GAP`. `tests/test_splits.py` scans `v2/` and `research/` for `PurgedKFold`.
- 2026-12-22: `export` applies `raw_schema.sql` to raw on a writable connection, then closes it, then attaches raw read-only. An old `sec_document` without `exhibit_head` gains the column; copied values are NULL until documents are fetched again.
- 2026-12-22: `db.upsert_keep` inserts from a DataFrame. DuckDB 1.1.3 rejects pandas `str` and stores a numeric NaN unless the value is object `None`. Duplicate keys in one INSERT raise, so the last row of each key is kept first. `db.run_unit` wraps one download unit; a nested `begin` raises.
- 2026-12-22: `rate_rows` drops a date after `LAST_INCLUDED_DATE` before reading `3 Mo`. A missing `<ACCEPTANCE-DATETIME>` stores `parse_status` `no_header`. A holdout document is `empty` with note `holdout`; `checks sec` reads `sec_holdout_documents.sql` and does not list that accession as missing.
- 2026-12-22: Download progress lives in `v2/progress.py` and is flushed. Start counts print before the first request. Each pulled unit prints received, written, deleted and holdout counts. The end totals print before `job_units.finish` raises. `pull_batch`, `pull_pair` and `pull_one` take an optional progress state so unit tests can stay quiet.
