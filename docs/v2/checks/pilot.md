# Pilot

Sessions 2025-02-03 through 2025-02-28.
Median member TEAM, index 50 of 101 members on 2025-01-31 (counting from 0, lowest January raw dollar volume first).
That member's January dollar volume is 11685432282.38. Ties break by ticker.
Tickers: AAPL, MSFT, NVDA, QQQ, SPY, TEAM.

## Usable share

Usable means ATM30, SKEW30 and TERM are all present.
The share is usable sessions divided by the sessions in the window.
A session with no coverage row is not usable.

| Ticker | Sessions | Usable | Share |
| --- | --- | --- | --- |
| AAPL | 19 | 18 | 0.947 |
| MSFT | 19 | 18 | 0.947 |
| NVDA | 19 | 18 | 0.947 |
| QQQ | 19 | 18 | 0.947 |
| SPY | 19 | 18 | 0.947 |
| TEAM | 19 | 0 | 0.000 |

## Points, fits and statuses

One row per ticker and expiry.
Points are solved vols. Fits are smiles stored with no status.
Dividend counts sessions with an ex-date in (session, expiry].

| Ticker | Expiry | Sessions | Points | Fits | too_few_points | bad_fit | other | Dividend | no_solution |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AAPL | 2025-02-21 | 10 | 219 | 10 | 0 | 0 | 0 | 5 | 0 |
| AAPL | 2025-03-21 | 19 | 436 | 19 | 0 | 0 | 0 | 5 | 0 |
| AAPL | 2025-04-17 | 19 | 403 | 19 | 0 | 0 | 0 | 5 | 0 |
| AAPL | 2025-05-16 | 19 | 385 | 19 | 0 | 0 | 0 | 19 | 0 |
| AAPL | 2025-06-20 | 7 | 153 | 7 | 0 | 0 | 0 | 7 | 0 |
| MSFT | 2025-02-21 | 10 | 294 | 10 | 0 | 0 | 0 | 10 | 0 |
| MSFT | 2025-03-21 | 19 | 615 | 19 | 0 | 0 | 0 | 12 | 0 |
| MSFT | 2025-04-17 | 19 | 575 | 19 | 0 | 0 | 0 | 12 | 0 |
| MSFT | 2025-05-16 | 19 | 526 | 19 | 0 | 0 | 0 | 19 | 0 |
| MSFT | 2025-06-20 | 7 | 208 | 7 | 0 | 0 | 0 | 7 | 0 |
| NVDA | 2025-02-21 | 10 | 572 | 10 | 0 | 0 | 0 | 0 | 0 |
| NVDA | 2025-03-21 | 19 | 980 | 19 | 0 | 0 | 0 | 19 | 0 |
| NVDA | 2025-04-17 | 19 | 247 | 19 | 0 | 0 | 0 | 19 | 0 |
| NVDA | 2025-05-16 | 19 | 247 | 19 | 0 | 0 | 0 | 19 | 0 |
| NVDA | 2025-06-20 | 7 | 392 | 7 | 0 | 0 | 0 | 7 | 0 |
| QQQ | 2025-02-21 | 10 | 623 | 10 | 0 | 0 | 0 | 0 | 0 |
| QQQ | 2025-03-21 | 19 | 844 | 19 | 0 | 0 | 0 | 0 | 0 |
| QQQ | 2025-04-17 | 19 | 944 | 19 | 0 | 0 | 0 | 19 | 0 |
| QQQ | 2025-05-16 | 10 | 472 | 10 | 0 | 0 | 0 | 10 | 0 |
| QQQ | 2025-06-20 | 7 | 81 | 1 | 6 | 0 | 0 | 7 | 0 |
| SPY | 2025-02-21 | 10 | 781 | 10 | 0 | 0 | 0 | 0 | 0 |
| SPY | 2025-03-21 | 19 | 2019 | 19 | 0 | 0 | 0 | 19 | 0 |
| SPY | 2025-04-17 | 19 | 1359 | 19 | 0 | 0 | 0 | 19 | 0 |
| SPY | 2025-05-16 | 19 | 840 | 19 | 0 | 0 | 0 | 19 | 0 |
| SPY | 2025-06-20 | 7 | 288 | 7 | 0 | 0 | 0 | 7 | 0 |
| TEAM | 2025-02-21 | 10 | 67 | 6 | 4 | 0 | 0 | 0 | 0 |
| TEAM | 2025-03-21 | 19 | 88 | 6 | 13 | 0 | 0 | 0 | 0 |
| TEAM | 2025-04-17 | 19 | 60 | 7 | 12 | 0 | 0 | 0 | 0 |
| TEAM | 2025-05-16 | 7 | 13 | 0 | 7 | 0 | 0 | 0 | 0 |
| TEAM | 2025-06-20 | 4 | 8 | 0 | 4 | 0 | 0 | 0 | 0 |

Expiries with a dividend in the window: AAPL 2025-02-21, AAPL 2025-03-21, AAPL 2025-04-17, AAPL 2025-05-16, AAPL 2025-06-20, MSFT 2025-02-21, MSFT 2025-03-21, MSFT 2025-04-17, MSFT 2025-05-16, MSFT 2025-06-20, NVDA 2025-03-21, NVDA 2025-04-17, NVDA 2025-05-16, NVDA 2025-06-20, QQQ 2025-04-17, QQQ 2025-05-16, QQQ 2025-06-20, SPY 2025-03-21, SPY 2025-04-17, SPY 2025-05-16, SPY 2025-06-20.

## Feature statuses

Feature status is per ticker and session. Smiles are per expiry.
A row whose features all resolved has no status word and is counted as kept.

| Ticker | Status | Sessions |
| --- | --- | --- |
| AAPL | kept | 18 |
| AAPL | no_bracket | 1 |
| MSFT | kept | 18 |
| MSFT | no_bracket | 1 |
| NVDA | kept | 18 |
| NVDA | no_bracket | 1 |
| QQQ | kept | 18 |
| QQQ | no_bracket | 1 |
| SPY | kept | 18 |
| SPY | no_bracket | 1 |
| TEAM | no_bracket | 18 |
| TEAM | outside_fit | 1 |

## Drops by filter

Each contract-day is counted once, at the first reason it is left out.
The columns run in that order: days, market, trades, vwap, strike, otm.

| Ticker | Expiry | days | market | trades | vwap | strike | otm |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AAPL | 2025-02-21 | 251 | 0 | 271 | 139 | 2 | 195 |
| AAPL | 2025-03-21 | 0 | 0 | 650 | 117 | 54 | 285 |
| AAPL | 2025-04-17 | 0 | 0 | 512 | 27 | 30 | 210 |
| AAPL | 2025-05-16 | 0 | 0 | 487 | 5 | 28 | 158 |
| AAPL | 2025-06-20 | 0 | 0 | 220 | 8 | 51 | 76 |
| MSFT | 2025-02-21 | 340 | 0 | 324 | 124 | 1 | 174 |
| MSFT | 2025-03-21 | 0 | 0 | 704 | 67 | 8 | 264 |
| MSFT | 2025-04-17 | 0 | 0 | 703 | 4 | 14 | 209 |
| MSFT | 2025-05-16 | 0 | 0 | 757 | 2 | 16 | 138 |
| MSFT | 2025-06-20 | 0 | 0 | 388 | 5 | 22 | 67 |
| NVDA | 2025-02-21 | 793 | 0 | 942 | 491 | 298 | 531 |
| NVDA | 2025-03-21 | 0 | 0 | 1744 | 232 | 816 | 744 |
| NVDA | 2025-04-17 | 0 | 0 | 397 | 87 | 414 | 226 |
| NVDA | 2025-05-16 | 0 | 0 | 411 | 40 | 441 | 212 |
| NVDA | 2025-06-20 | 0 | 0 | 1098 | 13 | 359 | 237 |
| QQQ | 2025-02-21 | 617 | 0 | 597 | 95 | 2 | 281 |
| QQQ | 2025-03-21 | 0 | 0 | 1302 | 54 | 22 | 396 |
| QQQ | 2025-04-17 | 0 | 0 | 1204 | 23 | 28 | 348 |
| QQQ | 2025-05-16 | 0 | 0 | 766 | 0 | 7 | 141 |
| QQQ | 2025-06-20 | 0 | 0 | 122 | 20 | 1 | 25 |
| SPY | 2025-02-21 | 651 | 0 | 929 | 212 | 6 | 325 |
| SPY | 2025-03-21 | 0 | 0 | 1991 | 275 | 119 | 684 |
| SPY | 2025-04-17 | 0 | 0 | 2034 | 57 | 106 | 381 |
| SPY | 2025-05-16 | 0 | 0 | 1344 | 8 | 50 | 216 |
| SPY | 2025-06-20 | 0 | 0 | 549 | 8 | 40 | 98 |
| TEAM | 2025-02-21 | 146 | 0 | 305 | 3 | 0 | 24 |
| TEAM | 2025-03-21 | 0 | 0 | 452 | 0 | 5 | 37 |
| TEAM | 2025-04-17 | 0 | 0 | 268 | 0 | 2 | 13 |
| TEAM | 2025-05-16 | 0 | 0 | 125 | 0 | 1 | 5 |
| TEAM | 2025-06-20 | 0 | 0 | 129 | 0 | 1 | 0 |

## Contracts not kept

Kept is false. The expiry is one the pilot pull would list, 2025-02-10 through 2025-06-28.

No contract was dropped.
