"""A tiny research database for the Panel map and Company page tests."""

from datetime import date

from v2 import config, db

PREV = date(2025, 1, 31)
DAY = date(2025, 2, 3)
NEXT = date(2025, 2, 4)

_VIEW_MARKS = (
    ("__YEAR_DAYS__", "YEAR_DAYS"),
    ("__OPTION_START__", "OPTION_START"),
    ("__OPTION_END__", "OPTION_END"),
)


def research():
    """AAPL and MSFT are members. QQQ has features and is not a member."""
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    _members(con)
    _features(con)
    _coverage(con)
    _events(con)
    _views(con)
    return con


def _members(con) -> None:
    rows = [
        (PREV, "AAPL"),
        (DAY, "AAPL"),
        (NEXT, "AAPL"),
        (DAY, "MSFT"),
        (NEXT, "MSFT"),
    ]
    con.executemany("INSERT INTO member_day (date, ticker) VALUES (?, ?)", rows)


def _features(con) -> None:
    _feature(con, "AAPL", PREV, 0.28, 0.01, 0.00)
    _feature(con, "AAPL", DAY, 0.30, 0.02, 0.01)
    _feature(con, "AAPL", NEXT, None, None, None)
    _feature(con, "MSFT", DAY, 0.25, 0.01, 0.00)
    _feature(con, "QQQ", DAY, 0.18, 0.00, 0.00)


def _coverage(con) -> None:
    rows = [
        ("AAPL", PREV, True, 40, True),
        ("AAPL", DAY, True, 41, True),
        ("AAPL", NEXT, False, 42, True),
        ("MSFT", DAY, True, 10, False),
        ("QQQ", DAY, True, 40, True),
    ]
    con.executemany(
        """
        INSERT INTO coverage (underlying, date, usable, usable_count_60, eligible)
        VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )


def _events(con) -> None:
    con.execute(
        """
        INSERT INTO event (accession, ticker, day0, keep)
        VALUES ('E-keep', 'AAPL', ?, TRUE),
               ('E-drop', 'MSFT', ?, FALSE),
               ('E-qqq', 'QQQ', ?, TRUE)
        """,
        [DAY, NEXT, DAY],
    )


def _feature(con, ticker, day, atm30, skew30, term) -> None:
    con.execute(
        """
        INSERT INTO surface_feature (
            underlying, date, atm30, skew30, term, atm60, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [ticker, day, atm30, skew30, term, atm30, None],
    )


def _views(con) -> None:
    script = config.VIEWS_SQL.read_text(encoding="utf-8")
    for mark, name in _VIEW_MARKS:
        value = getattr(config, name)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        script = script.replace(mark, str(value))
    con.execute(script)
