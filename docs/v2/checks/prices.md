# Price-source checks

Feed, volume, the NVDA split, and CELG.
PASS meets the rule. FAIL is the failure named in the protocol.
EXPLAIN means the volume ratio does not qualify until the gap is written here.

## Feed

Status: PASS

AAPL on 2026-04-30, feed=sip, adjustment=raw.
Bar on that session: yes.

| URL | Status | Rows |
| --- | --- | --- |
| https://data.alpaca.markets/v2/stocks/bars?symbols=AAPL&timeframe=1Day&start=2026-04-30&end=2026-04-30&limit=10000&adjustment=raw&feed=sip | 200 | 1 |

## Volume

Status: PASS

Median of Alpaca raw volume divided by Tiingo volume, over the 10 sessions ending 2026-04-30.
Median ratio: 1.0034.
PASS is 0.7 to 1.3. Below 0.15 is FAIL.

| Date | Alpaca volume | Tiingo volume | Ratio |
| --- | --- | --- | --- |
| 2026-04-17 | 61597694 | 61436228 | 1.0026 |
| 2026-04-20 | 36649162 | 36590169 | 1.0016 |
| 2026-04-21 | 50375502 | 50209755 | 1.0033 |
| 2026-04-22 | 43403761 | 43249204 | 1.0036 |
| 2026-04-23 | 33551842 | 33399639 | 1.0046 |
| 2026-04-24 | 38318683 | 38157110 | 1.0042 |
| 2026-04-27 | 41535873 | 41466762 | 1.0017 |
| 2026-04-28 | 40172718 | 40018940 | 1.0038 |
| 2026-04-29 | 30201056 | 30047869 | 1.0051 |
| 2026-04-30 | 92016751 | 91848230 | 1.0018 |

| URL | Status | Rows |
| --- | --- | --- |
| https://data.alpaca.markets/v2/stocks/bars?symbols=AAPL&timeframe=1Day&start=2026-04-17&end=2026-04-30&limit=10000&adjustment=raw&feed=sip | 200 | 10 |
| https://api.tiingo.com/tiingo/daily/AAPL/prices?startDate=2026-04-17&endDate=2026-04-30 | 200 | 10 |

## Split

Status: PASS

NVDA 10:1 effective 2024-06-10. Previous session 2024-06-07.
Alpaca raw close ratio: 9.9259.
Alpaca adjusted close ratio: 0.9926.
Tiingo close ratio: 9.9259.
Tiingo adjusted close ratio: 0.9926.
Tiingo split factor: 10.0000.
Alpaca implied factor: 10.0002.
The raw ratio should be within 15% of 10. The adjusted ratio should be within 15% of 1. The Tiingo split factor should be 10.

| URL | Status | Rows |
| --- | --- | --- |
| https://data.alpaca.markets/v2/stocks/bars?symbols=NVDA&timeframe=1Day&start=2024-06-07&end=2024-06-10&limit=10000&adjustment=raw&feed=sip | 200 | 2 |
| https://data.alpaca.markets/v2/stocks/bars?symbols=NVDA&timeframe=1Day&start=2024-06-07&end=2024-06-10&limit=10000&adjustment=all&feed=sip | 200 | 2 |
| https://api.tiingo.com/tiingo/daily/NVDA/prices?startDate=2024-06-07&endDate=2024-06-10 | 200 | 2 |

## Delisted name

Status: FAIL

EXPLAIN (owner, 2026-12-18, decided after seeing this result): Tiingo has CELG's full history through its last trading date, 2019-11-20 (Nasdaq alert ECA2019-65; suspension effective 2019-11-21). It adds one stray row on 2019-11-22 (close 108.24, the same as 2019-11-20; volume 114,302). History is present, so the protocol §1.3 survivor fallback does not apply.

CELG from 2019-01-02 through 2019-12-31.
First date: 2019-01-02. Last date: 2019-11-22. Rows: 226.
Protocol §1.3: the S2 universe becomes the members on 2026-04-30, and every S2 result says it was estimated on that survivor sample.

| URL | Status | Rows |
| --- | --- | --- |
| https://api.tiingo.com/tiingo/daily/CELG/prices?startDate=2019-01-02&endDate=2019-12-31 | 200 | 226 |
