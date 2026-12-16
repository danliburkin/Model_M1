#!/usr/bin/env python3
"""Fold legacy per-day empty option rows into one checked range per contract.

Run once. Opening the database does not read options_empty_days.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.pull import collapse_legacy_empty_days, get_db


def main() -> None:
    con = get_db()
    try:
        before = con.execute("SELECT COUNT(*) FROM options_empty_days").fetchone()[0]
        collapse_legacy_empty_days(con)
        after = con.execute("SELECT COUNT(*) FROM options_empty_days").fetchone()[0]
    finally:
        con.close()
    print(f"options_empty_days {before} -> {after}")


if __name__ == "__main__":
    main()
