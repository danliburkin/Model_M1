CREATE TABLE option_chain (
    date DATE,
    act_symbol VARCHAR,
    expiration DATE,
    strike DOUBLE,
    call_put VARCHAR,
    bid DOUBLE,
    ask DOUBLE,
    vol DOUBLE,
    delta DOUBLE
);

CREATE TABLE ohlcv (
    date DATE,
    act_symbol VARCHAR,
    close DOUBLE,
    volume DOUBLE
);

CREATE TABLE split (
    act_symbol VARCHAR,
    ex_date DATE,
    to_factor DOUBLE,
    for_factor DOUBLE
);

CREATE TABLE dividend (
    act_symbol VARCHAR,
    ex_date DATE,
    amount DOUBLE
);

CREATE TABLE earnings_calendar (
    act_symbol VARCHAR,
    date DATE,
    "when" VARCHAR
);

CREATE TABLE eps_history (
    act_symbol VARCHAR,
    period_end_date DATE,
    reported DOUBLE,
    estimate DOUBLE
);

CREATE TABLE eps_estimate (
    date DATE,
    act_symbol VARCHAR,
    period VARCHAR,
    period_end_date DATE,
    consensus DOUBLE
);

CREATE TABLE dolt_commit (
    database_name VARCHAR,
    commit_hash VARCHAR
);
