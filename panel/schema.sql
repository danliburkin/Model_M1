CREATE TABLE IF NOT EXISTS stock_bar (
    ticker  VARCHAR NOT NULL,
    date    DATE    NOT NULL,
    open    DOUBLE,
    high    DOUBLE,
    low     DOUBLE,
    close   DOUBLE,
    volume  DOUBLE,
    vwap    DOUBLE,
    PRIMARY KEY (ticker, date)
);

CREATE TABLE IF NOT EXISTS corporate_action (
    ticker       VARCHAR NOT NULL,
    kind         VARCHAR NOT NULL,
    ex_date      DATE    NOT NULL,
    payload_json VARCHAR,
    PRIMARY KEY (ticker, kind, ex_date)
);

CREATE TABLE IF NOT EXISTS expiry_plan (
    underlying            VARCHAR NOT NULL,
    expiry                DATE    NOT NULL,
    span_start            DATE    NOT NULL,
    span_end              DATE    NOT NULL,
    s_lo                  DOUBLE,
    s_hi                  DOUBLE,
    listed_as_of          DATE,
    n_listed              INTEGER,
    n_dropped_nonstandard INTEGER,
    n_selected            INTEGER,
    PRIMARY KEY (underlying, expiry, span_start)
);

CREATE TABLE IF NOT EXISTS contract (
    contract      VARCHAR NOT NULL PRIMARY KEY,
    underlying    VARCHAR NOT NULL,
    expiry        DATE    NOT NULL,
    contract_type VARCHAR NOT NULL,
    strike        DOUBLE  NOT NULL
);

CREATE TABLE IF NOT EXISTS option_bar (
    contract VARCHAR NOT NULL,
    date     DATE    NOT NULL,
    open     DOUBLE,
    high     DOUBLE,
    low      DOUBLE,
    close    DOUBLE,
    volume   DOUBLE,
    vwap     DOUBLE,
    trades   INTEGER,
    source   VARCHAR NOT NULL,
    PRIMARY KEY (contract, date)
);

CREATE TABLE IF NOT EXISTS xnys_session (
    date      DATE NOT NULL PRIMARY KEY,
    prev_date DATE
);

CREATE TABLE IF NOT EXISTS pull_job (
    job_id         VARCHAR NOT NULL PRIMARY KEY,
    kind           VARCHAR NOT NULL,
    underlying     VARCHAR,
    expiry         DATE,
    contracts_json VARCHAR,
    span_start     DATE,
    span_end       DATE,
    source         VARCHAR,
    status         VARCHAR NOT NULL,
    tries          INTEGER NOT NULL,
    last_error     VARCHAR,
    updated_at     TIMESTAMP
);

CREATE TABLE IF NOT EXISTS api_call (
    called_at      TIMESTAMP,
    source         VARCHAR,
    url_without_key VARCHAR,
    status_code    INTEGER,
    elapsed_ms     DOUBLE
);

CREATE TABLE IF NOT EXISTS meta (
    key   VARCHAR NOT NULL PRIMARY KEY,
    value VARCHAR
);
