"""Dates, paths, protocol numbers, pacing and URLs."""

from datetime import date, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SQL_DIR = ROOT / "v2" / "sql"

RAW_DB = DATA_DIR / "raw.duckdb"
RESEARCH_DB = DATA_DIR / "research.duckdb"
RAW_SCHEMA = SQL_DIR / "raw_schema.sql"
SESSION_STAGE_SQL = SQL_DIR / "session_stage.sql"
RESEARCH_SCHEMA = SQL_DIR / "research_schema.sql"
EXPORT_SQL = SQL_DIR / "export.sql"
VIEWS_SQL = SQL_DIR / "views.sql"
COVERAGE_SQL = SQL_DIR / "coverage.sql"
COVERAGE_COUNTS_SQL = SQL_DIR / "coverage_counts.sql"
MEMBER_RANGES_SQL = SQL_DIR / "member_ranges.sql"
GAP_COUNTS_SQL = SQL_DIR / "gap_counts.sql"
GAP_UNITS_SQL = SQL_DIR / "gap_units.sql"
REUSED_YEARS_SQL = SQL_DIR / "reused_years.sql"
SEC_MEMBER_CIKS_SQL = SQL_DIR / "sec_member_ciks.sql"
SEC_DOCUMENT_FILINGS_SQL = SQL_DIR / "sec_document_filings.sql"
SEC_404_CIKS_SQL = SQL_DIR / "sec_404_ciks.sql"
SEC_HOLDOUT_DOCUMENTS_SQL = SQL_DIR / "sec_holdout_documents.sql"
LEDGER_PATH = ROOT / "research" / "ledger.jsonl"
FITS_PATH = ROOT / "research" / "fits.jsonl"
CHECKS_DIR = ROOT / "docs" / "v2" / "checks"
PROGRESS_PATH = DATA_DIR / "progress.jsonl"
# PLAN S3.Fw. The download dashboard refreshes on this interval.
DOWNLOAD_REFRESH_S = 30
# PLAN S3.Fx. Selectbox value for "Latest run". Run start positions are 0 or more.
DOWNLOAD_LATEST_RUN = -1
DOWNLOAD_RATE_MINUTES = 30
DOWNLOAD_STALE_MINUTES = 10
# A line the owner added to a check file. A rewrite keeps it under the same heading.
OWNER_NOTE_PREFIX = "EXPLAIN (owner"
CIK_MANUAL = DATA_DIR / "cik_manual.csv"
TICKER_ALIAS = DATA_DIR / "ticker_alias.csv"
# The manual file's note is for the owner. cik_map has no note column.
CIK_MANUAL_COLUMNS = ("ticker", "valid_from", "valid_to", "cik", "company", "note")
RESULTS_PATH = ROOT / "docs" / "v2" / "RESULTS.md"

# Protocol §0. Nothing dated on or after the holdout is used.
HOLDOUT_START = date(2026, 5, 1)
LAST_INCLUDED_DATE = date(2026, 4, 30)
PRICE_HISTORY_START = date(2011, 1, 1)

# Protocol §1. The package pin is the full commit; the protocol cites 4ce8525.
MEMBERSHIP_PACKAGE_COMMIT = "4ce85254b67f27540abedbb93a109687eafe39f0"
MEMBERSHIP_SPOT_CHECKS = 15
SPOT_CHECK_FIRST_YEAR = 2012
SPOT_CHECK_LAST_YEAR = 2026
REFERENCE_TICKERS = ("QQQ", "SPY")
MEMBER_COUNT_MIN = 100
MEMBER_COUNT_MAX = 109

# Protocol §2.
VOLUME_RATIO_MIN = 0.7
VOLUME_RATIO_MAX = 1.3
VOLUME_RATIO_FAIL_BELOW = 0.15
VOLUME_CHECK_SESSIONS = 10
VOLUME_CHECK_END = date(2026, 4, 30)
VOLUME_CHECK_TICKER = "AAPL"
SPLIT_CHECK_TICKER = "NVDA"
SPLIT_CHECK_DATE = date(2024, 6, 10)
SPLIT_CHECK_FACTOR = 10
DELISTED_CHECK_TICKER = "CELG"
DELISTED_CHECK_YEAR = 2019
# A close ratio is close enough when it is within this fraction of the target.
# 15% covers a normal overnight move around the NVDA split.
SPLIT_MOVE_BAND = 0.15
# Nasdaq alert ECA2019-65. Last CELG session; the listing was suspended the next day.
DELISTED_LAST_SESSION = date(2019, 11, 20)
# One print is not a history. 100 sessions is about five months.
DELISTED_MIN_ROWS = 100
DELISTED_REQUEST_START = date(2019, 1, 2)
DELISTED_REQUEST_END = date(2019, 12, 31)

# Protocol §3. Features are decimals: 0.30 means 30 percent.
MIN_TRADES = 10
MIN_VWAP = 0.10
SMILE_ABS_Z = 1.5
# BUILD §9.1 draws z from −SMILE_ABS_Z to +SMILE_ABS_Z. The step is not named.
SURFACE_Z_STEP = 0.1
# Points on the fitted smile, both ends included. Odd, so a symmetric smile has a middle point.
SMILE_CURVE_POINTS = 41
MIN_SIDE_STRIKES = 2
SKEW_Z = 0.674
DAYS_30 = 30
DAYS_60 = 60
COVERAGE_SESSIONS = 60
COVERAGE_FRACTION = 0.60
PILOT_TICKERS = ("AAPL", "MSFT", "NVDA", "QQQ", "SPY")
PILOT_START = date(2025, 2, 3)
PILOT_END = date(2025, 2, 28)
MILD_SMILE = (0.30, -0.10, 0.30)
STEEP_SMILE = (0.30, -0.30, 0.30)
SYNTHETIC_TERM = 0.01
# 0.1 vol point. One vol point is 0.01 in the decimal features.
SYNTHETIC_TOLERANCE = 0.001
SYNTHETIC_NOISE = (0.025, 0.05)
# The chain lands on the 30-day and 60-day reads. r = q = 0, so F = S.
SYNTHETIC_SPOT = 100.0
SYNTHETIC_RATE = 0.0
SYNTHETIC_Q = 0.0
SYNTHETIC_VOLUME = 1.0
SYNTHETIC_STRIKE_MIN = 88.0
SYNTHETIC_STRIKE_MAX = 112.0
SYNTHETIC_STRIKE_STEP = 2.0
SYNTHETIC_SEED = 0
SYNTHETIC_DRAWS = 400
SYNTHETIC_PERCENTILES = (5, 25, 50, 75, 95)

# Protocol §4. H-V. The scale window is sessions t-249 through t (250 days).
HV_HORIZONS = (5, 21)
HV_HAR_SHORT = 5
HV_HAR_LONG = 22
HV_SCALE_SESSIONS = 250
HV_REFIT_EVERY = 21
HV_BURN_IN = 120
HV_FLOOR = 1e-8
HV_YEAR_SESSIONS = 252

# Protocol §5. H-S1.
HS1_MOVE = 0.10
HS1_HORIZON = 5
HS1_LOGIT_C = 1.0
HS1_LOGIT_MAX_ITER = 1000
HS1_FOLD_SESSIONS = 35
HS1_FOLD_GAP = 6
HS1_MIN_DELTA_AUC = 0.03
HS1_MIN_EVENTS = 400
HS1_BOOTSTRAP_DRAWS = 10000
HS1_BOOTSTRAP_SEED = 0
HS1_MEAN_SESSIONS = 120
HS1_MEAN_MIN = 60
HS1_CHANGE_LAG = 5

# Protocol §6. Offsets are sessions relative to day 0.
EVENT_START = date(2012, 1, 1)
EVENT_END = date(2026, 4, 29)
# Accepted at this time or later: day 0 is the next session.
CLOSE_TIME = time(16, 0)
SUE_QUARTERS = 8
MIN_PRIOR_QUARTERS = 12
WINSOR_P_LOW = 0.01
WINSOR_P_HIGH = 0.99
MARKET_MODEL_START_OFFSET = -250
MARKET_MODEL_END_OFFSET = -21
EVENT_EXCLUDE_START_OFFSET = -1
EVENT_EXCLUDE_END_OFFSET = 2
MIN_ESTIMATION_SESSIONS = 150
CAR_START_OFFSET = 0
CAR_END_OFFSET = 1
MIN_FIRM_RELEASES = 20
E3_START_YEAR = 2012
E3_START_QUARTER = 1
E3_END_YEAR = 2026
E3_END_QUARTER = 1
E3_MIN_EVENTS = 30
E3_TRIM = 0.20
MIN_EARLIER_EVENTS = 4
SKEW_LAG_FAR = 6
SKEW_LAG_NEAR = 1
PLACEBO_SESSIONS = 5
PLACEBO_RV_BAND = 0.20
PERMUTATION_DRAWS = 10000
PERMUTATION_SEED = 0
REVENUE_TAGS = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet")

# Protocol §8.
HOLM_ALPHA = 0.05
HOLM_N_TESTS = 5

# BUILD §1.1 and §4. Session dates run wider than membership so prev_date exists.
CALENDAR_NAME = "XNYS"
SESSION_START = date(2010, 1, 4)
SESSION_END = LAST_INCLUDED_DATE
MEMBER_START = date(2011, 1, 3)
MEMBER_END = LAST_INCLUDED_DATE
OPTION_START = date(2024, 1, 2)
OPTION_END = LAST_INCLUDED_DATE
EXPIRY_FIRST = date(2024, 1, 19)
EXPIRY_LAST = date(2026, 8, 21)
# BUILD F3. An expiry is listed when it falls in [start + 7 days, end + 120 days].
# Bars for that expiry start 120 days before it. These are not the fit window.
OPTION_LIST_LAG_DAYS = 7
OPTION_LIST_LEAD_DAYS = 120
OPTION_BAR_LOOKBACK_DAYS = 120
STOCK_PULL_START = date(2023, 1, 1)
S2_MEMBER_START = date(2012, 1, 3)
TREASURY_FIRST_YEAR = 2023
TREASURY_LAST_YEAR = 2026
PILOT_RANK_DATE = date(2025, 1, 31)
# BUILD §5.15. January sessions are the XNYS dates in this month.
PILOT_VOLUME_START = date(2025, 1, 1)

# BUILD §5. r = 2 * ln(1 + y/200), with y the par yield in percent.
MIN_DAYS = 7
MAX_DAYS = 120
MIN_STRIKE_RATIO = 0.75
MAX_STRIKE_RATIO = 1.25
YEAR_DAYS = 365
IV_MIN = 0.01
IV_MAX = 5.0
IV_XTOL = 1e-8
ELIGIBLE_MIN = 36
# BUILD F9. A solved IV and a kept smile store NULL, not a status word.
STATUS_NO_SOLUTION = "no_solution"
STATUS_TOO_FEW_POINTS = "too_few_points"
STATUS_BAD_FIT = "bad_fit"
STATUS_OUTSIDE_FIT = "outside_fit"
STATUS_NO_BRACKET = "no_bracket"
# filter_reason returns the first of trades, vwap, strike. The bar is not stored.
FILTER_TRADES = "trades"
FILTER_VWAP = "vwap"
FILTER_STRIKE = "strike"
# bar_skip adds the day window, a missing market, missing dividend data,
# and a contract that is not OTM. F9 order: days, then the market inputs,
# then trades, VWAP and strike, then OTM.
FILTER_DAYS = "days"
FILTER_MARKET = "market"
FILTER_NO_DIVIDEND_DATA = "no_dividend_data"
FILTER_OTM = "otm"
# First failure wins. The pilot report and the surface month table use this order.
BAR_SKIP_REASONS = (
    FILTER_DAYS,
    FILTER_MARKET,
    FILTER_NO_DIVIDEND_DATA,
    FILTER_TRADES,
    FILTER_VWAP,
    FILTER_STRIKE,
    FILTER_OTM,
)
CONTRACT_SIZE = 100
STRIKE_STEP = 0.50
# A cent price this close to a whole cent still counts as that cent.
STRIKE_CENT_TOLERANCE = 1e-4
BAR_BATCH = 100
PAGE_LIMIT = 10000
RATE_FACTOR = 2
RATE_DIVISOR = 200
EPS_TAG = "EarningsPerShareDiluted"
SHARES_TAG = "WeightedAverageNumberOfDilutedSharesOutstanding"
EPS_UNIT = "USD/shares"
SHARES_UNIT = "shares"
E3_PATHS = 10000
E3_GRID = 1000
E3_SEED = 0
NW_LAG_COEFFICIENT = 4
NW_LAG_BASE = 100
NW_LAG_EXPONENT = 2 / 9
PLACEBO_SEED = 0

# BUILD F3. {underlying} is replaced with the ticker.
CONTRACT_SYMBOL = r"^{underlying}\d{6}[CP]\d{8}$"
# BUILD F3.3. The first failing check, in this order, is the drop_reason.
OPTION_DROP_SYMBOL = "symbol"
OPTION_DROP_ROOT = "root_symbol"
OPTION_DROP_SIZE = "size"
OPTION_DROP_STRIKE = "strike"
OPTION_CONTRACT_STATUS = "inactive"
OPTION_TIMEFRAME = "1Day"
FILING_FORMS = ("8-K", "8-K/A")
EARNINGS_ITEM = "2.02"
# BUILD F10.2. acceptance_json is UTC; the header is this zone.
NEW_YORK = "America/New_York"
# PLAN S3.1. Periodic reports stored for the reused-ticker check.
PERIODIC_FORMS = ("10-K", "10-Q", "20-F", "40-F")
# PLAN S3.2b. Known reused or share-class tickers, listed even when they do not fail.
REUSED_TICKERS = (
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
# BUILD F7.2. Item 2.02 documents filed in this window, inclusive.
DOCUMENT_START = date(2011, 12, 1)
DOCUMENT_END = LAST_INCLUDED_DATE
# BUILD F7.2. A membership day this many calendar days from the filing date still counts.
DOCUMENT_MEMBER_DAYS = 7
# BUILD F7.2. The first date in this many characters of the exhibit is the release date.
RELEASE_TEXT_CHARS = 3000
# BUILD F7.2. exhibit_head keeps this many characters of the collapsed exhibit text.
EXHIBIT_HEAD_CHARS = 5000
# BUILD F7.2. Skip when ended, ending or as of ends within this many characters and no date lies between.
RELEASE_SKIP_CHARS = 20
EXHIBIT_PREFIX = "EX-99"
PARSE_UNREADABLE = "unreadable"
# PLAN S3.Fr. A stored document with no ACCEPTANCE-DATETIME header.
PARSE_NO_HEADER = "no_header"
# BUILD §10.2. job_log status of one download unit.
JOB_OK = "ok"
JOB_EMPTY = "empty"
JOB_ERROR = "error"
# PLAN S3.Fk. A download 404 is empty with this note and is requested again.
SEC_404_NOTE = "404 no data"
# PLAN S3.Fr. A document whose acceptance header is after the last included day.
SEC_HOLDOUT_NOTE = "holdout"
# PLAN S3.Fk. Tiingo uses the same 404 note as the other download jobs.
TIINGO_404_NOTE = "404 no data"
# BUILD §5.20. companyfacts keeps these tags and every unit published for them.
FACT_TAGS = (EPS_TAG,) + REVENUE_TAGS + (SHARES_TAG,)
SEC_SOURCE = "sec"
CIK_WIDTH = 10
OPTION_TYPES = ("C", "P")
ADJUSTMENTS = ("raw", "all")
CIK_ORIGINS = ("sec_tickers", "manual")

# BUILD F5 and F7. Seconds between requests.
TIINGO_PACE_S = 75
SEC_PACE_S = 0.15
# PLAN S3.Fl. Tries and total retry wait. BUILD §10.3 names the budget, not the numbers.
HTTP_MAX_TRIES = 4
# First retry wait. Later waits double until the cap. 30 s is the S3.Fi network wait.
HTTP_BACKOFF_BASE_S = 30
# Longest backoff wait. 60 s is the old 429 wait.
HTTP_BACKOFF_CAP_S = 60
# Sum of retry waits for one call. Three waits at the cap still fit.
HTTP_RETRY_WAIT_S = 180
# BUILD states no timeout. A request should not wait forever.
HTTP_TIMEOUT_S = 60
# A logged URL drops any query name containing one of these words.
# "authorization" is the Tiingo header, which carries the token.
HTTP_SECRET_WORDS = ("key", "token", "secret", "password", "authorization")
# Header values shorter than this are left alone, so words like "Token" stay.
HTTP_SECRET_MIN_LENGTH = 8
HTTP_REDACTED = "REDACTED"

# Appendix A.
ALPACA_TRADING = "https://paper-api.alpaca.markets"
ALPACA_DATA = "https://data.alpaca.markets"
TIINGO = "https://api.tiingo.com"
SEC_DATA = "https://data.sec.gov"
SEC_WWW = "https://www.sec.gov"
# PLAN S3.0. Former names are separate NAME:CIK: lines in this file.
CIK_LOOKUP_URL = SEC_WWW + "/Archives/edgar/cik-lookup-data.txt"
# Last word dropped after a name is normalised. PLAN S3.0 lists these.
CIK_NAME_SUFFIXES = ("INC", "CORP", "CORPORATION", "CO", "LTD", "PLC", "NV", "LP")
# When no normalised name matches, list this many names that share the first word.
CIK_NEAR_LIMIT = 5
# Empty-name and malformed lookup lines may be at most this share of non-blank lines.
CIK_LOOKUP_MAX_SKIP_SHARE = 0.01
TREASURY_URL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}"
# F6 states no wait. A 429 still waits inside http.py (backoff or Retry-After).
TREASURY_PACE_S = 0
TREASURY_SOURCE = "treasury"
# Appendix A. The other tenors move, so the pull reads these names.
TREASURY_DATE_COLUMN = "Date"
TREASURY_BILL_COLUMN = "3 Mo"

ALPACA_KEY_ENV = "ALPACA_API_KEY_ID"
ALPACA_SECRET_ENV = "ALPACA_API_SECRET_KEY"
TIINGO_KEY_ENV = "TIINGO_API_KEY"
SEC_USER_AGENT_ENV = "SEC_USER_AGENT"
ALPACA_KEY_HEADER = "APCA-API-KEY-ID"
ALPACA_SECRET_HEADER = "APCA-API-SECRET-KEY"
# F2 requests feed=sip. F4 states no Alpaca wait, so the pace is 0.
ALPACA_STOCK_FEED = "sip"
ALPACA_PACE_S = 0
ALPACA_SOURCE = "alpaca"
TIINGO_SOURCE = "tiingo"
# Appendix A: Authorization: Token <key>
TIINGO_AUTH_HEADER = "Authorization"
TIINGO_TOKEN_SCHEME = "Token"
STOCK_TIMEFRAME = "1Day"
ALIAS_COLUMNS = (
    "member_symbol",
    "source",
    "valid_from",
    "query_symbol",
    "valid_to",
    "note",
)
# BUILD §9.2. The panel map draws one of these. Features are decimals; flags are 0 or 1.
PANEL_MAP_FEATURES = ("atm30", "skew30", "term")
PANEL_MAP_FLAGS = ("usable", "eligible")
PANEL_MAP_FIELDS = PANEL_MAP_FEATURES + PANEL_MAP_FLAGS
# BUILD §9.3. The company page draws these three over time.
COMPANY_FEATURES = ("atm30", "skew30", "term")
# PLAN S3.Fv. Stage 3 download order. Each item is (name, module, args).
DOWNLOAD_JOBS = (
    (
        "pull_stocks",
        "v2.pull_stocks",
        (
            "--universe",
            "s1",
            "--start",
            STOCK_PULL_START.isoformat(),
            "--end",
            LAST_INCLUDED_DATE.isoformat(),
        ),
    ),
    (
        "pull_rates",
        "v2.pull_rates",
        ("--years",)
        + tuple(str(year) for year in range(TREASURY_FIRST_YEAR, TREASURY_LAST_YEAR + 1)),
    ),
    ("pull_options", "v2.pull_options", ("--universe", "s1")),
    ("pull_tiingo", "v2.pull_tiingo", ("--universe", "s2")),
    ("pull_sec filings", "v2.pull_sec", ("filings",)),
    ("pull_sec documents", "v2.pull_sec", ("documents",)),
    ("pull_sec facts", "v2.pull_sec", ("facts",)),
    ("checks gaps", "v2.checks", ("gaps",)),
    ("checks sec", "v2.checks", ("sec",)),
    ("checks reused", "v2.checks", ("reused",)),
)
