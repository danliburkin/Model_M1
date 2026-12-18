#!/usr/bin/env bash
# Ralph loop: one builder task per agent run, state kept in files.
# Usage:        ./ralph.sh [max_runs]          (default 15)
# Grok runs with --always-approve (its "yolo" mode) inside its strict sandbox:
# no network for commands, no reading or writing outside this folder.
# Other agent:  AGENT="claude --dangerously-skip-permissions -p" ./ralph.sh 5   (no sandbox)
set -u
cd "$(dirname "$0")"
MAX_RUNS="${1:-15}"
SANDBOX="${SANDBOX:-strict}"

if [ -f .env ]; then
  echo "Refusing to run: .env is in this folder. Run the loop in the workshop folder (RUNBOOK section 3)."
  exit 2
fi
if [ -z "${AGENT:-}" ]; then
  if [ "$SANDBOX" != "off" ] && ! grep -qw landlock /sys/kernel/security/lsm 2>/dev/null; then
    echo "Landlock is not active on this kernel, so Grok's sandbox cannot hold. See RUNBOOK section 5.4."
    exit 3
  fi
  AGENT="grok --no-auto-update --always-approve --sandbox $SANDBOX --output-format plain -p"
fi
if [ -f .venv/bin/activate ]; then
  source .venv/bin/activate
fi
mkdir -p .ralph

for run in $(seq 1 "$MAX_RUNS"); do
  if [ -f .ralph/STOP ]; then
    echo "STOP: $(cat .ralph/STOP)"
    exit 0
  fi
  echo "=== run $run of $MAX_RUNS, $(date '+%Y-%m-%d %H:%M:%S')" | tee -a .ralph/loop.log
  $AGENT "$(cat .ralph/PROMPT.md)" 2>&1 | tee -a .ralph/loop.log
  if ! python -m pytest -q >> .ralph/loop.log 2>&1; then
    echo "Tests fail after run $run. Loop stopped. Read the end of .ralph/loop.log." | tee -a .ralph/loop.log
    exit 1
  fi
done
echo "Finished $MAX_RUNS runs. Read docs/v2/STATE.md and git log."
