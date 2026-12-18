# STATE (live)

The builder rewrites "Now", "Last task" and "Next" on every task, and appends to the other sections.
Keep this file under ~150 lines; move old "Last task" entries into "History" as one line each.

## How to resume (any LLM, any tool)
1. Read, in order: this file, `docs/v2/PLAN.md`, `AGENTS.md`, `.ralph/PROMPT.md`.
2. Binding rules: `docs/protocol_v2.md`. Its commit is `git log -1 --format=%H -- docs/protocol_v2.md`. Spec: `docs/v2/BUILD.md`.
3. If `.ralph/STOP` exists, read it. A `[DAN]` task or a question is waiting for the owner. Do not continue until he removes it.
4. Otherwise do the first unchecked `[AGENT]` task of the current stage, following `.ralph/PROMPT.md`.

## Now
- Stage: 0.
- S0.1–S0.4 are done. The builder continues at S0.5.

## Last task
- 2026-12-18: S0.4. `v2/config.py` holds the protocol numbers, the BUILD §5 choices, paths, pacing and the Appendix A URLs. `v2/db.py` opens `raw` or `research` (or a path) and runs a SQL file in one `execute`. `v2/sql/raw_schema.sql` is the 14 raw tables; `CREATE TABLE IF NOT EXISTS` so a second apply does nothing. Files: `v2/config.py`, `v2/db.py`, `v2/sql/raw_schema.sql`, `tests/test_config.py`, `tests/test_db.py`, `docs/v2/PLAN.md`, `docs/v2/STATE.md`, `AGENTS.md`. Tests: 20 passed.

## Next
- S0.5 [AGENT] `v2/http.py`. Tests: pacing with a fake clock; retries on 429 and 5xx (at most 4 tries, 60 s wait on 429); `http_log` never stores a key or a token.

## Test status
- 2026-12-18: `python -m pytest -q` — 20 passed, 21 warnings. The warnings are the known scikit-learn `LogisticRegression(C=...)` deprecation and joblib falling back to serial mode in the sandbox.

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

## Deviations from BUILD.md or the protocol
- (none yet)

## Open problems and questions for the owner
- (none yet)

## Stage summaries
- (none yet)

## History
- 2026-12-17 Bootstrap.
- 2026-12-17 Bootstrap files written by Claude (BUILD, PLAN, STATE, AGENTS, prompt, ralph.sh, RUNBOOK, protocol draft).
- 2026-12-18 S0.3: `pyproject.toml` for the v2 stack, README run section, `v2` and `app` package inits. 10 tests passed.
