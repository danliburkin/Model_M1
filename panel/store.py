"""INSERT OR REPLACE writers. A repeated bar keeps one row."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone

import duckdb


def _now() -> datetime:
    return datetime.now(timezone.utc)


def stock_bars(con: duckdb.DuckDBPyConnection, rows: list[dict]) -> None:
    con.executemany(
        """
        INSERT OR REPLACE INTO stock_bar
        (ticker, date, open, high, low, close, volume, vwap)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            [
                row["ticker"],
                row["date"],
                row.get("open"),
                row.get("high"),
                row.get("low"),
                row.get("close"),
                row.get("volume"),
                row.get("vwap"),
            ]
            for row in rows
        ],
    )


def option_bars(con: duckdb.DuckDBPyConnection, rows: list[dict]) -> None:
    con.executemany(
        """
        INSERT OR REPLACE INTO option_bar
        (contract, date, open, high, low, close, volume, vwap, trades, source)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            [
                row["contract"],
                row["date"],
                row.get("open"),
                row.get("high"),
                row.get("low"),
                row.get("close"),
                row.get("volume"),
                row.get("vwap"),
                row.get("trades"),
                row["source"],
            ]
            for row in rows
        ],
    )


def contracts(con: duckdb.DuckDBPyConnection, rows: list[dict]) -> None:
    con.executemany(
        """
        INSERT OR REPLACE INTO contract
        (contract, underlying, expiry, contract_type, strike)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            [row["contract"], row["underlying"], row["expiry"], row["contract_type"], row["strike"]]
            for row in rows
        ],
    )


def actions(con: duckdb.DuckDBPyConnection, rows: list[dict]) -> None:
    con.executemany(
        """
        INSERT OR REPLACE INTO corporate_action
        (ticker, kind, ex_date, payload_json)
        VALUES (?, ?, ?, ?)
        """,
        [[row["ticker"], row["kind"], row["ex_date"], row["payload_json"]] for row in rows],
    )


def expiry_plan(con: duckdb.DuckDBPyConnection, row: dict) -> None:
    con.execute(
        """
        INSERT OR REPLACE INTO expiry_plan VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            row["underlying"],
            row["expiry"],
            row["span_start"],
            row["span_end"],
            row["s_lo"],
            row["s_hi"],
            row["listed_as_of"],
            row["n_listed"],
            row["n_dropped_nonstandard"],
            row["n_selected"],
        ],
    )


def sessions(con: duckdb.DuckDBPyConnection, rows: list[tuple[date, date | None]]) -> None:
    con.executemany(
        "INSERT OR REPLACE INTO xnys_session VALUES (?, ?)",
        rows,
    )


def action_record(ticker: str, kind: str, raw: dict) -> dict | None:
    field = "execution_date" if kind == "split" else "ex_dividend_date"
    raw_date = raw.get(field) or raw.get("ex_date")
    if not raw_date:
        return None
    return {
        "ticker": ticker,
        "kind": kind,
        "ex_date": date.fromisoformat(str(raw_date)[:10]),
        "payload_json": json.dumps(raw, sort_keys=True, default=str),
    }


def touch() -> datetime:
    return _now()
