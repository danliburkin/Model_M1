"""Lean and reading rules, run through the SQL files."""

from datetime import date, timedelta

import pytest

from v2 import db
from v2.calendar_job import sessions_covering
from v3 import config
from v3.export import month_sql, read_sql

DAY = date(2024, 6, 3)
EXPIRY = DAY + timedelta(days=30)


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.SQL_DIR / "schema.sql")
    sessions = sessions_covering(date(2024, 5, 1), date(2024, 7, 31))
    con.execute("CREATE TABLE session (n INTEGER, date DATE)")
    con.executemany("INSERT INTO session VALUES (?, ?)", list(enumerate(sessions)))
    con.execute("CREATE TABLE lean (act_symbol VARCHAR, date DATE, lean DOUBLE)")
    return con


def _option(con, day, strike, kind, delta, vol=0.30, bid=3.0, ask=3.2, expiry=EXPIRY, symbol="AAA"):
    con.execute(
        "INSERT INTO option_chain VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [day, symbol, expiry, strike, kind, bid, ask, vol, delta],
    )


def _lean(con, month=date(2024, 6, 1)):
    con.execute(month_sql("lean_month.sql", month))
    return con.execute("SELECT lean FROM lean WHERE act_symbol = 'AAA'").fetchall()


def test_same_vol_keeps_put_nearest_half_delta():
    con = _con()
    _option(con, DAY, 90, "Put", -0.27, vol=0.40)
    _option(con, DAY, 80, "Put", -0.12, vol=0.40)
    _option(con, DAY, 70, "Put", -0.04, vol=0.40)
    _option(con, DAY, 100, "Call", 0.50, vol=0.25)
    assert _lean(con) == [(0.40 - 0.25,)]
    con.close()


def test_copy_outside_band_leaves_no_usable_put():
    con = _con()
    _option(con, DAY, 90, "Put", -0.47, vol=0.40)
    _option(con, DAY, 80, "Put", -0.27, vol=0.40)
    _option(con, DAY, 100, "Call", 0.50, vol=0.25)
    assert _lean(con) == []
    con.close()


def test_quote_gap_rule():
    con = _con()
    _option(con, DAY, 90, "Put", -0.25, vol=0.40, bid=3.0, ask=5.0)
    _option(con, DAY, 100, "Call", 0.50, vol=0.25, bid=3.0, ask=5.0)
    assert _lean(con) == [(0.40 - 0.25,)]
    con.close()

    con = _con()
    _option(con, DAY, 90, "Put", -0.25, bid=0.0, ask=1.0)
    _option(con, DAY, 100, "Call", 0.50)
    assert _lean(con) == []
    con.close()

    con = _con()
    _option(con, DAY, 90, "Put", -0.25, bid=3.0, ask=2.0)
    _option(con, DAY, 100, "Call", 0.50)
    assert _lean(con) == []
    con.close()


def test_expiry_nearer_thirty_days():
    con = _con()
    near = DAY + timedelta(days=25)
    far = DAY + timedelta(days=35)
    _option(con, DAY, 90, "Put", -0.25, vol=0.41, expiry=near)
    _option(con, DAY, 100, "Call", 0.50, vol=0.21, expiry=near)
    _option(con, DAY, 90, "Put", -0.25, vol=0.55, expiry=far)
    _option(con, DAY, 100, "Call", 0.50, vol=0.22, expiry=far)
    assert _lean(con) == [(0.41 - 0.21,)]
    con.close()


def _smile(con, puts, calls, expiry=EXPIRY):
    for kind, quotes in (("Put", puts), ("Call", calls)):
        for strike, (delta, vol) in enumerate(quotes, 50):
            _option(con, DAY, strike, kind, delta, vol=vol, expiry=expiry)


def test_line_between_the_strikes_around_each_target():
    con = _con()
    _smile(con, [(-0.10, 0.50), (-0.20, 0.44), (-0.40, 0.36)], [(0.20, 0.25), (0.45, 0.26), (0.70, 0.31)])
    assert _lean(con)[0][0] == pytest.approx(0.42 - 0.27)
    con.close()


def test_leg_with_one_side_keeps_the_nearest_strike():
    con = _con()
    _smile(con, [(-0.04, 0.60), (-0.30, 0.40), (-0.44, 0.35)], [(0.50, 0.25), (0.60, 0.27)])
    assert _lean(con) == [(0.40 - 0.25,)]
    con.close()


def test_expiry_with_strikes_on_both_sides_comes_first():
    con = _con()
    _smile(con, [(-0.30, 0.40)], [(0.50, 0.25)])
    _smile(con, [(-0.20, 0.50), (-0.30, 0.46)], [(0.50, 0.25)], expiry=DAY + timedelta(days=44))
    assert _lean(con)[0][0] == pytest.approx(0.48 - 0.25)
    con.close()


def _report_db():
    con = _con()
    con.execute(
        "CREATE TABLE option_day AS SELECT DISTINCT act_symbol, date FROM option_chain"
    )
    return con


def _pair(con, day, symbol="AAA"):
    expiry = day + timedelta(days=30)
    _option(con, day, 90, "Put", -0.25, vol=0.40, expiry=expiry, symbol=symbol)
    _option(con, day, 100, "Call", 0.50, vol=0.25, expiry=expiry, symbol=symbol)


def test_wednesday_after_close_uses_monday_reading():
    con = _report_db()
    _pair(con, date(2024, 6, 3))
    _pair(con, date(2024, 6, 5))
    con.execute("INSERT INTO eps_history VALUES ('AAA', DATE '2024-05-01', 1, 1)")
    con.execute(
        "INSERT INTO earnings_calendar VALUES ('AAA', DATE '2024-06-05', 'After market close')"
    )
    con.execute("DELETE FROM lean")
    con.execute(month_sql("lean_month.sql", date(2024, 6, 1)))
    con.execute("DELETE FROM option_day")
    con.execute(
        "INSERT INTO option_day SELECT DISTINCT act_symbol, date FROM option_chain"
    )
    con.execute(read_sql("report_state.sql"))
    last = con.execute("SELECT last_date FROM report_state").fetchone()[0]
    assert last == date(2024, 6, 3)
    con.close()


def test_earlier_reading_prefers_nine_days():
    con = _report_db()
    last = date(2024, 6, 12)
    _pair(con, last)
    _pair(con, date(2024, 6, 7))
    _pair(con, date(2024, 6, 3))
    con.execute("INSERT INTO eps_history VALUES ('AAA', DATE '2024-05-01', 1, 1)")
    con.execute(
        "INSERT INTO earnings_calendar VALUES ('AAA', DATE '2024-06-13', 'After market close')"
    )
    con.execute(month_sql("lean_month.sql", date(2024, 6, 1)))
    con.execute("DELETE FROM option_day")
    con.execute(
        "INSERT INTO option_day SELECT DISTINCT act_symbol, date FROM option_chain"
    )
    con.execute(read_sql("report_state.sql"))
    earlier = con.execute("SELECT earlier_date FROM report_state").fetchone()[0]
    assert earlier == date(2024, 6, 3)
    con.close()


def test_saturday_report_window():
    con = _report_db()
    con.execute("INSERT INTO eps_history VALUES ('AAA', DATE '2024-05-01', 1, 1)")
    con.execute("INSERT INTO earnings_calendar VALUES ('AAA', DATE '2024-06-08', NULL)")
    con.execute(read_sql("report_state.sql"))
    start_n, end_n = con.execute("SELECT start_n, end_n FROM report_state").fetchone()
    start = con.execute("SELECT date FROM session WHERE n = ?", [start_n]).fetchone()[0]
    end = con.execute("SELECT date FROM session WHERE n = ?", [end_n]).fetchone()[0]
    assert (start, end) == (date(2024, 6, 7), date(2024, 6, 10))
    con.close()


def test_day_75_counts_and_day_76_does_not():
    con = _report_db()
    period_end = date(2024, 3, 25)
    con.execute("INSERT INTO eps_history VALUES ('AAA', ?, 1, 1)", [period_end])
    con.execute(
        "INSERT INTO earnings_calendar VALUES ('AAA', ?, 'After market close')",
        [period_end + timedelta(days=75)],
    )
    con.execute(read_sql("report_state.sql"))
    assert con.execute("SELECT COUNT(*) FROM report_state").fetchone()[0] == 1
    con.execute("UPDATE earnings_calendar SET date = date + 1")
    con.execute(read_sql("report_state.sql"))
    assert con.execute("SELECT COUNT(*) FROM report_state").fetchone()[0] == 0
    con.close()
