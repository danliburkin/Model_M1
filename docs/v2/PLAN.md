# PLAN (live task list)

Rules:
- `[AGENT]` = builder task; `[DAN]` = owner task.
- Tick a box only when its task is done and `python -m pytest -q` passes.
- The builder adds newly found tasks under the current stage.
- Spec references point to `docs/v2/BUILD.md` (B§) and `docs/protocol_v2.md` (P§).
- Review tasks (`S<stage>.R...`) follow `docs/v2/REVIEW.md` and change no code. A review comes before each owner step that runs new code on real data.

Current stage: **3**

## Stage 0: setup
- [x] S0.1 [DAN] Git: tag `v1-final`, create branch `v2`, remove v1 files, add the bootstrap files, push (RUNBOOK §2). Done by the owner in the first commit.
- [x] S0.2 [DAN] Builder folder, virtual environment with every package pre-installed, Grok CLI (RUNBOOK §3). Done by the owner before the first loop.
- [x] S0.3 [AGENT] `pyproject.toml` for v2 (B§2.1, packages `v2`, `app`, `research`; pytest config) and a short README section "v2: how to run" pointing to RUNBOOK.md. Keep `tests/test_research_stage0.py` passing. Do not run pip: the packages are pre-installed and the sandbox has no network.
- [x] S0.4 [AGENT] `v2/config.py`, `v2/db.py`, `v2/sql/raw_schema.sql` (B§1.1). Tests: the schema applies twice without error; every constant that comes from the protocol equals the protocol's value.
- [x] S0.5 [AGENT] `v2/http.py`. Tests: pacing with a fake clock; retries on 429 and 5xx (at most 4 tries, 60 s wait on 429); `http_log` never stores a key or a token.
- [x] S0.6 [AGENT] `v2/ledger.py`. Tests: a record has the protocol commit, the code commit, the snapshot and the results; appending never rewrites earlier lines.
- [x] S0.7 [AGENT] `v2/calendar_job.py` → `session` (B§4 F1). Tests: 2025-04-18 (Good Friday) absent; prev_date and next_date are correct around a holiday.
- [x] S0.8 [AGENT] Stage 0 summary in STATE.md. No STOP: continue with Stage 1.

## Stage 1: sources and checks (P§1, P§2)
- [x] S1.1 [AGENT] `v2/members.py` → `member_day`; `checks membership` writes `docs/v2/checks/membership.md` with 15 changes, one per year 2012–2026, and an empty column for the Nasdaq announcement. Tests: README examples of the package (AMZN on 2020-06-01; OKTA by year); daily member counts between 100 and 109.
- [x] S1.2 [AGENT] `v2/ciks.py` → `cik_map`, plus the template `data/cik_manual.csv` (ticker, valid_from, valid_to, cik, company, note) and the template `data/ticker_alias.csv`. Tests: the manual file overrides; unmapped tickers are listed.
- [x] S1.3 [AGENT] `v2/pull_stocks.py` (B§4 F4). Tests on fixture JSON: pagination, New York dates, raw and all, alias use, resume.
- [x] S1.4 [AGENT] `v2/pull_tiingo.py` (B§4 F5). Tests on fixture JSON: field mapping, pacing constant used, resume.
- [x] S1.5 [AGENT] `checks prices` (B§4 F2) → `docs/v2/checks/prices.md`. Tests with fake HTTP: PASS and FAIL paths of every check. Then STOP for S1.6.
- [x] S1.6 [DAN] Run Stage 1 (RUNBOOK §6.1); fill `data/cik_manual.csv`; complete `membership.md`; commit `docs/v2/checks/`; tick; push. If a price check fails: write the decision in STATE.md before going on (P§1.3, P§2.3). Done 2026-12-18 (CIK rows moved to S3.0–S3.0b).
- [x] S1.7 [AGENT] Align the CELG check with P§2.4.3 ("history up to its last trading session in 2019"). Replace `DELISTED_LAST_EARLIEST` and `DELISTED_LAST_LATEST` with `DELISTED_LAST_SESSION = 2019-11-20` (Nasdaq alert ECA2019-65). PASS when the response has at least `DELISTED_MIN_ROWS` rows and a row on that session; rows dated after it are listed in `prices.md` as stray rows. When `prices.md` already exists, keep each line that starts with `EXPLAIN (owner` under the same `## ` heading. The tests that expect FAIL for a last row on 2019-11-22 encode the old rule: replace them. New tests: rows through 2019-11-20, none on 2019-11-21 and one on 2019-11-22 → PASS with one stray row; a history ending 2019-11-19 → FAIL; an owner EXPLAIN line survives a rewrite. Mark the STATE.md decision about the 19–21 November window as superseded. Write the Stage 1 summary. No STOP: set Current stage to 2 and continue with Stage 2.

## Stage 2: pilot (P§3.6, P§3.7)
- [x] S2.1 [AGENT] `v2/pull_options.py` (B§4 F3). Tests on fixtures: expiry dates (2025-04-17 for April 2025, 2026-08-21 last), standard-contract filter with every drop reason, batching by 100, New York dates, resume.
- [x] S2.2 [AGENT] `v2/pull_rates.py` (B§4 F6). Tests on a fixture CSV.
- [x] S2.3 [AGENT] `v2/export.py`, `v2/sql/research_schema.sql`, `export.sql`, `views.sql` (B§1.2, B§4 F8). Tests: no row on or after 2026-05-01 in any research table; contracts without a copied bar are absent; `stock_day` and `dividend_yield` on a tiny database.
- [x] S2.4 [AGENT] `v2/bs.py`. Tests: put–call parity; the round trip price → IV → price over a grid; no root returns None.
- [x] S2.5 [AGENT] `v2/surface.py` and `v2/sql/coverage.sql` (B§4 F9). Tests: filters; OTM rule; the two-each-side rule; NULL with status for outside_fit and no_bracket; exact interpolation when total variance is linear; the 36-of-60 eligibility rule.
- [x] S2.6 [AGENT] `v2/synthetic.py`: the recovery test of P§3.7 as a pytest test (pass within 0.001 with no noise, both smiles) and `python -m v2.synthetic` writing `docs/v2/checks/synthetic.md` (error distribution at 2.5% and 5% price noise, seed 0).
- [x] S2.7 [AGENT] `checks pilot-pick` (B§5.15) and `checks pilot` → `docs/v2/checks/pilot.md`: per ticker and expiry, points, fits, statuses, drop counts by filter, usable share.
- [x] S2.8 [AGENT] `app/gui.py`, Surface page (B§9.1). Tests on the figure-building functions with a tiny database. Then STOP for S2.9.
- [x] S2.9 [DAN] Run the pilot (RUNBOOK §6.2); look at the Surface page; commit `pilot.md` and `synthetic.md`. Decide: proceed, or commit one amendment of the P§3 numbers before any outcome (P§3.6, P§9). Write the decision in STATE.md. Done 2026-12-19: proceed; the coverage decision moves to S4.3 (STATE.md).

## Stage 3: full downloads
- [x] S3.0a [AGENT] Option resume by window (found after the pilot). `pull_options` keys `job_log` by underlying, expiry, start and end, as `pull_stocks` does: an ok row skips only the same window, and an old row without a window never matches. A refetch deletes that underlying and expiry's bars inside the window, then inserts. Tests on fixtures: after an ok row for a February 2025 window, a wider window requests again and stores the missing sessions with no duplicate bars; rerunning the same window requests nothing. Mark the STATE.md decision that left the window out of the key as superseded.
- [x] S3.0 [AGENT] `checks cik-candidates` → `docs/v2/checks/cik_candidates.md` (P§1.5). For each member symbol that `ciks` reports unmapped: its membership ranges; name, start and end dates from Tiingo's meta endpoint `GET /tiingo/daily/<ticker>`; candidate CIKs from SEC `https://www.sec.gov/Archives/edgar/cik-lookup-data.txt` (entries `NAME:CIK:`, former names included). A candidate's normalised name equals the normalised Tiingo name (uppercase; punctuation and a trailing `/XX/` tag removed; spaces collapsed; a final INC, CORP, CORPORATION, CO, LTD, PLC, NV or LP removed). With no candidate, list up to 5 names that share the first word, ranked by `difflib` ratio. Tests on fixtures: normalisation; a symbol with two membership ranges; no Tiingo row; no candidate. Then STOP for S3.0b.
- [x] S4.1 [AGENT] GUI Panel map and Company pages (B§9.2–9.3), with tests. (Moved up 2026-12-19: built while the owner does S3.0b.)
- [x] S4.2 [AGENT] `checks coverage` → `docs/v2/checks/coverage.md`: usable and eligible counts per ticker and month. (Moved up 2026-12-19.)
- [x] S3.1 [AGENT] `v2/pull_sec.py` filings, documents, facts (B§4 F7). Tests on fixtures: `filings.files` paging; Item 2.02 detection; header parse; EX-99 text and release date; companyfacts units. Also store (cik, form, filing_date) for forms 10-K, 10-Q, 20-F and 40-F in a raw table `sec_periodic`, for S3.2b.
- [x] S3.2 [AGENT] `checks gaps` (members with missing stock or option bars during membership) and `checks sec` (acceptance header vs JSON, CIK gaps) → `docs/v2/checks/`.
- [x] S3.2b [AGENT] `checks reused` → `docs/v2/checks/reused.md`: each member symbol and calendar year in which the symbol has membership days but its mapped CIK filed no 10-K, 10-Q, 20-F or 40-F (from `sec_periodic`). These are reused or wrongly mapped tickers. List these known cases at the top of the file, whether or not they fail: LMCA, FOXA, FOX, GOOG, GOOGL, NWSA, AVGO, SIRI, DELL, SNDK (STATE.md, 2026-12-18). Tests on fixtures: a year with no periodic filing is listed; a 20-F filer with one filing a year is not. Then STOP for S3.0b.
- [x] S3.0b [DAN] Pick one CIK and date range per symbol from `docs/v2/checks/cik_candidates.md` (committed 543ba3d) and for the known reused tickers in STATE.md; fill `data/cik_manual.csv`; rerun `python -m v2.ciks` until it prints no symbol. Done in the lab while the builder works on the tasks above: the lab edits only `data/cik_manual.csv` and commits it only after the builder's commits are pulled. The builder never edits `data/cik_manual.csv`. Done 2026-12-19: 87 rows for 83 symbols; `ciks` prints no symbol (STATE.md).
- [x] S3.Ra [AGENT] Review (`docs/v2/REVIEW.md`) of tasks S4.1, S4.2, S3.1, S3.2 and S3.2b (RUNBOOK §6.3, §6.4) → `docs/v2/reviews/S3.Ra.md`.
- [x] S3.Rb [AGENT] Catch-up review (`docs/v2/REVIEW.md`) of the download code that S3.3 runs on all names for the first time: modules `pull_stocks`, `pull_rates`, `pull_options`, `pull_tiingo`, `export` and `http`, with the `v2` modules they import (RUNBOOK §6.3) → `docs/v2/reviews/S3.Rb.md`.
- [x] S3.Rc [AGENT] Catch-up review (`docs/v2/REVIEW.md`) of the surface code that S4.3 runs on all names (P§3, B§4 F9): modules `bs`, `surface`, `surface_points`, `surface_fit` and `surface_read`, and `v2/sql/views.sql` and `v2/sql/coverage.sql` (RUNBOOK §6.4) → `docs/v2/reviews/S3.Rc.md`. Then STOP for S3.3.
- [ ] S3.3 [DAN] Run the full downloads in RUNBOOK §6.3 order; fill `data/ticker_alias.csv` for the gaps and `data/cik_manual.csv` for the years in `reused.md`; rerun `ciks` and the affected pulls; `export`; commit the check files.

## Stage 4: surface for all names, panel pages
S4.1 and S4.2 moved to Stage 3 on 2026-12-19.
- [ ] S4.3 [DAN] Run `surface` for all names and `checks coverage`; browse the GUI; commit. Then decide the one pilot-based change to P§3 (P§3.6, P§9): none, or one amendment that restores coverage, committed with the coverage figures that forced it, before any S1 or S3 outcome. Write the decision in STATE.md.

## Stage 5: earnings inputs (no outcomes)
- [ ] S5.1 [AGENT] `v2/events.py` (B§4 F10.1–F10.5). Tests: 15:59:59 → same session; 16:00:00 → next session; Friday 17:00 → Monday; holiday; the drop rule; first filing kept per quarter.
- [ ] S5.2 [AGENT] `v2/surprises.py` (P§6.4–P§6.7). Tests: SUE by hand on a short series; 12-quarter minimum; σ = 0 drop; Q4 from annual, flagged; split adjustment; tag priority.
- [ ] S5.3 [AGENT] `checks events` → `docs/v2/checks/events.md`: events and drops by reason and year.
- [ ] S5.R [AGENT] Review (`docs/v2/REVIEW.md`) of tasks S5.1, S5.2 and S5.3 (RUNBOOK §6.5) → `docs/v2/reviews/S5.R.md`. Then STOP for S5.4.
- [ ] S5.4 [DAN] Run `events`, `surprises`, `checks events`; commit.

## Stage 6: studies (code tested on simulated panels; the owner runs each once)
- [ ] S6.1 [AGENT] `v2/study_hv.py` (B§6.1). Tests: an informative simulated IV gives a positive differential; no training row has s > r − h (asserted in the code); refit indices; Newey–West t on a known series.
- [ ] S6.2 [AGENT] `v2/study_hs1.py` (B§6.2). Tests: folds and anchors equal `research.splits`; the bootstrap resamples whole dates; pilot rows removed; the gate's three outcomes.
- [ ] S6.Ra [AGENT] Review (`docs/v2/REVIEW.md`) of tasks S6.1 and S6.2 (RUNBOOK §6.6) → `docs/v2/reviews/S6.Ra.md`.
- [ ] S6.3 [AGENT] `v2/study_e1e3.py` (B§6.3). Tests: the market-model window and exclusions; quarter dummies; the two-way clustered SE against a small hand-checked case; sup-F finds a planted break; the p-value simulation is seeded.
- [ ] S6.4 [AGENT] `v2/study_e2.py` (B§6.4). Tests: permutation keeps quarter counts; a planted effect gives a small p; Placebo A rules.
- [ ] S6.5 [AGENT] `v2/holm.py`. Tests: known p-values give known decisions; only lines with the current protocol commit are read.
- [ ] S6.Rb [AGENT] Review (`docs/v2/REVIEW.md`) of tasks S6.3, S6.4 and S6.5 (RUNBOOK §6.6) → `docs/v2/reviews/S6.Rb.md`. Then STOP for S6.6.
- [ ] S6.6 [DAN] Tag `v2-runs`; run each study once, then `holm` (RUNBOOK §6.6); commit `research/ledger.jsonl` and `research/fits.jsonl`.

## Stage 7: results
- [ ] S7.1 [AGENT] GUI Results page (B§9.4), with tests.
- [ ] S7.2 [AGENT] `v2/results.py` → `docs/v2/RESULTS.md`: numbers from the ledger, plus the P§11 claims table.
- [ ] S7.R [AGENT] Review (`docs/v2/REVIEW.md`) of tasks S7.1 and S7.2 (RUNBOOK §6.7) → `docs/v2/reviews/S7.R.md`. Then STOP for S7.3.
- [ ] S7.3 [DAN] Run `results`; review; commit; push.
