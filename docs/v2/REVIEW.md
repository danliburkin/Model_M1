# Review tasks

A review task (`S<stage>.R...` in PLAN.md) reads code against `docs/v2/BUILD.md` (B§) and `docs/protocol_v2.md` (P§) and writes `docs/v2/reviews/<task id>.md`. It fixes nothing: the owner reads the file and turns accepted findings into tasks. The reviewer is usually the model that wrote the code and its tests, so a passing test proves little. Look hardest where the code and its test share one reading of the spec.

Bugs that passed their own tests before:
- `pull_options` resume ignored the date window, so the full download would have skipped every pilot pair (fixed in S3.0a).
- The SEC name parser was tested on an invented sample. The real file starts with empty-name lines, and the parser crashed on the first one.
- The first CELG check used a stricter rule than P§2.4.3 (fixed in S1.7).

## Rules (for a review, these replace steps 3 to 5 of `.ralph/PROMPT.md`)
- Change no code, test, SQL, config, fixture, RUNBOOK or data file, not even for a one-line bug.
- You may run `python -m pytest -q` and short `python -c` snippets on fixtures or an in-memory DuckDB. No network, nothing under `data/`.
- PLAN.md: tick your own box and nothing else. Do not add tasks: findings go only in the review file.
- STATE.md: rewrite Now, Last task and Next as usual. Add no Decisions, Deviations, Stage summaries or AGENTS.md Learnings.

## Scope
The task line names tasks or modules.
- Tasks: find each task's commit with `git log --oneline` (its message starts with the task id). Read its full diff, then each changed file in full, and the callers of each changed function.
- Modules: read each named module in full, the SQL files it runs, the `v2` modules it imports, and its tests.
- Read the B§ and P§ sections they cite, BUILD Appendix A for each API they call, and the RUNBOOK sections named in the task line.

## Checklist
Write one line per item: what you compared (file:line against B§ or P§) and the result. If an item does not apply, say why in a few words.
1. Spec match. Thresholds, dates, inclusive or exclusive ends, units, filters and their order, against the B§ and P§ text. A rule stricter or looser than the text is a finding, and so is a deviation recorded in STATE.md that can change results.
2. Real input. For each external file or response the code parses (SEC, Alpaca, Tiingo, Treasury): the fixture its tests use, and whether it follows a real sample or Appendix A, whose shapes were not all confirmed by a live call. Shapes real data can have that no fixture covers: header or empty lines, missing keys, nulls, empty or last pages, 404.
3. Reruns and failures. A job stopped halfway and run again, with the same window and with a wider one: rows skipped, duplicated or deleted that should not be. A request that still fails after its retries: does anything mark that window done?
4. Point in time. A value used for date t that was not known at t: filing date against acceptance time, restated facts, membership and CIK ranges, adjusted prices, windows that reach past t.
5. Holdout (P§0): "No row dated 2026-05-01 or later enters any table used for fitting, scoring or inspection. Only row counts and last dates may be printed." Check every read, research table, check file and GUI page in scope.
6. Tests. For the tests in scope: which compare with a value worked out independently (by hand, from the spec, from a known case), and which only with the code's own output? Any test deleted or weakened (`git diff` of `tests/` over the scope).
7. Silent drops. A filter, `except`, `continue` or `WHERE` that drops rows with no count in a check file or in the job's output.
8. Credentials. Any path by which an API key or token could reach `http_log`, a printed line, a check file or the GUI.
9. Scale. Estimate the rows of the real run (symbols × sessions × contracts or filings, from config and RUNBOOK). Flag a step whose time or memory grows badly with them: row-by-row inserts, `executemany` of millions of rows, whole tables loaded into pandas. Give the estimate. If the scope adds or changes a query on a raw or research table, time it on an in-memory table of the real run's size, before and after the change, and give both times.
10. Runbook. Each command in the RUNBOOK sections named in the task line exists with those arguments and does what the section says.
11. Review rules. Each B§10 rule that the scope touches: held or broken, with file:line.

## Findings
- A: gives wrong numbers or rows in the real run, breaks a P§ rule, loses data, leaks a credential, or makes an owner command fail.
- B: a doubt the owner must decide: the spec is silent or unclear, or the code and the spec differ in a way that may not change results.
- Nothing else: no style, naming, size or "could be cleaner".

Show an A finding by running something where you can, and paste the command and its output. If it cannot be run, quote the lines that make it certain. If you can do neither, it is B. At most 10 findings, the most serious first. "None" is a valid result. Do not pad.

## File
~~~
# Review <task id>
Scope: <tasks or modules, commit range>. Read: <B§, P§, RUNBOOK §>.
Result: <n> A, <m> B.

## Findings
### <task id>-1 (A) <file>:<line>
- Rule: <B§ or P§, with the sentence quoted>
- Code: <what it does>
- Input that shows it: <a concrete example>
- Evidence: <command and output, or the quoted lines>

## Checklist
1. Spec match: ...
(one line for each of the 11 items)
~~~
Keep the file under about 150 lines.

## Commit and stop
Commit as `<task id> review: <n> A, <m> B`.
If there is an A finding and the next unchecked task is not a review, write `.ralph/STOP`: `<task id>: <n> A findings. Owner: read docs/v2/reviews/<task id>.md.` A "Then STOP for ..." in the task line applies as well; then write both reasons.
