"""Report-date matching and the count funnel on invented tables."""

from datetime import date, timedelta

from v2 import db
from v3 import config
from v3.count import run

SESSIONS = [
    date(2024, 1, 2) + timedelta(days=offset)
    for offset in range(0, 80)
    if (date(2024, 1, 2) + timedelta(days=offset)).weekday() < 5
]


def _db():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.SQL_DIR / "schema.sql")
    return con


def _history(con, period_end):
    con.execute(
        "INSERT INTO eps_history VALUES ('AAA', ?, 1.0, 0.9)",
        [period_end],
    )


def _calendar(con, day):
    con.execute(
        "INSERT INTO earnings_calendar VALUES ('AAA', ?, 'After market close')",
        [day],
    )


def test_day_75_counts_and_day_76_does_not():
    con = _db()
    period_end = date(2024, 1, 2)
    _history(con, period_end)
    _calendar(con, period_end + timedelta(days=75))
    rows = con.execute((config.SQL_DIR / "report_match.sql").read_text()).fetchall()
    assert len(rows) == 1
    con.execute("DELETE FROM earnings_calendar")
    _calendar(con, period_end + timedelta(days=76))
    rows = con.execute((config.SQL_DIR / "report_match.sql").read_text()).fetchall()
    assert rows == []
    con.close()


def test_two_calendar_dates_are_dropped():
    con = _db()
    period_end = date(2024, 1, 2)
    _history(con, period_end)
    _calendar(con, date(2024, 1, 20))
    _calendar(con, date(2024, 1, 25))
    result = run(con, SESSIONS)
    assert result["drops"]["several calendar dates"] == 1
    assert result["kept"] == []
    con.close()
