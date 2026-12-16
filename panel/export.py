"""Copy the research period into data/research.duckdb and apply the views."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb

from panel.const import HOLDOUT_START
from panel.db import meta_get, meta_set_once, run_script
from panel.views import apply_views

RESEARCH_DDL = """
CREATE TABLE stock_bar (
    ticker VARCHAR, date DATE, open DOUBLE, high DOUBLE, low DOUBLE,
    close DOUBLE, volume DOUBLE, vwap DOUBLE, PRIMARY KEY (ticker, date)
);
CREATE TABLE option_bar (
    contract VARCHAR, date DATE, open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE,
    volume DOUBLE, vwap DOUBLE, trades INTEGER, source VARCHAR,
    PRIMARY KEY (contract, date)
);
CREATE TABLE contract (
    contract VARCHAR PRIMARY KEY, underlying VARCHAR, expiry DATE,
    contract_type VARCHAR, strike DOUBLE
);
CREATE TABLE corporate_action (
    ticker VARCHAR, kind VARCHAR, ex_date DATE, payload_json VARCHAR,
    PRIMARY KEY (ticker, kind, ex_date)
);
CREATE TABLE xnys_session (date DATE PRIMARY KEY, prev_date DATE);
CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR);
"""


def _copy(source, dest, table: str, columns: str, where: str, params: list) -> None:
    rows = source.execute(f"SELECT {columns} FROM {table} WHERE {where}", params).fetchall()
    if not rows:
        return
    marks = ", ".join("?" * len(rows[0]))
    dest.executemany(f"INSERT INTO {table} ({columns}) VALUES ({marks})", rows)


def export_research(
    panel,
    dest: Path,
    holdout: date = HOLDOUT_START,
) -> None:
    meta_set_once(panel, "holdout_start", holdout.isoformat())
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    if tmp.exists():
        tmp.unlink()
    wal = Path(str(tmp) + ".wal")
    if wal.exists():
        wal.unlink()
    out = duckdb.connect(str(tmp))
    try:
        run_script(out, RESEARCH_DDL)
        _copy(panel, out, "stock_bar",
              "ticker, date, open, high, low, close, volume, vwap",
              "date < ?", [holdout])
        _copy(panel, out, "option_bar",
              "contract, date, open, high, low, close, volume, vwap, trades, source",
              "date < ?", [holdout])
        _copy(
            panel,
            out,
            "contract",
            "contract, underlying, expiry, contract_type, strike",
            "contract IN (SELECT contract FROM option_bar WHERE date < ?)",
            [holdout],
        )
        _copy(panel, out, "corporate_action",
              "ticker, kind, ex_date, payload_json",
              "ex_date < ?", [holdout])
        _copy(panel, out, "xnys_session", "date, prev_date", "date < ?", [holdout])
        for key, value in panel.execute("SELECT key, value FROM meta").fetchall():
            out.execute("INSERT INTO meta VALUES (?, ?)", [key, value])
        if meta_get(out, "holdout_start") is None:
            out.execute("INSERT INTO meta VALUES ('holdout_start', ?)", [holdout.isoformat()])
        apply_views(out)
        out.execute("CHECKPOINT")
    finally:
        out.close()
    if dest.exists():
        dest.unlink()
    dest_wal = Path(str(dest) + ".wal")
    if dest_wal.exists():
        dest_wal.unlink()
    tmp.replace(dest)
