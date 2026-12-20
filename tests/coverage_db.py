"""A tiny research database for the coverage check tests."""

from datetime import date

from v2 import config, db

BEFORE = date(2023, 12, 29)
JAN = date(2025, 1, 31)
FEB3 = date(2025, 2, 3)
FEB4 = date(2025, 2, 4)
MAR3 = date(2025, 3, 3)
HOLD = date(2026, 5, 1)


def research():
    """AAA and BBB are members. QQQ has coverage and is not a member."""
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    _calendar(con)
    _members(con)
    _coverage(con)
    _drops(con)
    return con


def empty_window():
    """Schema only. The option window has no session."""
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    return con


def _calendar(con) -> None:
    for day in (BEFORE, JAN, FEB3, FEB4, MAR3, HOLD):
        con.execute("INSERT INTO session (date) VALUES (?)", [day])


def _members(con) -> None:
    rows = [
        (BEFORE, "AAA"),
        (JAN, "AAA"),
        (FEB3, "AAA"),
        (FEB4, "AAA"),
        (MAR3, "AAA"),
        (HOLD, "AAA"),
        (FEB3, "BBB"),
        (HOLD, "BBB"),
    ]
    con.executemany("INSERT INTO member_day (date, ticker) VALUES (?, ?)", rows)


def _coverage(con) -> None:
    rows = [
        ("AAA", BEFORE, True, 40, True),
        ("AAA", JAN, True, 40, True),
        ("AAA", FEB3, True, 41, True),
        ("AAA", FEB4, False, 42, True),
        ("AAA", MAR3, True, 10, False),
        ("AAA", HOLD, True, 50, True),
        ("QQQ", FEB3, True, 40, True),
        ("QQQ", HOLD, True, 50, True),
        ("ZZZ", FEB3, True, 40, True),
    ]
    con.executemany(
        """
        INSERT INTO coverage (underlying, date, usable, usable_count_60, eligible)
        VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )


def _drops(con) -> None:
    con.execute(
        """
        INSERT INTO surface_month (
            underlying, month, days, market, no_dividend_data, trades, vwap,
            strike, otm, dividend_in_window
        ) VALUES
            ('AAA', '2025-01', 1, 0, 2, 0, 0, 0, 0, 1),
            ('AAA', '2025-02', 0, 1, 0, 3, 0, 0, 1, 2),
            ('QQQ', '2025-02', 0, 0, 0, 0, 4, 0, 0, 0),
            ('ZZZ', '2025-02', 9, 9, 9, 9, 9, 9, 9, 9)
        """
    )
