-- Raw tables (BUILD §1.1). Safe to apply twice: existing tables are left as they are.
-- http_log and job_log have no primary key. Each call or run is a new row.

CREATE TABLE IF NOT EXISTS session (
    date DATE PRIMARY KEY,
    prev_date DATE,
    next_date DATE
);

CREATE TABLE IF NOT EXISTS member_day (
    date DATE,
    ticker VARCHAR,
    PRIMARY KEY (date, ticker)
);

CREATE TABLE IF NOT EXISTS ticker_alias (
    member_symbol VARCHAR,
    source VARCHAR,
    valid_from DATE,
    query_symbol VARCHAR,
    valid_to DATE,
    note VARCHAR,
    PRIMARY KEY (member_symbol, source, valid_from)
);

CREATE TABLE IF NOT EXISTS cik_map (
    ticker VARCHAR,
    valid_from DATE,
    valid_to DATE,
    cik BIGINT,
    company VARCHAR,
    origin VARCHAR NOT NULL CHECK (origin IN ('sec_tickers', 'manual')),
    PRIMARY KEY (ticker, valid_from)
);

CREATE TABLE IF NOT EXISTS alpaca_stock_bar (
    ticker VARCHAR,
    date DATE,
    adjustment VARCHAR NOT NULL CHECK (adjustment IN ('raw', 'all')),
    open DOUBLE,
    high DOUBLE,
    low DOUBLE,
    close DOUBLE,
    volume DOUBLE,
    vwap DOUBLE,
    trades BIGINT,
    PRIMARY KEY (ticker, date, adjustment)
);

CREATE TABLE IF NOT EXISTS tiingo_daily (
    ticker VARCHAR,
    date DATE,
    open DOUBLE,
    high DOUBLE,
    low DOUBLE,
    close DOUBLE,
    volume DOUBLE,
    adj_open DOUBLE,
    adj_high DOUBLE,
    adj_low DOUBLE,
    adj_close DOUBLE,
    adj_volume DOUBLE,
    div_cash DOUBLE,
    split_factor DOUBLE,
    PRIMARY KEY (ticker, date)
);

CREATE TABLE IF NOT EXISTS option_contract (
    contract VARCHAR PRIMARY KEY,
    underlying VARCHAR,
    expiry DATE,
    type VARCHAR NOT NULL CHECK (type IN ('C', 'P')),
    strike DOUBLE,
    root_symbol VARCHAR,
    size INTEGER,
    kept BOOLEAN,
    drop_reason VARCHAR
);

CREATE TABLE IF NOT EXISTS option_bar (
    contract VARCHAR,
    date DATE,
    open DOUBLE,
    high DOUBLE,
    low DOUBLE,
    close DOUBLE,
    volume DOUBLE,
    vwap DOUBLE,
    trades BIGINT,
    PRIMARY KEY (contract, date)
);

CREATE TABLE IF NOT EXISTS treasury_curve (
    date DATE PRIMARY KEY,
    bill_3m DOUBLE
);

CREATE TABLE IF NOT EXISTS sec_filing (
    accession VARCHAR PRIMARY KEY,
    cik BIGINT,
    form VARCHAR NOT NULL CHECK (form IN ('8-K', '8-K/A')),
    items VARCHAR,
    filing_date DATE,
    report_date DATE,
    acceptance_json VARCHAR,
    primary_document VARCHAR
);

CREATE TABLE IF NOT EXISTS sec_document (
    accession VARCHAR PRIMARY KEY,
    acceptance_header VARCHAR,
    exhibit_type VARCHAR,
    release_date DATE,
    exhibit_head VARCHAR,
    parse_status VARCHAR
);

CREATE TABLE IF NOT EXISTS sec_fact (
    cik BIGINT,
    tag VARCHAR,
    unit VARCHAR,
    start_date DATE,
    end_date DATE,
    accession VARCHAR,
    value DOUBLE,
    fy INTEGER,
    fp VARCHAR,
    form VARCHAR,
    filed DATE,
    PRIMARY KEY (cik, tag, unit, start_date, end_date, accession)
);

-- PLAN S3.1. One row per periodic filing, for the reused-ticker check.
CREATE TABLE IF NOT EXISTS sec_periodic (
    cik BIGINT,
    accession VARCHAR,
    form VARCHAR NOT NULL CHECK (form IN ('10-K', '10-Q', '20-F', '40-F')),
    filing_date DATE,
    PRIMARY KEY (cik, accession)
);

CREATE TABLE IF NOT EXISTS http_log (
    called_at TIMESTAMP,
    source VARCHAR,
    url_without_key VARCHAR,
    status INTEGER,
    n_items BIGINT
);

CREATE TABLE IF NOT EXISTS job_log (
    job VARCHAR,
    args VARCHAR,
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    rows_written BIGINT,
    status VARCHAR,
    note VARCHAR
);

-- PLAN S3.Fc. A lab database created before exhibit_head still has the old table.
ALTER TABLE sec_document ADD COLUMN IF NOT EXISTS exhibit_head VARCHAR;
