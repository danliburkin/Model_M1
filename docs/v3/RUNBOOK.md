# v3 runbook

Plain steps for Dan. About 25 GB of free disk. Do not query the clones by hand: they contain rows after 2026-04-30. Do not run `dolt pull` after the export has started.

## 1. Install Dolt and download, once

```bash
mkdir -p ~/.local ~/Projects/M1/dolt
curl -L https://github.com/dolthub/dolt/releases/latest/download/dolt-linux-amd64.tar.gz | tar xz -C ~/.local
export PATH="$HOME/.local/dolt-linux-amd64/bin:$PATH"
cd ~/Projects/M1/dolt
systemd-inhibit --what=idle:sleep bash -c 'for db in earnings stocks options; do dolt clone --depth 1 post-no-preference/$db; done; du -sh *'
```

## 2. Count

Close the browser first.

```bash
export PATH="$HOME/.local/dolt-linux-amd64/bin:$PATH"
cd ~/Projects/M1/Model_M1
git fetch && git switch v3 && git pull --ff-only
source .venv/bin/activate
python -m pytest -q tests/test_v3_*.py
systemd-inhibit --what=idle:sleep bash -c 'python -m v3.export && python -m v3.load && python -m v3.count'
git add docs/v3/COUNT.md && git commit -m "Owner: v3 count" && git push
```

The export prints one line per file. If it stops, start it again: finished files are kept. The count writes `docs/v3/COUNT.md`. It does not compute a score return.

## 3. The one run

Only when `docs/v3/COUNT.md` ends with "go" and the code has been checked.

```bash
cd ~/Projects/M1/Model_M1
git pull --ff-only
source .venv/bin/activate
python -m pytest -q tests/test_v3_*.py
python -m v3.run
git add docs/v3/RESULT.md research/ledger.jsonl && git commit -m "Owner: v3 run" && git push
```

`v3.run` first counts again, so the readings follow the committed rules. It does not start below 15,000 reports, after an earlier run, or with uncommitted code.
