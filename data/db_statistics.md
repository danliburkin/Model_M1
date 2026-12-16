# Database statistics

Structure and counts only. This file contains no row values.

- Database file: `data/db.duckdb`
- File size: 60.3 MB (63,188,992 bytes)
- Tables: 8
- Views: 0
- Total table rows: 1,537,829

View row counts are listed below and are not included in the total,
because a view repeats rows that already sit in a table.

## Summary

| Object | Kind | Rows | Columns |
| --- | --- | ---: | ---: |
| main.backfill_progress | table | 6,358 | 3 |
| main.features_daily | table | 10,248 | 19 |
| main.market_daily | table | 568 | 7 |
| main.options_daily | table | 129,457 | 17 |
| main.options_empty_days | table | 1,326,382 | 2 |
| main.pull_log | table | 7,911 | 4 |
| main.signals | table | 0 | 10 |
| main.stock_daily | table | 56,905 | 9 |

## main.backfill_progress

- Kind: table
- Rows: 6,358
- Primary key: ticker, contract_ticker

| Column | Type | Nullable | Null count |
| --- | --- | --- | ---: |
| ticker | VARCHAR | no | 0 |
| contract_ticker | VARCHAR | no | 0 |
| last_date | DATE | yes | 0 |

## main.features_daily

- Kind: table
- Rows: 10,248
- Primary key: date, ticker

| Column | Type | Nullable | Null count |
| --- | --- | --- | ---: |
| date | DATE | no | 0 |
| ticker | VARCHAR | no | 0 |
| iv_atm_30dte | DOUBLE | yes | 122 |
| iv_pct_rank_252d | DOUBLE | yes | 8,658 |
| iv_minus_ewma_rv | DOUBLE | yes | 122 |
| z_iv_minus_ewma_rv | DOUBLE | yes | 2,470 |
| skew_pct_rank_252d | DOUBLE | yes | 10,248 |
| term_structure_60_30 | DOUBLE | yes | 122 |
| z_call_put_volume_ratio | DOUBLE | yes | 6,280 |
| z_5d_return | DOUBLE | yes | 0 |
| vix_level | DOUBLE | yes | 0 |
| z_vix_3d_change | DOUBLE | yes | 0 |
| vix3m_level | DOUBLE | yes | 0 |
| z_hy_oas_5d_change | DOUBLE | yes | 0 |
| dspx_level | DOUBLE | yes | 10,248 |
| cor1m_level | DOUBLE | yes | 10,248 |
| z_realized_vol_20d | DOUBLE | yes | 0 |
| cw_iv_spread | DOUBLE | yes | 4,395 |
| call_put_volume_ratio | DOUBLE | yes | 2,693 |

## main.market_daily

- Kind: table
- Rows: 568
- Primary key: date

| Column | Type | Nullable | Null count |
| --- | --- | --- | ---: |
| date | DATE | no | 0 |
| vix | DOUBLE | yes | 0 |
| vix3m | DOUBLE | yes | 0 |
| hy_oas | DOUBLE | yes | 1 |
| t_bill_3m | DOUBLE | yes | 1 |
| dspx | DOUBLE | yes | 568 |
| cor1m | DOUBLE | yes | 568 |

## main.options_daily

- Kind: table
- Rows: 129,457
- Primary key: date, ticker

| Column | Type | Nullable | Null count |
| --- | --- | --- | ---: |
| date | DATE | no | 0 |
| ticker | VARCHAR | no | 0 |
| underlying | VARCHAR | no | 0 |
| strike | DOUBLE | no | 0 |
| expiry | DATE | no | 0 |
| contract_type | VARCHAR | no | 0 |
| open | DOUBLE | yes | 0 |
| high | DOUBLE | yes | 0 |
| low | DOUBLE | yes | 0 |
| close | DOUBLE | yes | 0 |
| volume | DOUBLE | yes | 0 |
| vwap | DOUBLE | yes | 0 |
| transactions | INTEGER | yes | 0 |
| mid_price | DOUBLE | yes | 77,637 |
| iv_computed | DOUBLE | yes | 78,214 |
| delta | DOUBLE | yes | 78,214 |
| gamma | DOUBLE | yes | 78,214 |

## main.options_empty_days

- Kind: table
- Rows: 1,326,382
- Primary key: ticker, date

| Column | Type | Nullable | Null count |
| --- | --- | --- | ---: |
| ticker | VARCHAR | no | 0 |
| date | DATE | no | 0 |

## main.pull_log

- Kind: table
- Rows: 7,911

| Column | Type | Nullable | Null count |
| --- | --- | --- | ---: |
| pulled_at | TIMESTAMP | no | 0 |
| url | VARCHAR | no | 0 |
| status_code | INTEGER | yes | 0 |
| elapsed_ms | DOUBLE | yes | 0 |

## main.signals

- Kind: table
- Rows: 0
- Primary key: date, ticker

| Column | Type | Nullable | Null count |
| --- | --- | --- | ---: |
| date | DATE | no | 0 |
| ticker | VARCHAR | no | 0 |
| activity_score | DOUBLE | yes | 0 |
| p_magnitude | DOUBLE | yes | 0 |
| p_up | DOUBLE | yes | 0 |
| signal | VARCHAR | yes | 0 |
| confidence | VARCHAR | yes | 0 |
| threshold_pct | DOUBLE | yes | 0 |
| top_features | VARCHAR | yes | 0 |
| leakage_caveats | VARCHAR | yes | 0 |

## main.stock_daily

- Kind: table
- Rows: 56,905
- Primary key: date, ticker

| Column | Type | Nullable | Null count |
| --- | --- | --- | ---: |
| date | DATE | no | 0 |
| ticker | VARCHAR | no | 0 |
| open | DOUBLE | yes | 0 |
| high | DOUBLE | yes | 0 |
| low | DOUBLE | yes | 0 |
| close | DOUBLE | yes | 0 |
| volume | DOUBLE | yes | 0 |
| realized_vol_20d | DOUBLE | yes | 4,426 |
| ewma_var | DOUBLE | yes | 2,604 |
