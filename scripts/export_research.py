#!/usr/bin/env python3
"""Write data/research.duckdb from the panel. Dates on or after the holdout stay out."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel.db import PANEL_DB, RESEARCH_DB, connect
from panel.export import export_research


def main() -> int:
    con = connect(PANEL_DB)
    try:
        export_research(con, RESEARCH_DB)
    finally:
        con.close()
    print(f"wrote {RESEARCH_DB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
