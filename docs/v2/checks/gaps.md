# Bar gaps

Members are checked on membership days. QQQ, SPY are checked on every session of the same window.
Alpaca stock bars: membership days from 2023-01-01 through 2026-04-30. Both raw and all must exist.
Tiingo stock bars: membership days from 2011-01-01 through 2026-04-30, for symbols that were members on any session from 2012-01-03.
Option bars: membership days from 2024-01-02 through 2026-04-30. A name is listed when any of those days has no option bar. Each option row includes the longest run of consecutive missing member sessions.
Stock gaps: add a row to data/ticker_alias.csv if the query symbol differs, then rerun that pull. Option gaps: a long missing run means a failed pull, so rerun pull_options. Single missing days can be sessions with no trade.
Empty and error units: the latest job_log row of each download unit that is empty or error. An older ok row with 0 rows or note 404 no data is listed as empty. A rerun requests those units again.

## Alpaca stock bars

| Ticker | Expected | Present | Missing | First missing | Last missing |
| --- | --- | --- | --- | --- | --- |
| ANSS | 642 | 635 | 7 | 2025-07-17 | 2025-07-25 |

## Tiingo stock bars

| Ticker | Expected | Present | Missing | First missing | Last missing |
| --- | --- | --- | --- | --- | --- |
| ANSS | 1404 | 1398 | 6 | 2025-07-18 | 2025-07-25 |
| APOL | 497 | 0 | 497 | 2011-01-03 | 2012-12-21 |
| BMC | 643 | 0 | 643 | 2011-01-03 | 2013-07-24 |
| BRCM | 1223 | 0 | 1223 | 2011-01-03 | 2015-11-10 |
| ESRX | 2007 | 2006 | 1 | 2018-12-21 | 2018-12-21 |
| KHC | 2723 | 2722 | 1 | 2015-07-02 | 2015-07-02 |
| LIFE | 663 | 0 | 663 | 2011-01-03 | 2013-08-21 |
| LLTC | 1459 | 201 | 1258 | 2011-01-03 | 2015-12-31 |
| LMCA | 780 | 760 | 20 | 2012-12-24 | 2015-07-16 |
| STRZA | 42 | 0 | 42 | 2013-01-15 | 2013-03-15 |
| XLNX | 2803 | 2799 | 4 | 2022-02-15 | 2022-02-18 |

## Option bars

| Ticker | Expected | Present | Missing | Longest run | First missing | Last missing |
| --- | --- | --- | --- | --- | --- | --- |
| AAPL | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| ABNB | 584 | 539 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| ADBE | 584 | 539 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| ADI | 584 | 539 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| ADP | 584 | 539 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| ADSK | 584 | 539 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| AEP | 584 | 539 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| AMAT | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| AMD | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| AMGN | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| AMZN | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| ANSS | 392 | 322 | 70 | 45 | 2024-01-02 | 2025-07-25 |
| ASML | 584 | 539 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| AVGO | 584 | 539 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| AZN | 513 | 468 | 45 | 45 | 2024-01-02 | 2024-03-06 |
| BIIB | 495 | 483 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| BKNG | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| BKR | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CCEP | 584 | 567 | 17 | 12 | 2024-01-02 | 2025-10-10 |
| CDNS | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CDW | 495 | 483 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CEG | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CHTR | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CMCSA | 584 | 571 | 13 | 11 | 2024-01-02 | 2026-01-05 |
| COST | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CPRT | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CRWD | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CSCO | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CSGP | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CSX | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CTAS | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| CTSH | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| DASH | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| DDOG | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| DLTR | 222 | 210 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| DXCM | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| EA | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| EXC | 584 | 571 | 13 | 11 | 2024-01-02 | 2025-09-10 |
| FANG | 584 | 565 | 19 | 11 | 2024-01-02 | 2025-09-10 |
| FAST | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| FER | 89 | 73 | 16 | 5 | 2025-12-24 | 2026-04-23 |
| FTNT | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| GEHC | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| GFS | 495 | 483 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| GILD | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| GOOG | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| GOOGL | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| HON | 584 | 570 | 14 | 11 | 2024-01-02 | 2025-10-30 |
| IDXX | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| ILMN | 246 | 233 | 13 | 11 | 2024-01-02 | 2024-06-25 |
| INTC | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| INTU | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| ISRG | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| KDP | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| KHC | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| KLAC | 584 | 571 | 13 | 11 | 2024-01-02 | 2025-09-10 |
| LIN | 532 | 531 | 1 | 1 | 2025-09-10 | 2025-09-10 |
| LRCX | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| LULU | 495 | 483 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MAR | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MCHP | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MDB | 345 | 333 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MDLZ | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MELI | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| META | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MNST | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MRNA | 246 | 234 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MRVL | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MSFT | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| MU | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| NFLX | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| NVDA | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| NXPI | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| ODFL | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| ON | 495 | 483 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| ORLY | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| PANW | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| PAYX | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| PCAR | 584 | 564 | 20 | 11 | 2024-01-02 | 2025-12-31 |
| PDD | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| PEP | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| PYPL | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| QCOM | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| QQQ | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| REGN | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| ROP | 584 | 571 | 13 | 11 | 2024-01-02 | 2025-04-15 |
| ROST | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| SBUX | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| SIRI | 119 | 107 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| SNPS | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| SOLS | 5 | 0 | 5 | 5 | 2025-10-30 | 2025-11-05 |
| SPLK | 52 | 40 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| SPY | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| TEAM | 575 | 563 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| TMUS | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| TRI | 192 | 190 | 2 | 1 | 2025-09-04 | 2025-12-04 |
| TSLA | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| TTD | 495 | 483 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| TTWO | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| TXN | 584 | 572 | 12 | 11 | 2024-01-02 | 2024-02-02 |
| VRSK | 584 | 570 | 14 | 11 | 2024-01-02 | 2025-02-13 |
| VRTX | 584 | 571 | 13 | 11 | 2024-01-02 | 2024-03-18 |
| VSNT | 4 | 0 | 4 | 4 | 2026-01-05 | 2026-01-08 |
| WBA | 138 | 125 | 13 | 11 | 2024-01-02 | 2024-03-18 |
| WBD | 584 | 571 | 13 | 11 | 2024-01-02 | 2024-03-18 |
| WDAY | 584 | 571 | 13 | 11 | 2024-01-02 | 2024-03-18 |
| XEL | 584 | 571 | 13 | 11 | 2024-01-02 | 2024-03-18 |
| ZS | 584 | 570 | 14 | 11 | 2024-01-02 | 2024-05-13 |

## Empty and error units

| Job | Unit | Status | Note |
| --- | --- | --- | --- |
| pull_options | underlying=ABNB expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ABNB expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ABNB expiry=2024-02-16 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ABNB expiry=2024-03-15 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ABNB expiry=2024-04-19 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ABNB expiry=2024-05-17 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ABNB expiry=2024-06-21 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ABNB expiry=2024-07-03 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ABNB expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADBE expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADBE expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADBE expiry=2024-02-16 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ADBE expiry=2024-03-15 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ADBE expiry=2024-04-19 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ADBE expiry=2024-05-17 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ADBE expiry=2024-06-21 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ADBE expiry=2024-07-03 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=ADI expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADI expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADI expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADI expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADP expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADP expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADP expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADSK expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADSK expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ADSK expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AEP expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AEP expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AEP expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ALNY expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ALNY expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ALNY expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AMGN expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2025-07-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2025-08-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2025-09-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2025-10-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2025-11-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2025-12-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2026-01-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2026-02-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2026-03-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2026-04-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2026-05-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2026-06-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ANSS expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=APP expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=APP expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ARM expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ARM expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ASML expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ASML expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AVGO expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AVGO expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AVGO expiry=2024-02-16 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=AVGO expiry=2024-03-15 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=AVGO expiry=2024-04-19 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=AVGO expiry=2024-05-17 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=AVGO expiry=2024-06-21 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=AVGO expiry=2024-07-03 start=2024-02-05 end=2024-03-06 | empty |  |
| pull_options | underlying=AXON expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AXON expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AXON expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AXON expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AZN expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AZN expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=AZN expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=BIIB expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=BKNG expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=BKR expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CCEP expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CCEP expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CDW expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CEG expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CMCSA expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CPRT expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CSCO expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CSGP expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CTAS expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=CTSH expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=DASH expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=DXCM expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=EA expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=EXC expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FANG expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FAST expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FAST expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-03-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-04-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-05-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-06-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-07-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-08-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-09-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-10-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-11-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2024-12-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2025-01-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2025-02-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FER expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=FTNT expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=GEHC expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=GFS expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=HON expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=IDXX expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ILMN expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ILMN expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=INSM expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=INTU expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=KDP expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=KHC expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=KLAC expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=KLAC expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=LIN expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=LRCX expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=LULU expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=MAR expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=MCHP expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=MDLZ expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=MDLZ expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=MNST expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=MNST expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=MPWR expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=MPWR expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=NXPI expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ON expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ORLY expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=PAYX expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=PAYX expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=PCAR expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=PEP expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=PYPL expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ROP expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ROST expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SBUX expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SHOP expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SIRI expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-03-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-04-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-05-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-06-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-07-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-08-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-09-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-10-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-11-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2024-12-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2025-01-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNDK expiry=2025-02-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SNPS expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-03-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-04-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-05-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-06-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-07-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-08-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-09-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-10-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-11-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2024-12-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-01-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-02-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-03-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-04-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-05-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-06-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-07-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-08-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-09-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2025-10-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SOLS expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2024-07-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2024-08-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2024-09-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2024-10-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2024-11-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2024-12-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-01-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-02-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-03-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-04-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-05-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-06-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-07-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-08-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-09-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-10-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-11-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2025-12-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2026-01-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2026-02-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2026-03-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2026-04-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2026-05-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2026-06-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=SPLK expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=STX expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=TEAM expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=TMUS expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=TRI expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=TTD expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=TTWO expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=TTWO expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=TXN expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VRSK expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VRSK expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VRTX expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-01-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-02-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-03-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-04-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-05-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-06-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-07-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-08-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-09-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-10-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-11-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2024-12-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-01-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-02-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-03-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-04-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-05-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-06-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-07-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-08-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-09-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-10-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-11-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2025-12-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2026-01-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=VSNT expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2025-09-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2025-10-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2025-11-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2025-12-19 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2026-01-16 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2026-02-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2026-03-20 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2026-04-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2026-05-15 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2026-06-18 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WBA expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WDAY expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WDAY expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=WMT expiry=2026-08-21 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=XEL expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_options | underlying=ZS expiry=2026-07-17 start=2024-01-02 end=2026-04-30 | empty |  |
| pull_sec | facts cik=1067491 | empty |  |
| pull_sec | facts cik=1075124 | empty |  |
| pull_sec | facts cik=1175580 | empty |  |
| pull_sec | facts cik=1468091 | empty |  |
| pull_sec | facts cik=1468522 | empty |  |
| pull_sec | facts cik=1650107 | empty |  |
| pull_sec | facts cik=1709048 | empty |  |
| pull_sec | facts cik=2071668 | empty |  |
| pull_sec | facts cik=839923 | empty |  |
| pull_sec | facts cik=901832 | empty |  |
| pull_sec | facts cik=912958 | empty |  |
| pull_tiingo | ticker=ANSS query=ANSS start=2011-01-01 end=2026-04-30 | empty |  |
| pull_tiingo | ticker=BMC query=BMC start=2011-01-01 end=2026-04-30 | empty |  |
| pull_tiingo | ticker=ENDP query=ENDP start=2011-01-01 end=2026-04-30 | empty | 404 no data |
| pull_tiingo | ticker=HANS query=HANS start=2011-01-01 end=2026-04-30 | empty | 404 no data |
| pull_tiingo | ticker=KFT query=KFT start=2011-01-01 end=2026-04-30 | empty |  |
| pull_tiingo | ticker=LINTA query=LINTA start=2011-01-01 end=2026-04-30 | empty | 404 no data |
| pull_tiingo | ticker=LMCK query=LMCK start=2011-01-01 end=2026-04-30 | empty |  |
| pull_tiingo | ticker=RIMM query=RIMM start=2011-01-01 end=2026-04-30 | empty | 404 no data |
| pull_tiingo | ticker=WLTW query=WLTW start=2011-01-01 end=2026-04-30 | empty |  |
