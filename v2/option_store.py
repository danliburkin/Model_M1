"""Upsert one underlying and expiry, then drop window bars the response lost."""

from __future__ import annotations

from datetime import date

from v2 import db

CONTRACT_COLUMNS = (
    "contract",
    "underlying",
    "expiry",
    "type",
    "strike",
    "root_symbol",
    "size",
    "kept",
    "drop_reason",
)
BAR_COLUMNS = (
    "contract",
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "vwap",
    "trades",
)


def replace_pair(con, underlying, expiry, start, end, contracts: list, bars: list) -> int:
    """Upsert contracts and bars, then drop window bars the response no longer has."""
    return pair_counts(con, underlying, expiry, start, end, contracts, bars)[1]


def pair_counts(con, underlying, expiry, start, end, contracts: list, bars: list) -> tuple:
    """(contracts written, bars written, contracts deleted, bars deleted)."""

    def write() -> tuple:
        db.upsert_keep(
            con,
            "option_contract",
            CONTRACT_COLUMNS,
            ("contract",),
            contracts,
            replace=("kept", "drop_reason"),
        )
        db.upsert_keep(con, "option_bar", BAR_COLUMNS, ("contract", "date"), bars)
        bars_deleted = _delete_missing_bars(con, underlying, expiry, start, end, bars)
        contracts_deleted = _drop_unused(con, underlying, expiry, contracts)
        return len(contracts), len(bars), contracts_deleted, bars_deleted

    return db.run_unit(con, write)


def _delete_missing_bars(con, underlying, expiry, start, end, bars) -> int:
    wanted = {(row[0], row[1]) for row in bars}
    found = con.execute(
        """
        SELECT contract, date
        FROM option_bar
        WHERE date BETWEEN ? AND ?
          AND contract IN (
            SELECT contract FROM option_contract
            WHERE underlying = ? AND expiry = ?
          )
        """,
        [start, end, underlying, expiry],
    ).fetchall()
    drop = [pair for pair in found if (pair[0], pair[1]) not in wanted]
    if drop:
        con.executemany(
            "DELETE FROM option_bar WHERE contract = ? AND date = ?",
            drop,
        )
    return len(drop)


def _drop_unused(con, underlying: str, expiry: date, contracts: list) -> int:
    keep = [row[0] for row in contracts] or [""]
    marks = ", ".join(["?"] * len(keep))
    params = [underlying, expiry, *keep]
    deleted = int(
        con.execute(
            f"""
            SELECT COUNT(*) FROM option_contract
            WHERE underlying = ? AND expiry = ?
              AND contract NOT IN ({marks})
              AND contract NOT IN (SELECT DISTINCT contract FROM option_bar)
            """,
            params,
        ).fetchone()[0]
    )
    con.execute(
        f"""
        DELETE FROM option_contract
        WHERE underlying = ? AND expiry = ?
          AND contract NOT IN ({marks})
          AND contract NOT IN (SELECT DISTINCT contract FROM option_bar)
        """,
        params,
    )
    return deleted
