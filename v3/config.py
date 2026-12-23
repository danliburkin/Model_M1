"""Paths, dates, and protocol numbers for the v3 count."""

from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "v3"
DB_PATH = ROOT / "data" / "v3.duckdb"
SQL_DIR = ROOT / "v3" / "sql"
COUNT_PATH = ROOT / "docs" / "v3" / "COUNT.md"
RESULT_PATH = ROOT / "docs" / "v3" / "RESULT.md"
LEDGER_PATH = ROOT / "research" / "ledger.jsonl"
DOLT_ROOT = Path.home() / "Projects" / "M1" / "dolt"

LAST_DATE = date(2026, 4, 30)
OPTION_FIRST_MONTH = date(2019, 12, 1)
OPTION_LAST_MONTH = date(2026, 4, 1)
SESSION_START = date(2019, 9, 1)

COUNT_GATE = 15000
QUARTER_MIN = 266
