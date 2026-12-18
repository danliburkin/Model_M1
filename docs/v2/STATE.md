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
- S0.1–S0.5 are done. The builder continues at S0.6.

## Last task
- 2026-12-18: S0.5. `v2/http.py` provides `get_json` and `get_text`: per-source pacing, at most 4 tries, a 60 s wait on 429, no extra wait on 5xx, and one `http_log` row per try with the key and token removed. Files: `v2/http.py`, `v2/config.py`, `tests/test_http.py`, `tests/test_config.py`, `docs/v2/PLAN.md`, `docs/v2/STATE.md`, `AGENTS.md`. Tests: 33 passed.

## Next
- S0.6 [AGENT] `v2/ledger.py`. Tests: a record has the protocol commit, the code commit, the snapshot and the results; appending never rewrites earlier lines.

## Test status
- 2026-12-18: `python -m pytest -q` — 33 passed, 21 warnings. The warnings are the known scikit-learn `LogisticRegression(C=...)` deprecation and joblib falling back to serial mode in the sandbox.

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

## Deviations from BUILD.md or the protocol
- BUILD §2.2 sketches `get_json(url, params, headers, source, pace_s, get=requests.get)` without `con`, `sleep` or `clock`. Those arguments write `http_log` and let tests pace on a fake clock.

## Open problems and questions for the owner
- (none yet)

## Stage summaries
- (none yet)

## History
- 2026-12-17 Bootstrap.
- 2026-12-17 Bootstrap files written by Claude (BUILD, PLAN, STATE, AGENTS, prompt, ralph.sh, RUNBOOK, protocol draft).
- 2026-12-18 S0.3: `pyproject.toml` for the v2 stack, README run section, `v2` and `app` package inits. 10 tests passed.
- 2026-12-18 S0.4: `v2/config.py`, `v2/db.py` and `v2/sql/raw_schema.sql`. 20 tests passed.
