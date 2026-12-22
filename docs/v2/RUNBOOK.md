# RUNBOOK: running v2 on the laptop (owner)

Plain steps, in order. Each `bash` block runs in a terminal. Text after `#` is a note, not a command.

## 1. The picture

- **Two folders, two clones of the same GitHub repository, branch `v2`:**
  - `~/Projects/M1/Model_M1` is your **lab**. Your keys (`.env`) and the data (`data/*.duckdb`) live here. You run every job here.
  - `~/Projects/M1/m1-build` is the **workshop**. Grok writes code here, with no keys and no data.
- **Why two folders.** In the loop Grok runs commands without asking (`--always-approve`). So it works where there is nothing to leak, and you read what it did before you publish it.
- **The loop.** `./ralph.sh 15` runs Grok up to 15 times, one task per run, in yolo mode inside its sandbox (§5.4). It stops early:
  - when a task is yours (`[DAN]`);
  - when a stage is finished;
  - when Grok has a question;
  - when a test fails.
- **The state lives in files.** Every task updates `docs/v2/STATE.md`, `docs/v2/PLAN.md` and `AGENTS.md`. If Grok runs out of tokens, another model continues from those files (§5.3).
- **Always this order**, so the two folders never conflict:
  1. workshop `git push`;
  2. lab `git pull`;
  3. your work in the lab;
  4. lab `git push`;
  5. workshop `git pull`;
  6. loop.

## 2. Git, once: freeze v1 and start v2 (lab)

Download `m1_v2_bootstrap.zip` to `~/Downloads` first.

```bash
cd ~/Projects/M1/Model_M1
git status                 # expect "nothing to commit, working tree clean"
# If it lists changes you want to keep aside:  git stash push -u -m "before v2"
git switch main
git pull --ff-only
git tag -a v1-final -m "v1 frozen before v2"
git push origin v1-final   # v1 is now kept exactly as it is; 'git checkout v1-final' shows it
git switch -c v2
git rm -r -q src scripts settings.py explore_api.py EXPLORE_API.md SPEC.md api_report.md \
  data/schema.sql data/ndx_members.json data/db_statistics.md \
  tests/test_backfill.py tests/test_compute.py tests/test_model.py tests/test_output.py \
  tests/test_publish_db_stats.py tests/test_pull.py
unzip -o ~/Downloads/m1_v2_bootstrap.zip -d .
chmod +x ralph.sh
git add -A
git status                 # read the list before committing
git commit -m "v2 start: v1 frozen at tag v1-final; protocol v2, build spec, loop files"
git push -u origin v2
git log -1 --format=%H -- docs/protocol_v2.md   # the protocol commit: from now on the protocol binds
```

Kept from v1: Stage 0 (`research/`, `docs/protocol_stage0.md`, `docs/stage0_report.md`, `research/ledger.jsonl`, `tests/test_research_stage0.py`). The branches `panel` and `hosting` stay on GitHub untouched, as reference.

S0.1 and S0.2 are already ticked in `PLAN.md`: you do them now, in §2 and §3.

## 3. Once: the workshop, Python and Grok

```bash
cd ~/Projects/M1
git clone https://github.com/danliburkin/Model_M1.git m1-build
cd m1-build
git switch v2
python3 --version          # must be 3.11 or newer
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install pytest duckdb==1.1.3 pandas numpy scipy statsmodels "scikit-learn>=1.4,<1.14" requests \
  python-dotenv exchange_calendars streamlit plotly \
  "nasdaq-100-ticker-history @ git+https://github.com/jmccarrell/n100tickers@4ce85254b67f27540abedbb93a109687eafe39f0"
python -m pytest -q        # Stage 0 tests: all should pass
git config user.name "Grok builder"                            # commits made here are marked as Grok's
git config user.email "$(git config --global user.email)"      # your e-mail, stored inside this folder
cat /sys/kernel/security/lsm                                   # must contain the word landlock (§5.4)
curl -fsSL https://x.ai/cli/unified/install.sh | bash          # installs the Grok Build CLI ('grok')
```

Every package is installed now, because in the loop Grok has no network (§5.4).

Open a new terminal, then:

```bash
cd ~/Projects/M1/m1-build
grok                       # the first run opens the browser to sign in; then close it with Ctrl+C
```

In the lab, a virtual environment as well:

```bash
cd ~/Projects/M1/Model_M1
python3 -m venv .venv      # skip if .venv already exists
```


## 4. Keys, once (lab only)

Edit `~/Projects/M1/Model_M1/.env`. Never copy it to the workshop.

```
ALPACA_API_KEY_ID=...
ALPACA_API_SECRET_KEY=...
TIINGO_API_KEY=...
SEC_USER_AGENT=Dan Liburkin your.email@example.com
```

- Tiingo needs a free account at tiingo.com.
- SEC asks for a name and an e-mail in the `User-Agent`, and allows at most 10 requests a second.
- Your old Polygon and FRED keys can stay in the file; v2 does not use them.

## 5. Running the loop

### 5.1 Start or continue

```bash
cd ~/Projects/M1/m1-build
source .venv/bin/activate
git pull                   # brings in what you committed in the lab (ticked [DAN] tasks, check files)
rm -f .ralph/STOP
systemd-inhibit --what=idle:sleep ./ralph.sh 15   # at most 15 tasks; the laptop does not sleep meanwhile
```

To leave it alone: charger in, lid open. The first session runs S0.3 to S1.5 and stops at S1.6, which needs your keys.

### 5.2 When it stops

```bash
cat .ralph/STOP            # why it stopped and what you do next
git log --oneline -15      # what it did, one line per task
less docs/v2/STATE.md      # where things stand; q quits
python -m pytest -q        # see the tests pass yourself
git push                   # publish its commits
```

Then in the lab:

```bash
cd ~/Projects/M1/Model_M1
git pull
source .venv/bin/activate
pip install -e ".[dev]"    # after S0.3, and again whenever pyproject.toml changes
```

### 5.3 Another model

- **Claude Code:** `AGENT="claude --dangerously-skip-permissions -p" ./ralph.sh 10`. Grok's sandbox does not apply, so only the folder separation protects you.
- **Any other command-line agent** that takes the prompt as its last argument and exits when done: put that command in `AGENT`.
- **A chat model with no command line:**
  - Give it `.ralph/PROMPT.md`, `docs/v2/STATE.md`, `docs/v2/PLAN.md`, `AGENTS.md` and the files the task names.
  - Apply its changes, run `python -m pytest -q`, then commit with the task number.
- **If a run was cut in the middle** (tokens ran out), put the half-done work aside, then start again:

```bash
git status                                   # shows half-done files
git stash push -u -m "interrupted run"       # set them aside (recoverable)
./ralph.sh 10
```

### 5.4 Yolo mode and the sandbox

- **Yolo.** `ralph.sh` starts Grok with `--always-approve`, whose alias is `--yolo`: it never asks before running a command.
- **The wall.** It also passes `--sandbox strict`. Grok's commands can read and write only the workshop folder (plus system files, `~/.grok` and temp), and they have no network.
- **What Grok cannot do in yolo mode:**
  - open your `.env`, your SSH keys or the lab's data;
  - delete anything outside the workshop;
  - `pip install`;
  - `git push`.
- **Landlock.** Linux enforces the wall with Landlock. Ubuntu turns it on by default since 22.04. `ralph.sh` checks for it and refuses to start without it.
- **If the check fails:** `cat /sys/kernel/security/lsm` does not list `landlock`.
  - `SANDBOX=off ./ralph.sh 15` runs without the wall. Then only the folder separation protects you.
- **If a task needs something the wall blocks:** Grok writes it in STATE.md and stops.
  - `SANDBOX=workspace ./ralph.sh 15` is the middle setting: Grok reads everywhere, writes only the workshop, and has network.
- **Cost.** Each run is one Grok session. The number after `./ralph.sh` is the cap.

## 6. Your tasks, stage by stage (lab, virtual environment active)

`python -m v2.<job>` runs one job. Download jobs log every request and can be rerun: a rerun continues where it stopped.

### 6.1 Stage 1: sources and checks (task S1.6)

```bash
python -m v2.calendar_job
python -m v2.members
python -m v2.ciks                 # lists tickers with no SEC CIK
```

- **CIK gaps.** For each ticker listed, look up its CIK on EDGAR company search (https://www.sec.gov/edgar/search/) and add a row to `data/cik_manual.csv`. Then rerun `python -m v2.ciks` until nothing is listed.

```bash
python -m v2.checks membership    # writes docs/v2/checks/membership.md
python -m v2.checks prices        # writes docs/v2/checks/prices.md: three checks, PASS or FAIL
```

- **Membership.** In `membership.md`, fill the Nasdaq announcement for each of the 15 changes. Any mismatch: stop and write it in STATE.md.
- **Prices.** A FAIL in `prices.md` stops S1 (Alpaca feed) or switches S2 to the survivor fallback (CELG). Write your decision in STATE.md.

```bash
git add docs/v2/checks data/cik_manual.csv docs/v2/PLAN.md docs/v2/STATE.md
git commit -m "S1.6 source checks and CIK map" && git push
```

### 6.2 Stage 2: the pilot (task S2.9)

```bash
python -m v2.pull_stocks --universe s1 --start 2025-01-02 --end 2025-01-31
python -m v2.checks pilot-pick    # prints the median member; call it XYZ below
python -m v2.pull_stocks --tickers AAPL,MSFT,NVDA,QQQ,SPY,XYZ --start 2023-01-01 --end 2025-02-28
python -m v2.pull_tiingo --tickers AAPL,MSFT,NVDA,QQQ,SPY,XYZ
python -m v2.pull_rates --years 2024 2025
python -m v2.pull_options --tickers AAPL,MSFT,NVDA,QQQ,SPY,XYZ --start 2025-02-03 --end 2025-02-28
python -m v2.export
python -m v2.surface --start 2025-02-03 --end 2025-02-28
python -m v2.synthetic            # writes docs/v2/checks/synthetic.md
python -m v2.checks pilot         # writes docs/v2/checks/pilot.md
streamlit run app/gui.py          # opens the browser; Ctrl+C in the terminal stops it
```

- **What to look at.** On the Surface page, step through the days. You expect:
  - smiles that bend upward, higher on the put side;
  - fitted lines through the dots;
  - few NULLs for AAPL, MSFT, NVDA, QQQ and SPY, and more for XYZ.
- **Decide.**
  - Coverage is enough: proceed.
  - Coverage fails: one amendment of the protocol §3 numbers, committed before any outcome is computed.
- Write the decision in STATE.md, then commit and push.

### 6.3 Stage 3: full downloads (task S3.3)

```bash
systemd-inhibit --what=idle:sleep python -m v2.downloads
```

The runner starts these jobs in order. Running it again resumes: each job skips units that are already `ok`.

- `python -m v2.pull_stocks --universe s1 --start 2023-01-01 --end 2026-04-30`
- `python -m v2.pull_rates --years 2023 2024 2025 2026`    # rows after 2026-04-30 are dropped
- `python -m v2.pull_options --universe s1`    # roughly 19,000 requests, about 2 hours at the set pace
- `python -m v2.pull_tiingo --universe s2`     # about 240 symbols, one request each; paced, several hours
- `python -m v2.pull_sec filings`              # member CIKs only; the job prints how many it will request
- `python -m v2.pull_sec documents`            # Item 2.02 member filings 2011-12-01 to 2026-04-30; about 5,000 at 0.15 s each; the job prints the count
- `python -m v2.pull_sec facts`                # member CIKs only; the job prints how many it will request
- `python -m v2.checks gaps`                   # members with missing bars
- `python -m v2.checks sec`                    # acceptance times and CIK gaps
- `python -m v2.checks reused`                 # member years with no 10-K, 10-Q, 20-F or 40-F

- **Progress.** Read each `pull_*` job from its flushed lines: units planned, done and to pull; one line per unit; totals at the end. The same events are appended to `data/progress.jsonl`. The database is locked while a job runs.
- **Dashboard.** In another terminal: `streamlit run app/downloads.py`. It reads only `data/progress.jsonl` and refreshes every 30 seconds. Open the local address Streamlit prints (usually http://127.0.0.1:8501). Ctrl+C stops the page. The download run keeps going.
- **Gaps.** Aliases are for stock gaps: for each stock symbol in `gaps.md`, add a row to `data/ticker_alias.csv` (for example a renamed company), then rerun that pull. For an option name, a long run of missing sessions means a failed pull (rerun `pull_options`), while single missing days can be sessions with no trade (B§0.4).
- **Reused tickers.** The years in `reused.md` are candidates to check. Edit `data/cik_manual.csv` only when the mapped CIK is the wrong company, then rerun `python -m v2.ciks` and `python -m v2.pull_sec filings`.

```bash
python -m v2.export
git add docs/v2/checks data/ticker_alias.csv docs/v2/PLAN.md docs/v2/STATE.md
git commit -m "S3.3 full downloads" && git push
```

### 6.3b Stage 3: 2026 rates, aliases and reused tickers (task S3.4)

```bash
python -m v2.pull_rates --years 2026    # rows after 2026-04-30 are dropped
```

### 6.4 Stage 4: the surface for all names (task S4.3)

```bash
python -m v2.surface
python -m v2.checks coverage
streamlit run app/gui.py          # Panel map and Company pages
```

### 6.5 Stage 5: earnings inputs (task S5.4)

```bash
python -m v2.events
python -m v2.surprises
python -m v2.checks events
```

### 6.6 Stage 6: the studies, once each (task S6.6)

```bash
git tag -a v2-runs -m "code used for the v2 study runs" && git push origin v2-runs
python -m v2.study_hv
python -m v2.study_hs1
python -m v2.study_e1e3
python -m v2.study_e2
python -m v2.holm
git add research/ledger.jsonl research/fits.jsonl docs/v2/PLAN.md docs/v2/STATE.md
git commit -m "S6.6 v2 study runs" && git push
```

- Run each study once. A rerun after a bug fix is a new ledger line that states the reason (protocol §0).
- Nothing changes after results are seen.

### 6.7 Stage 7: results (task S7.3)

```bash
python -m v2.results              # writes docs/v2/RESULTS.md
streamlit run app/gui.py          # Results page
```

## 7. When something goes wrong

- **The loop stopped on failing tests.**
  - `tail -50 .ralph/loop.log` shows the failure.
  - Start the loop again: the next run repairs the tests before doing anything else.
- **Grok did something wrong.**
  - Find it with `git log --oneline`.
  - Undo it with `git revert <commit>`, which keeps history and is safe.
  - Write a line in STATE.md "Open problems" so the next run knows.
- **A download stopped** (network, rate limit): rerun the same command. It continues.
- **"Database is locked".** Another program has the file open, usually the GUI. Stop it with Ctrl+C and rerun.
- **Grok asks a question** (`.ralph/STOP`): answer it in STATE.md under "Open problems", commit and push in the lab, then `git pull` in the workshop and `rm .ralph/STOP`.
