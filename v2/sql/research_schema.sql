-- Research tables (BUILD §1.2). Export creates a new file and applies this once.
-- Copied tables match the raw columns. Derived tables stay empty until a later job.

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

-- Built by surface.build_iv. expiry can fall after the holdout; date cannot.
CREATE TABLE IF NOT EXISTS option_iv (
    contract VARCHAR,
    date DATE,
    underlying VARCHAR,
    expiry DATE,
    type VARCHAR NOT NULL CHECK (type IN ('C', 'P')),
    strike DOUBLE,
    days INTEGER,
    t_years DOUBLE,
    spot_vwap DOUBLE,
    r DOUBLE,
    q DOUBLE,
    forward DOUBLE,
    k DOUBLE,
    price DOUBLE,
    volume DOUBLE,
    iv DOUBLE,
    status VARCHAR,
    PRIMARY KEY (contract, date)
);

-- Built by surface.build_fits.
CREATE TABLE IF NOT EXISTS smile_fit (
    underlying VARCHAR,
    date DATE,
    expiry DATE,
    days INTEGER,
    t_years DOUBLE,
    a DOUBLE,
    b DOUBLE,
    c DOUBLE,
    n_points INTEGER,
    n_left INTEGER,
    n_right INTEGER,
    k_min DOUBLE,
    k_max DOUBLE,
    dispersion DOUBLE,
    dividend_in_window BOOLEAN,
    status VARCHAR,
    PRIMARY KEY (underlying, date, expiry)
);

-- Built by surface.build_features.
CREATE TABLE IF NOT EXISTS surface_feature (
    underlying VARCHAR,
    date DATE,
    atm30 DOUBLE,
    skew30 DOUBLE,
    term DOUBLE,
    atm60 DOUBLE,
    status VARCHAR,
    PRIMARY KEY (underlying, date)
);

-- Built by coverage.sql.
CREATE TABLE IF NOT EXISTS coverage (
    underlying VARCHAR,
    date DATE,
    usable BOOLEAN,
    usable_count_60 INTEGER,
    eligible BOOLEAN,
    PRIMARY KEY (underlying, date)
);

-- Built by surface. One row per underlying and calendar month of the run.
-- Filter columns count contract-days at the first failing check, in F9 order.
CREATE TABLE IF NOT EXISTS surface_month (
    underlying VARCHAR,
    month VARCHAR,
    days BIGINT,
    market BIGINT,
    no_dividend_data BIGINT,
    trades BIGINT,
    vwap BIGINT,
    strike BIGINT,
    otm BIGINT,
    dividend_in_window BIGINT,
    PRIMARY KEY (underlying, month)
);

-- Built by events. acceptance_ny is New York local time, with no timezone stored.
CREATE TABLE IF NOT EXISTS event (
    accession VARCHAR PRIMARY KEY,
    cik BIGINT,
    ticker VARCHAR,
    fiscal_period_end DATE,
    acceptance_ny TIMESTAMP,
    day0 DATE,
    release_date DATE,
    keep BOOLEAN,
    drop_reason VARCHAR
);

-- Built by surprises. eps_from_annual flags a Q4 taken from the annual figure.
CREATE TABLE IF NOT EXISTS surprise (
    accession VARCHAR PRIMARY KEY,
    eps DOUBLE,
    eps_from_annual BOOLEAN,
    sue DOUBLE,
    surge DOUBLE,
    n_quarters INTEGER,
    status VARCHAR
);
