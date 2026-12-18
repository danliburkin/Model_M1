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
- S0.1–S0.3 are done. The builder continues at S0.4.

## Last task
- 2026-12-18: S0.3. `pyproject.toml` is the §2.1 stack (duckdb==1.1.3, scikit-learn>=1.4,<1.14, the listed libraries, nasdaq-100-ticker-history at commit 4ce8525). Packages `v2`, `app`, `research`; pytest `pythonpath = ["."]`; pytest in the `dev` extra. README section "v2: how to run" points at `docs/v2/RUNBOOK.md`. Added `v2/__init__.py` and `app/__init__.py` so those packages import. Files: `pyproject.toml`, `README.md`, `v2/__init__.py`, `app/__init__.py`, `tests/test_project.py`, `docs/v2/PLAN.md`, `docs/v2/STATE.md`, `AGENTS.md`. Tests: 10 passed.

## Next
- S0.4 [AGENT] `v2/config.py`, `v2/db.py`, `v2/sql/raw_schema.sql` (B§1.1). Tests: the schema applies twice without error; every constant that comes from the protocol equals the protocol's value.

## Test status
- 2026-12-18: `python -m pytest -q` — 10 passed, 21 warnings. The warnings are the known scikit-learn `LogisticRegression(C=...)` deprecation and joblib falling back to serial mode in the sandbox.

## Decisions (builder level, beyond BUILD.md §5)
- Distribution name `model-m1`, version `2.0.0`. §2.1 lists the stack and does not name the distribution.
- setuptools is the build backend so RUNBOOK `pip install -e ".[dev]"` installs packages `v2`, `app` and `research`. The code does not import setuptools.
- pytest is the `dev` extra. §2.1 libraries are the main dependencies, unpinned except the two pins in §2.1.
- v1 dependencies (polygon, yfinance, fredapi, beautifulsoup4, py_vollib, lightgbm, shap, rich, pytest-cov, ruff) are not in §2.1, so they are no longer listed. Pip was not run.

## Deviations from BUILD.md or the protocol
- (none yet)

## Open problems and questions for the owner
- (none yet)

## Stage summaries
- (none yet)

## History
- 2026-12-17 Bootstrap.
- 2026-12-17 Bootstrap files written by Claude (BUILD, PLAN, STATE, AGENTS, prompt, ralph.sh, RUNBOOK, protocol draft).
