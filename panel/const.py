"""Dates and pacing shared by the collector, the export, and the views."""

from datetime import date

HOLDOUT_START = date(2026, 5, 1)
WINDOW_FLOOR = date(2024, 12, 1)
HISTORY_DAYS = 720
UNIVERSE_AS_OF = "2026-11"
MIN_MASSIVE_INTERVAL = 12.5
MIN_ALPACA_INTERVAL = 0.4
RETRY_429_SLEEP = 60.0
MAX_TRIES = 4
ALPACA_BATCH = 100
