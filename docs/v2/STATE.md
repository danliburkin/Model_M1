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
- S0.1 and S0.2 are done by the owner at setup. The builder starts at S0.3.

## Last task
- 2026-12-17: bootstrap files written by Claude (BUILD.md, PLAN.md, STATE.md, AGENTS.md, `.ralph/PROMPT.md`, `ralph.sh`, RUNBOOK.md, protocol draft).

## Next
- S0.3 [AGENT].

## Test status
- Not run yet for v2. Stage 0 code under `research/` has its own tests (`tests/test_research_stage0.py`).

## Decisions (builder level, beyond BUILD.md §5)
- (none yet)

## Deviations from BUILD.md or the protocol
- (none yet)

## Open problems and questions for the owner
- (none yet)

## Stage summaries
- (none yet)

## History
- 2026-12-17 Bootstrap.
