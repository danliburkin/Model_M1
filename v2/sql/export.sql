-- Copy raw rows into research. Date literals are filled from v2.config first.
-- A row is copied only when its observation dates are before the holdout.
-- An option expiry may be later: the bar date is the observation.

INSERT OR REPLACE INTO session (date, prev_date, next_date)
SELECT
    date,
    CASE WHEN prev_date >= DATE '__HOLDOUT_START__' THEN NULL ELSE prev_date END,
    CASE WHEN next_date >= DATE '__HOLDOUT_START__' THEN NULL ELSE next_date END
FROM raw.session
WHERE date < DATE '__HOLDOUT_START__';

INSERT OR REPLACE INTO member_day (date, ticker)
SELECT date, ticker
FROM raw.member_day
WHERE date < DATE '__HOLDOUT_START__';

-- A range that runs into the holdout ends on the last included day.
INSERT OR REPLACE INTO ticker_alias (
    member_symbol, source, valid_from, query_symbol, valid_to, note
)
SELECT
    member_symbol,
    source,
    valid_from,
    query_symbol,
    CASE
        WHEN valid_to IS NULL THEN NULL
        WHEN valid_to >= DATE '__HOLDOUT_START__' THEN DATE '__LAST_INCLUDED_DATE__'
        ELSE valid_to
    END,
    note
FROM raw.ticker_alias
WHERE valid_from < DATE '__HOLDOUT_START__';

INSERT OR REPLACE INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
SELECT
    ticker,
    valid_from,
    CASE
        WHEN valid_to IS NULL THEN NULL
        WHEN valid_to >= DATE '__HOLDOUT_START__' THEN DATE '__LAST_INCLUDED_DATE__'
        ELSE valid_to
    END,
    cik,
    company,
    origin
FROM raw.cik_map
WHERE valid_from < DATE '__HOLDOUT_START__';

INSERT OR REPLACE INTO alpaca_stock_bar (
    ticker, date, adjustment, open, high, low, close, volume, vwap, trades
)
SELECT ticker, date, adjustment, open, high, low, close, volume, vwap, trades
FROM raw.alpaca_stock_bar
WHERE date < DATE '__HOLDOUT_START__';

INSERT OR REPLACE INTO tiingo_daily (
    ticker, date, open, high, low, close, volume,
    adj_open, adj_high, adj_low, adj_close, adj_volume, div_cash, split_factor
)
SELECT
    ticker, date, open, high, low, close, volume,
    adj_open, adj_high, adj_low, adj_close, adj_volume, div_cash, split_factor
FROM raw.tiingo_daily
WHERE date < DATE '__HOLDOUT_START__';

INSERT OR REPLACE INTO option_bar (
    contract, date, open, high, low, close, volume, vwap, trades
)
SELECT contract, date, open, high, low, close, volume, vwap, trades
FROM raw.option_bar
WHERE date < DATE '__HOLDOUT_START__';

-- Kept contracts that have a bar in the copy above. Expiry is not filtered.
INSERT OR REPLACE INTO option_contract (
    contract, underlying, expiry, type, strike, root_symbol, size, kept, drop_reason
)
SELECT
    contract, underlying, expiry, type, strike, root_symbol, size, kept, drop_reason
FROM raw.option_contract
WHERE kept
  AND contract IN (SELECT contract FROM option_bar);

INSERT OR REPLACE INTO treasury_curve (date, bill_3m)
SELECT date, bill_3m
FROM raw.treasury_curve
WHERE date < DATE '__HOLDOUT_START__';

-- acceptance_json is a UTC timestamp. The date is its first ten characters.
INSERT OR REPLACE INTO sec_filing (
    accession, cik, form, items, filing_date, report_date,
    acceptance_json, primary_document
)
SELECT
    accession, cik, form, items, filing_date, report_date,
    acceptance_json, primary_document
FROM raw.sec_filing
WHERE TRY_CAST(substr(trim(acceptance_json), 1, 10) AS DATE) < DATE '__HOLDOUT_START__'
  AND (filing_date IS NULL OR filing_date < DATE '__HOLDOUT_START__')
  AND (report_date IS NULL OR report_date < DATE '__HOLDOUT_START__');

-- acceptance_header is New York local time, YYYYMMDDHHMMSS.
INSERT OR REPLACE INTO sec_document (
    accession, acceptance_header, exhibit_type, release_date, exhibit_head, parse_status
)
SELECT accession, acceptance_header, exhibit_type, release_date, exhibit_head, parse_status
FROM raw.sec_document
WHERE TRY_CAST(
        substr(trim(acceptance_header), 1, 4) || '-'
        || substr(trim(acceptance_header), 5, 2) || '-'
        || substr(trim(acceptance_header), 7, 2) AS DATE
    ) < DATE '__HOLDOUT_START__'
  AND (release_date IS NULL OR release_date < DATE '__HOLDOUT_START__');

INSERT OR REPLACE INTO sec_fact (
    cik, tag, unit, start_date, end_date, accession, value, fy, fp, form, filed
)
SELECT
    cik, tag, unit, start_date, end_date, accession, value, fy, fp, form, filed
FROM raw.sec_fact
WHERE filed < DATE '__HOLDOUT_START__'
  AND start_date < DATE '__HOLDOUT_START__'
  AND end_date < DATE '__HOLDOUT_START__';
