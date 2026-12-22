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

    def write() -> int:
        db.upsert_keep(
            con,
            "option_contract",
            CONTRACT_COLUMNS,
            ("contract",),
            contracts,
            replace=("kept", "drop_reason"),
        )
        db.upsert_keep(con, "option_bar", BAR_COLUMNS, ("contract", "date"), bars)
        _delete_missing_bars(con, underlying, expiry, start, end, bars)
        _drop_unused(con, underlying, expiry, contracts)
        return len(bars)

    return db.run_unit(con, write)


def _delete_missing_bars(con, underlying, expiry, start, end, bars) -> None:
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


def _drop_unused(con, underlying: str, expiry: date, contracts: list) -> None:
    keep = [row[0] for row in contracts] or [""]
    marks = ", ".join(["?"] * len(keep))
    con.execute(
        f"""
        DELETE FROM option_contract
        WHERE underlying = ? AND expiry = ?
          AND contract NOT IN ({marks})
          AND contract NOT IN (SELECT DISTINCT contract FROM option_bar)
        """,
        [underlying, expiry, *keep],
    )
