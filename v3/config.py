"""Paths, dates, and protocol numbers for the v3 count."""

from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "v3"
DB_PATH = ROOT / "data" / "v3.duckdb"
SQL_DIR = ROOT / "v3" / "sql"
COUNT_PATH = ROOT / "docs" / "v3" / "COUNT.md"
DOLT_ROOT = Path.home() / "Projects" / "M1" / "dolt"

HOLDOUT = date(2026, 5, 1)
LAST_DATE = date(2026, 4, 30)
CALENDAR_START = date(2020, 1, 2)
OPTION_FIRST_MONTH = date(2019, 12, 1)
OPTION_LAST_MONTH = date(2026, 4, 1)
PRICE_START = date(2019, 9, 1)
CALENDAR_EXPORT_START = date(2020, 1, 1)
ESTIMATE_START = date(2019, 11, 1)
SESSION_START = date(2019, 9, 1)

MIN_DAYS = 20
MAX_DAYS = 50
TARGET_DAYS = 30
MATCH_DAYS = 75
PUT_TARGET = -0.25
CALL_TARGET = 0.50
PUT_LOW = -0.45
PUT_HIGH = -0.15
CALL_LOW = 0.35
CALL_HIGH = 0.65
COPY_DELTA = 0.50
EARLIER_DAYS = 7
EARLIER_MIN = 5
EARLIER_MAX = 9
SIZE_SESSIONS = 60
SIZE_MIN_SESSIONS = 40
COUNT_GATE = 15000
QUARTER_MIN = 266

OPTION_COLUMNS = (
    "date",
    "act_symbol",
    "expiration",
    "strike",
    "call_put",
    "bid",
    "ask",
    "vol",
    "delta",
)
