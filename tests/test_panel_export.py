"""The research database stops at the holdout and has no operational tables."""

from datetime import date, timedelta

import duckdb

from panel.const import HOLDOUT_START
from panel.db import connect
from panel.export import export_research
from panel.store import actions, contracts, option_bars, sessions, stock_bars


def _stock(day, close):
    return {
        "ticker": "NVDA",
        "date": day,
        "open": 1,
        "high": 1,
        "low": 1,
        "close": close,
        "volume": 1,
        "vwap": 1,
    }


def _contract(name):
    return {
        "contract": name,
        "underlying": "NVDA",
        "expiry": date(2026, 6, 18),
        "contract_type": "call",
        "strike": 10,
    }


def _bar(name, day):
    return {
        "contract": name,
        "date": day,
        "open": 1,
        "high": 1,
        "low": 1,
        "close": 1,
        "volume": 1,
        "vwap": 1,
        "trades": 1,
        "source": "massive",
    }


def test_export_has_no_holdout_rows_or_operational_tables(tmp_path):
    panel = connect(tmp_path / "panel.duckdb")
    before = HOLDOUT_START - timedelta(days=10)
    stock_bars(panel, [_stock(before, 10), _stock(HOLDOUT_START, 99)])
    contracts(panel, [_contract("O:KEEP"), _contract("O:DROP")])
    option_bars(panel, [_bar("O:KEEP", before), _bar("O:DROP", HOLDOUT_START)])
    actions(
        panel,
        [
            {"ticker": "NVDA", "kind": "split", "ex_date": before, "payload_json": "{}"},
            {
                "ticker": "NVDA",
                "kind": "split",
                "ex_date": HOLDOUT_START,
                "payload_json": "{}",
            },
        ],
    )
    sessions(panel, [(before, None), (HOLDOUT_START, before)])
    panel.execute(
        "INSERT INTO expiry_plan VALUES ('NVDA', ?, ?, ?, 1, 1, ?, 1, 0, 1)",
        [date(2026, 6, 18), before, before, before],
    )
    panel.execute(
        """
        INSERT INTO pull_job VALUES
        ('job', 'bars', 'NVDA', NULL, '[]', NULL, NULL, 'massive', 'ok', 0, NULL, NULL)
        """
    )
    panel.execute("INSERT INTO api_call VALUES (NULL, 'massive', 'https://example', 200, 1)")
    panel.execute("INSERT INTO meta VALUES ('window_start', '2024-12-01')")
    dest = tmp_path / "research.duckdb"
    export_research(panel, dest)
    research = duckdb.connect(str(dest), read_only=True)
    tables = {row[0] for row in research.execute("SHOW TABLES").fetchall()}
    assert "expiry_plan" not in tables
    assert "pull_job" not in tables
    assert "api_call" not in tables
    latest_stock = research.execute("SELECT MAX(date) FROM stock_bar").fetchone()[0]
    latest_option = research.execute("SELECT MAX(date) FROM option_bar").fetchone()[0]
    latest_action = research.execute("SELECT MAX(ex_date) FROM corporate_action").fetchone()[0]
    holdout_days = research.execute(
        "SELECT COUNT(*) FROM company_day WHERE date >= ?", [HOLDOUT_START]
    ).fetchone()[0]
    holdout_meta = research.execute(
        "SELECT value FROM meta WHERE key = 'holdout_start'"
    ).fetchone()[0]
    assert latest_stock < HOLDOUT_START
    assert latest_option < HOLDOUT_START
    assert latest_action < HOLDOUT_START
    assert holdout_days == 0
    assert research.execute("SELECT contract FROM contract").fetchall() == [("O:KEEP",)]
    assert holdout_meta == "2026-05-01"
