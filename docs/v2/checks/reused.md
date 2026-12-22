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
| MICC | 2011 | 2071668 | 101 |
| PRGO | 2011 | 1585364 | 18 |
| PRGO | 2012 | 1585364 | 250 |
| SPLK | 2024 | 1353283 | 52 |
| VIP | 2013 | 1844971 | 44 |
| VIP | 2014 | 1844971 | 252 |
| VIP | 2015 | 1844971 | 244 |
