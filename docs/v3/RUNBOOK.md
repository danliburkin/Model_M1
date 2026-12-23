# v3 count runbook

Plain steps for Dan. About 25 GB of free disk. Do not query the clones by hand: they contain rows after 2026-04-30. Do not run `dolt pull` between the count and the run.

```bash
mkdir -p ~/.local ~/Projects/M1/dolt
curl -L https://github.com/dolthub/dolt/releases/latest/download/dolt-linux-amd64.tar.gz | tar xz -C ~/.local
export PATH="$HOME/.local/dolt-linux-amd64/bin:$PATH"
cd ~/Projects/M1/dolt
dolt clone --depth 1 post-no-preference/earnings
dolt clone --depth 1 post-no-preference/stocks
dolt clone --depth 1 post-no-preference/options
cd ~/Projects/M1/Model_M1
git fetch && git switch v3 && git pull --ff-only
source .venv/bin/activate
python -m pytest -q
python -m v3.export && python -m v3.load && python -m v3.count
git add docs/v3/COUNT.md && git commit -m "Owner: v3 count" && git push
```

The count writes `docs/v3/COUNT.md`. It does not compute a score return.

The export prints one line per file. If it stops, start it again: finished files are kept.
