"""A tiny raw database for the bar-gap check tests."""

from datetime import date

from v2 import config, db

DAY_2012 = date(2012, 1, 3)
DAY_2023 = date(2023, 1, 3)
DAY_2024A = date(2024, 1, 2)
DAY_2024B = date(2024, 1, 3)


def raw():
    """AAA misses one option day. BBB misses Alpaca. CCC has no option bars. QQQ is empty."""
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    _calendar(con)
    _members(con)
    _stocks(con)
    _options(con)
    return con


def three_option_gaps():
    """DDD is a member on three sessions and has no option bar."""
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    days = (date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4))
    for day in days:
        con.execute("INSERT INTO session (date) VALUES (?)", [day])
        con.execute("INSERT INTO member_day (date, ticker) VALUES (?, 'DDD')", [day])
    return con


def empty_members():
    """Schema and sessions, with no membership rows."""
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    _calendar(con)
    return con


def _calendar(con) -> None:
    for day in (DAY_2012, DAY_2023, DAY_2024A, DAY_2024B):
        con.execute("INSERT INTO session (date) VALUES (?)", [day])


def _members(con) -> None:
    rows = [
        (DAY_2012, "AAA"),
        (DAY_2023, "AAA"),
        (DAY_2024A, "AAA"),
        (DAY_2024B, "AAA"),
        (DAY_2024A, "BBB"),
        (DAY_2024A, "CCC"),
        (DAY_2024B, "CCC"),
    ]
    con.executemany("INSERT INTO member_day (date, ticker) VALUES (?, ?)", rows)


def _stocks(con) -> None:
    for day in (DAY_2023, DAY_2024A, DAY_2024B):
        _alpaca(con, "AAA", day)
    for day in (DAY_2024A, DAY_2024B):
        _alpaca(con, "CCC", day)
    for day in (DAY_2012, DAY_2023, DAY_2024A, DAY_2024B):
        _tiingo(con, "AAA", day)
    _tiingo(con, "BBB", DAY_2024A)
    _tiingo(con, "CCC", DAY_2024A)
    _tiingo(con, "CCC", DAY_2024B)


def _options(con) -> None:
    con.execute(
        """
        INSERT INTO option_contract (
            contract, underlying, expiry, type, strike, root_symbol, size, kept, drop_reason
        )
        VALUES
            ('AAA240216C00100000', 'AAA', '2024-02-16', 'C', 100, 'AAA', 100, true, NULL),
            ('BBB240216C00100000', 'BBB', '2024-02-16', 'C', 100, 'BBB', 100, true, NULL)
        """
    )
    con.execute(
        """
        INSERT INTO option_bar (contract, date, open, high, low, close, volume, vwap, trades)
        VALUES
            ('AAA240216C00100000', '2024-01-02', 1, 1, 1, 1, 1, 1, 10),
            ('BBB240216C00100000', '2024-01-02', 1, 1, 1, 1, 1, 1, 10)
        """
    )


def _alpaca(con, ticker: str, day: date) -> None:
    for adjustment in ("raw", "all"):
        con.execute(
            """
            INSERT INTO alpaca_stock_bar (
                ticker, date, adjustment, open, high, low, close, volume, vwap, trades
            )
            VALUES (?, ?, ?, 1, 1, 1, 1, 1, 1, 1)
            """,
            [ticker, day, adjustment],
        )


def _tiingo(con, ticker: str, day: date) -> None:
    con.execute(
        """
        INSERT INTO tiingo_daily (
            ticker, date, open, high, low, close, volume,
            adj_open, adj_high, adj_low, adj_close, adj_volume, div_cash, split_factor
        )
        VALUES (?, ?, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1)
        """,
        [ticker, day],
    )
