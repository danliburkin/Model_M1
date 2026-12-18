# PLAN (live task list)

Rules:
- `[AGENT]` = builder task; `[DAN]` = owner task.
- Tick a box only when its task is done and `python -m pytest -q` passes.
- The builder adds newly found tasks under the current stage.
- Spec references point to `docs/v2/BUILD.md` (B§) and `docs/protocol_v2.md` (P§).

Current stage: **0**

## Stage 0: setup
- [x] S0.1 [DAN] Git: tag `v1-final`, create branch `v2`, remove v1 files, add the bootstrap files, push (RUNBOOK §2). Done by the owner in the first commit.
- [x] S0.2 [DAN] Builder folder, virtual environment with every package pre-installed, Grok CLI (RUNBOOK §3). Done by the owner before the first loop.
- [x] S0.3 [AGENT] `pyproject.toml` for v2 (B§2.1, packages `v2`, `app`, `research`; pytest config) and a short README section "v2: how to run" pointing to RUNBOOK.md. Keep `tests/test_research_stage0.py` passing. Do not run pip: the packages are pre-installed and the sandbox has no network.
- [x] S0.4 [AGENT] `v2/config.py`, `v2/db.py`, `v2/sql/raw_schema.sql` (B§1.1). Tests: the schema applies twice without error; every constant that comes from the protocol equals the protocol's value.
- [x] S0.5 [AGENT] `v2/http.py`. Tests: pacing with a fake clock; retries on 429 and 5xx (at most 4 tries, 60 s wait on 429); `http_log` never stores a key or a token.
- [ ] S0.6 [AGENT] `v2/ledger.py`. Tests: a record has the protocol commit, the code commit, the snapshot and the results; appending never rewrites earlier lines.
- [ ] S0.7 [AGENT] `v2/calendar_job.py` → `session` (B§4 F1). Tests: 2025-04-18 (Good Friday) absent; prev_date and next_date are correct around a holiday.
- [ ] S0.8 [AGENT] Stage 0 summary in STATE.md. No STOP: continue with Stage 1.

## Stage 1: sources and checks (P§1, P§2)
- [ ] S1.1 [AGENT] `v2/members.py` → `member_day`; `checks membership` writes `docs/v2/checks/membership.md` with 15 changes, one per year 2012–2026, and an empty column for the Nasdaq announcement. Tests: README examples of the package (AMZN on 2020-06-01; OKTA by year); daily member counts between 100 and 109.
- [ ] S1.2 [AGENT] `v2/ciks.py` → `cik_map`, plus the template `data/cik_manual.csv` (ticker, valid_from, valid_to, cik, company, note) and the template `data/ticker_alias.csv`. Tests: the manual file overrides; unmapped tickers are listed.
- [ ] S1.3 [AGENT] `v2/pull_stocks.py` (B§4 F4). Tests on fixture JSON: pagination, New York dates, raw and all, alias use, resume.
- [ ] S1.4 [AGENT] `v2/pull_tiingo.py` (B§4 F5). Tests on fixture JSON: field mapping, pacing constant used, resume.
- [ ] S1.5 [AGENT] `checks prices` (B§4 F2) → `docs/v2/checks/prices.md`. Tests with fake HTTP: PASS and FAIL paths of every check. Then STOP for S1.6.
- [ ] S1.6 [DAN] Run Stage 1 (RUNBOOK §6.1); fill `data/cik_manual.csv`; complete `membership.md`; commit `docs/v2/checks/`; tick; push. If a price check fails: write the decision in STATE.md before going on (P§1.3, P§2.3).

## Stage 2: pilot (P§3.6, P§3.7)
- [ ] S2.1 [AGENT] `v2/pull_options.py` (B§4 F3). Tests on fixtures: expiry dates (2025-04-17 for April 2025, 2026-08-21 last), standard-contract filter with every drop reason, batching by 100, New York dates, resume.
- [ ] S2.2 [AGENT] `v2/pull_rates.py` (B§4 F6). Tests on a fixture CSV.
- [ ] S2.3 [AGENT] `v2/export.py`, `v2/sql/research_schema.sql`, `export.sql`, `views.sql` (B§1.2, B§4 F8). Tests: no row on or after 2026-05-01 in any research table; contracts without a copied bar are absent; `stock_day` and `dividend_yield` on a tiny database.
- [ ] S2.4 [AGENT] `v2/bs.py`. Tests: put–call parity; the round trip price → IV → price over a grid; no root returns None.
- [ ] S2.5 [AGENT] `v2/surface.py` and `v2/sql/coverage.sql` (B§4 F9). Tests: filters; OTM rule; the two-each-side rule; NULL with status for outside_fit and no_bracket; exact interpolation when total variance is linear; the 36-of-60 eligibility rule.
- [ ] S2.6 [AGENT] `v2/synthetic.py`: the recovery test of P§3.7 as a pytest test (pass within 0.001 with no noise, both smiles) and `python -m v2.synthetic` writing `docs/v2/checks/synthetic.md` (error distribution at 2.5% and 5% price noise, seed 0).
- [ ] S2.7 [AGENT] `checks pilot-pick` (B§5.15) and `checks pilot` → `docs/v2/checks/pilot.md`: per ticker and expiry, points, fits, statuses, drop counts by filter, usable share.
- [ ] S2.8 [AGENT] `app/gui.py`, Surface page (B§9.1). Tests on the figure-building functions with a tiny database. Then STOP for S2.9.
- [ ] S2.9 [DAN] Run the pilot (RUNBOOK §6.2); look at the Surface page; commit `pilot.md` and `synthetic.md`. Decide: proceed, or commit one amendment of the P§3 numbers before any outcome (P§3.6, P§9). Write the decision in STATE.md.

## Stage 3: full downloads
- [ ] S3.1 [AGENT] `v2/pull_sec.py` filings, documents, facts (B§4 F7). Tests on fixtures: `filings.files` paging; Item 2.02 detection; header parse; EX-99 text and release date; companyfacts units.
- [ ] S3.2 [AGENT] `checks gaps` (members with missing stock or option bars during membership) and `checks sec` (acceptance header vs JSON, CIK gaps) → `docs/v2/checks/`. Then STOP for S3.3.
- [ ] S3.3 [DAN] Run the full downloads in RUNBOOK §6.3 order; fill `data/ticker_alias.csv` for the gaps and rerun the affected pulls; `export`; commit the check files.

## Stage 4: surface for all names, panel pages
- [ ] S4.1 [AGENT] GUI Panel map and Company pages (B§9.2–9.3), with tests.
- [ ] S4.2 [AGENT] `checks coverage` → `docs/v2/checks/coverage.md`: usable and eligible counts per ticker and month. Then STOP for S4.3.
- [ ] S4.3 [DAN] Run `surface` for all names and `checks coverage`; browse the GUI; commit.

## Stage 5: earnings inputs (no outcomes)
- [ ] S5.1 [AGENT] `v2/events.py` (B§4 F10.1–F10.5). Tests: 15:59:59 → same session; 16:00:00 → next session; Friday 17:00 → Monday; holiday; the drop rule; first filing kept per quarter.
- [ ] S5.2 [AGENT] `v2/surprises.py` (P§6.4–P§6.7). Tests: SUE by hand on a short series; 12-quarter minimum; σ = 0 drop; Q4 from annual, flagged; split adjustment; tag priority.
- [ ] S5.3 [AGENT] `checks events` → `docs/v2/checks/events.md`: events and drops by reason and year. Then STOP for S5.4.
- [ ] S5.4 [DAN] Run `events`, `surprises`, `checks events`; commit.

## Stage 6: studies (code tested on simulated panels; the owner runs each once)
- [ ] S6.1 [AGENT] `v2/study_hv.py` (B§6.1). Tests: an informative simulated IV gives a positive differential; no training row has s > r − h (asserted in the code); refit indices; Newey–West t on a known series.
- [ ] S6.2 [AGENT] `v2/study_hs1.py` (B§6.2). Tests: folds and anchors equal `research.splits`; the bootstrap resamples whole dates; pilot rows removed; the gate's three outcomes.
- [ ] S6.3 [AGENT] `v2/study_e1e3.py` (B§6.3). Tests: the market-model window and exclusions; quarter dummies; the two-way clustered SE against a small hand-checked case; sup-F finds a planted break; the p-value simulation is seeded.
- [ ] S6.4 [AGENT] `v2/study_e2.py` (B§6.4). Tests: permutation keeps quarter counts; a planted effect gives a small p; Placebo A rules.
- [ ] S6.5 [AGENT] `v2/holm.py`. Tests: known p-values give known decisions; only lines with the current protocol commit are read. Then STOP for S6.6.
- [ ] S6.6 [DAN] Tag `v2-runs`; run each study once, then `holm` (RUNBOOK §6.6); commit `research/ledger.jsonl` and `research/fits.jsonl`.

## Stage 7: results
- [ ] S7.1 [AGENT] GUI Results page (B§9.4), with tests.
- [ ] S7.2 [AGENT] `v2/results.py` → `docs/v2/RESULTS.md`: numbers from the ledger, plus the P§11 claims table. Then STOP for S7.3.
- [ ] S7.3 [DAN] Run `results`; review; commit; push.
