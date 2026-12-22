# Reused or wrongly mapped tickers

A member symbol and calendar year is listed when the symbol has membership days and a CIK mapped on those days filed no 10-K, 10-Q, 20-F, 40-F in that year.
The CIK is the cik_map row whose dates cover the membership day.
One periodic filing in the calendar year is enough, including a single 20-F.
Unmapped membership days are listed by checks sec, not here.
For each listed year, correct data/cik_manual.csv, then rerun ciks and pull_sec.

## Known cases

These symbols are listed whether or not they fail (STATE.md, 2026-12-18).

| Ticker | Years with no periodic filing |
| --- | --- |
| LMCA | none |
| FOXA | none |
| FOX | none |
| GOOG | none |
| GOOGL | none |
| NWSA | none |
| AVGO | 2016 |
| SIRI | none |
| DELL | none |
| SNDK | none |

## Years with no periodic filing

| Ticker | Year | CIK | Membership days |
| --- | --- | --- | --- |
| ARM | 2026 | 1973239 | 82 |
| AVGO | 2016 | 1441634 | 19 |
| SPLK | 2024 | 1353283 | 52 |
