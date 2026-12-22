"""Constants taken from the protocol equal the protocol's values."""

from datetime import date, time

from research.panel import HOLDOUT_START

from v2 import config

# Every constant copied from docs/protocol_v2.md. The value is the protocol's.
PROTOCOL = {
    "HOLDOUT_START": date(2026, 5, 1),
    "LAST_INCLUDED_DATE": date(2026, 4, 30),
    "PRICE_HISTORY_START": date(2011, 1, 1),
    "MEMBERSHIP_SPOT_CHECKS": 15,
    "SPOT_CHECK_FIRST_YEAR": 2012,
    "SPOT_CHECK_LAST_YEAR": 2026,
    "REFERENCE_TICKERS": ("QQQ", "SPY"),
    "MEMBER_COUNT_MIN": 100,
    "MEMBER_COUNT_MAX": 109,
    "VOLUME_RATIO_MIN": 0.7,
    "VOLUME_RATIO_MAX": 1.3,
    "VOLUME_RATIO_FAIL_BELOW": 0.15,
    "VOLUME_CHECK_SESSIONS": 10,
    "VOLUME_CHECK_END": date(2026, 4, 30),
    "VOLUME_CHECK_TICKER": "AAPL",
    "SPLIT_CHECK_TICKER": "NVDA",
    "SPLIT_CHECK_DATE": date(2024, 6, 10),
    "SPLIT_CHECK_FACTOR": 10,
    "DELISTED_CHECK_TICKER": "CELG",
    "DELISTED_CHECK_YEAR": 2019,
    "MIN_TRADES": 10,
    "MIN_VWAP": 0.10,
    "SMILE_ABS_Z": 1.5,
    "MIN_SIDE_STRIKES": 2,
    "SKEW_Z": 0.674,
    "DAYS_30": 30,
    "DAYS_60": 60,
    "COVERAGE_SESSIONS": 60,
    "COVERAGE_FRACTION": 0.60,
    "PILOT_TICKERS": ("AAPL", "MSFT", "NVDA", "QQQ", "SPY"),
    "PILOT_START": date(2025, 2, 3),
    "PILOT_END": date(2025, 2, 28),
    "MILD_SMILE": (0.30, -0.10, 0.30),
    "STEEP_SMILE": (0.30, -0.30, 0.30),
    "SYNTHETIC_TERM": 0.01,
    "SYNTHETIC_TOLERANCE": 0.001,
    "SYNTHETIC_NOISE": (0.025, 0.05),
    "HV_HORIZONS": (5, 21),
    "HV_HAR_SHORT": 5,
    "HV_HAR_LONG": 22,
    "HV_SCALE_SESSIONS": 250,
    "HV_REFIT_EVERY": 21,
    "HV_BURN_IN": 120,
    "HV_FLOOR": 1e-8,
    "HV_YEAR_SESSIONS": 252,
    "HS1_MOVE": 0.10,
    "HS1_HORIZON": 5,
    "HS1_LOGIT_C": 1.0,
    "HS1_LOGIT_MAX_ITER": 1000,
    "HS1_FOLD_SESSIONS": 35,
    "HS1_FOLD_GAP": 6,
    "HS1_MIN_DELTA_AUC": 0.03,
    "HS1_MIN_EVENTS": 400,
    "HS1_BOOTSTRAP_DRAWS": 10000,
    "HS1_BOOTSTRAP_SEED": 0,
    "HS1_MEAN_SESSIONS": 120,
    "HS1_MEAN_MIN": 60,
    "HS1_CHANGE_LAG": 5,
    "EVENT_START": date(2012, 1, 1),
    "EVENT_END": date(2026, 4, 29),
    "CLOSE_TIME": time(16, 0),
    "SUE_QUARTERS": 8,
    "MIN_PRIOR_QUARTERS": 12,
    "WINSOR_P_LOW": 0.01,
    "WINSOR_P_HIGH": 0.99,
    "MARKET_MODEL_START_OFFSET": -250,
    "MARKET_MODEL_END_OFFSET": -21,
    "EVENT_EXCLUDE_START_OFFSET": -1,
    "EVENT_EXCLUDE_END_OFFSET": 2,
    "MIN_ESTIMATION_SESSIONS": 150,
    "CAR_START_OFFSET": 0,
    "CAR_END_OFFSET": 1,
    "MIN_FIRM_RELEASES": 20,
    "E3_START_YEAR": 2012,
    "E3_START_QUARTER": 1,
    "E3_END_YEAR": 2026,
    "E3_END_QUARTER": 1,
    "E3_MIN_EVENTS": 30,
    "E3_TRIM": 0.20,
    "MIN_EARLIER_EVENTS": 4,
    "SKEW_LAG_FAR": 6,
    "SKEW_LAG_NEAR": 1,
    "PLACEBO_SESSIONS": 5,
    "PLACEBO_RV_BAND": 0.20,
    "PERMUTATION_DRAWS": 10000,
    "PERMUTATION_SEED": 0,
    "REVENUE_TAGS": (
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "SalesRevenueNet",
    ),
    "HOLM_ALPHA": 0.05,
    "HOLM_N_TESTS": 5,
}


def test_constants_from_the_protocol_equal_its_values() -> None:
    for name, value in PROTOCOL.items():
        assert getattr(config, name) == value, name


def test_membership_commit_is_the_protocol_pin() -> None:
    # The protocol writes the short hash. BUILD §2.1 writes the full commit.
    assert config.MEMBERSHIP_PACKAGE_COMMIT.startswith("4ce8525")
    assert config.MEMBERSHIP_PACKAGE_COMMIT == (
        "4ce85254b67f27540abedbb93a109687eafe39f0"
    )


def test_holdout_matches_stage0_and_follows_the_last_included_date() -> None:
    assert config.HOLDOUT_START.isoformat() == HOLDOUT_START
    assert config.HOLDOUT_START.toordinal() == config.LAST_INCLUDED_DATE.toordinal() + 1


def test_paths_urls_and_pacing() -> None:
    assert config.RAW_DB == config.ROOT / "data" / "raw.duckdb"
    assert config.RESEARCH_DB == config.ROOT / "data" / "research.duckdb"
    assert config.RAW_SCHEMA == config.ROOT / "v2" / "sql" / "raw_schema.sql"
    assert config.RESEARCH_SCHEMA == config.ROOT / "v2" / "sql" / "research_schema.sql"
    assert config.EXPORT_SQL == config.ROOT / "v2" / "sql" / "export.sql"
    assert config.VIEWS_SQL == config.ROOT / "v2" / "sql" / "views.sql"
    assert config.COVERAGE_SQL == config.ROOT / "v2" / "sql" / "coverage.sql"
    assert config.COVERAGE_COUNTS_SQL == config.ROOT / "v2" / "sql" / "coverage_counts.sql"
    assert config.GAP_COUNTS_SQL == config.ROOT / "v2" / "sql" / "gap_counts.sql"
    assert config.REUSED_YEARS_SQL == config.ROOT / "v2" / "sql" / "reused_years.sql"
    assert config.LEDGER_PATH == config.ROOT / "research" / "ledger.jsonl"
    assert config.FITS_PATH == config.ROOT / "research" / "fits.jsonl"
    assert config.CHECKS_DIR == config.ROOT / "docs" / "v2" / "checks"
    assert config.RESULTS_PATH == config.ROOT / "docs" / "v2" / "RESULTS.md"
    assert config.CIK_MANUAL == config.ROOT / "data" / "cik_manual.csv"
    assert config.TICKER_ALIAS == config.ROOT / "data" / "ticker_alias.csv"
    assert config.ALPACA_TRADING == "https://paper-api.alpaca.markets"
    assert config.ALPACA_DATA == "https://data.alpaca.markets"
    assert config.TIINGO == "https://api.tiingo.com"
    assert config.SEC_DATA == "https://data.sec.gov"
    assert config.SEC_WWW == "https://www.sec.gov"
    assert config.TREASURY_URL == (
        "https://home.treasury.gov/resource-center/data-chart-center/"
        "interest-rates/daily-treasury-rates.csv/{year}/all"
        "?type=daily_treasury_yield_curve&field_tdr_date_value={year}"
    )
    assert config.TIINGO_PACE_S == 75
    assert config.SEC_PACE_S == 0.15
    assert config.HTTP_MAX_TRIES == 4
    assert config.HTTP_BACKOFF_BASE_S == 30
    assert config.HTTP_BACKOFF_CAP_S == 60
    assert config.HTTP_RETRY_WAIT_S == 180
    assert config.HTTP_TIMEOUT_S == 60
    assert config.HTTP_SECRET_MIN_LENGTH == 8
    assert config.HTTP_REDACTED == "REDACTED"
    assert config.HTTP_SECRET_WORDS == (
        "key",
        "token",
        "secret",
        "password",
        "authorization",
    )
    assert config.ALPACA_KEY_ENV == "ALPACA_API_KEY_ID"
    assert config.ALPACA_SECRET_ENV == "ALPACA_API_SECRET_KEY"
    assert config.TIINGO_KEY_ENV == "TIINGO_API_KEY"
    assert config.SEC_USER_AGENT_ENV == "SEC_USER_AGENT"
    assert config.ALPACA_KEY_HEADER == "APCA-API-KEY-ID"
    assert config.ALPACA_SECRET_HEADER == "APCA-API-SECRET-KEY"
    assert config.ALPACA_STOCK_FEED == "sip"
    assert config.ALPACA_PACE_S == 0
    assert config.ALPACA_SOURCE == "alpaca"
    assert config.TREASURY_PACE_S == 0
    assert config.TREASURY_SOURCE == "treasury"
    assert config.TREASURY_DATE_COLUMN == "Date"
    assert config.TREASURY_BILL_COLUMN == "3 Mo"
    assert config.TIINGO_SOURCE == "tiingo"
    assert config.TIINGO_AUTH_HEADER == "Authorization"
    assert config.TIINGO_TOKEN_SCHEME == "Token"
    assert config.STOCK_TIMEFRAME == "1Day"
    assert config.ALIAS_COLUMNS == (
        "member_symbol",
        "source",
        "valid_from",
        "query_symbol",
        "valid_to",
        "note",
    )


def test_build_choices_equal_the_build_spec() -> None:
    assert config.CALENDAR_NAME == "XNYS"
    assert config.SESSION_START == date(2010, 1, 4)
    assert config.SESSION_END == date(2026, 4, 30)
    assert config.MEMBER_START == date(2011, 1, 3)
    assert config.MEMBER_END == date(2026, 4, 30)
    assert config.OPTION_START == date(2024, 1, 2)
    assert config.OPTION_END == date(2026, 4, 30)
    assert config.EXPIRY_FIRST == date(2024, 1, 19)
    assert config.EXPIRY_LAST == date(2026, 8, 21)
    assert config.OPTION_LIST_LAG_DAYS == 7
    assert config.OPTION_LIST_LEAD_DAYS == 120
    assert config.OPTION_BAR_LOOKBACK_DAYS == 120
    assert config.STOCK_PULL_START == date(2023, 1, 1)
    assert config.S2_MEMBER_START == date(2012, 1, 3)
    assert config.TREASURY_FIRST_YEAR == 2023
    assert config.TREASURY_LAST_YEAR == 2026
    assert config.PILOT_RANK_DATE == date(2025, 1, 31)
    assert config.PILOT_VOLUME_START == date(2025, 1, 1)
    assert config.MIN_DAYS == 7
    assert config.MAX_DAYS == 120
    assert config.MIN_STRIKE_RATIO == 0.75
    assert config.MAX_STRIKE_RATIO == 1.25
    assert config.YEAR_DAYS == 365
    assert config.IV_MIN == 0.01
    assert config.IV_MAX == 5.0
    assert config.IV_XTOL == 1e-8
    assert config.ELIGIBLE_MIN == 36
    assert config.ELIGIBLE_MIN == round(config.COVERAGE_FRACTION * config.COVERAGE_SESSIONS)
    assert config.CONTRACT_SIZE == 100
    assert config.STRIKE_STEP == 0.50
    assert config.STRIKE_CENT_TOLERANCE == 1e-4
    assert config.BAR_BATCH == 100
    assert config.PAGE_LIMIT == 10000
    assert config.RATE_FACTOR == 2
    assert config.RATE_DIVISOR == 200
    assert config.EPS_TAG == "EarningsPerShareDiluted"
    assert config.SHARES_TAG == "WeightedAverageNumberOfDilutedSharesOutstanding"
    assert config.EPS_UNIT == "USD/shares"
    assert config.SHARES_UNIT == "shares"
    assert config.E3_PATHS == 10000
    assert config.E3_GRID == 1000
    assert config.E3_SEED == 0
    assert config.NW_LAG_COEFFICIENT == 4
    assert config.NW_LAG_BASE == 100
    assert config.NW_LAG_EXPONENT == 2 / 9
    assert config.PLACEBO_SEED == 0
    assert config.FILING_FORMS == ("8-K", "8-K/A")
    assert config.EARNINGS_ITEM == "2.02"
    assert config.NEW_YORK == "America/New_York"
    assert config.DOCUMENT_START == date(2011, 12, 1)
    assert config.DOCUMENT_END == date(2026, 4, 30)
    assert config.DOCUMENT_MEMBER_DAYS == 7
    assert config.PERIODIC_FORMS == ("10-K", "10-Q", "20-F", "40-F")
    assert config.REUSED_TICKERS == (
        "LMCA",
        "FOXA",
        "FOX",
        "GOOG",
        "GOOGL",
        "NWSA",
        "AVGO",
        "SIRI",
        "DELL",
        "SNDK",
    )
    assert config.RELEASE_TEXT_CHARS == 3000
    assert config.EXHIBIT_HEAD_CHARS == 5000
    assert config.RELEASE_SKIP_CHARS == 20
    assert config.EXHIBIT_PREFIX == "EX-99"
    assert config.PARSE_UNREADABLE == "unreadable"
    assert config.PARSE_NO_HEADER == "no_header"
    assert config.SEC_HOLDOUT_NOTE == "holdout"
    assert config.FACT_TAGS == (
        config.EPS_TAG,
        *config.REVENUE_TAGS,
        config.SHARES_TAG,
    )
    assert config.SEC_SOURCE == "sec"
    assert config.CIK_WIDTH == 10
    assert config.OPTION_TYPES == ("C", "P")
    assert config.ADJUSTMENTS == ("raw", "all")
    assert config.CIK_ORIGINS == ("sec_tickers", "manual")
    assert config.CONTRACT_SYMBOL == r"^{underlying}\d{6}[CP]\d{8}$"
    assert config.OPTION_DROP_SYMBOL == "symbol"
    assert config.OPTION_DROP_ROOT == "root_symbol"
    assert config.OPTION_DROP_SIZE == "size"
    assert config.OPTION_DROP_STRIKE == "strike"
    assert config.OPTION_CONTRACT_STATUS == "inactive"
    assert config.OPTION_TIMEFRAME == "1Day"
