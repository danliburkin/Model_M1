"""Surface filters, the smile, feature reads, and the 36-of-60 rule."""

import math
from datetime import date, timedelta

import duckdb
import pytest

from v2 import bs, config, db, surface


def test_filters_reject_in_listed_order() -> None:
    assert surface.filter_reason(9, 0.05, 50.0, 100.0) == config.FILTER_TRADES
    assert surface.filter_reason(None, 1.0, 100.0, 100.0) == config.FILTER_TRADES
    assert surface.filter_reason(10, 0.09, 100.0, 100.0) == config.FILTER_VWAP
    assert surface.filter_reason(10, None, 100.0, 100.0) == config.FILTER_VWAP
    assert surface.filter_reason(10, float("nan"), 100.0, 100.0) == config.FILTER_VWAP
    assert surface.filter_reason(10, 0.10, 74.0, 100.0) == config.FILTER_STRIKE
    assert surface.filter_reason(10, 0.10, 126.0, 100.0) == config.FILTER_STRIKE
    assert surface.filter_reason(10, 0.10, None, 100.0) == config.FILTER_STRIKE
    assert surface.filter_reason(10, 0.10, 75.0, 100.0) is None
    assert surface.filter_reason(10, 0.10, 125.0, 100.0) is None
    assert surface.filter_reason(10, 0.10, 100.0, 100.0) is None


def test_bar_skip_uses_the_surface_order() -> None:
    assert config.BAR_SKIP_REASONS == (
        "days", "market", "no_dividend_data", "trades", "vwap", "strike", "otm",
    )
    # Days win before a failing trade count. The ends of the window are kept.
    assert surface.bar_skip("C", 110, 6, 100, 0, 0, 1.0, 1) == config.FILTER_DAYS
    assert surface.bar_skip("C", 110, None, 100, 0, 0, 1.0, 10) == config.FILTER_DAYS
    assert surface.bar_skip("C", 110, 121, 100, 0, 0, 1.0, 10) == config.FILTER_DAYS
    assert surface.bar_skip("C", 110, 7, 100, 0, 0, 1.0, 10) is None
    assert surface.bar_skip("C", 110, 120, 100, 0, 0, 1.0, 10) is None
    # A missing or unusable market stops before the filters. Spot 0 must not divide.
    assert surface.bar_skip("C", 110, 30, None, 0, 0, 1.0, 1) == config.FILTER_MARKET
    assert surface.bar_skip("C", 110, 30, 0, 0, 0, 1.0, 10) == config.FILTER_MARKET
    assert surface.bar_skip("C", 110, 30, 100, None, 0, 1.0, 10) == config.FILTER_MARKET
    assert surface.bar_skip("C", 110, 30, 100, -200, 0, 1.0, 10) == config.FILTER_MARKET
    assert surface.bar_skip("C", 110, 30, 100, 0, None, 1.0, 10) == (
        config.FILTER_NO_DIVIDEND_DATA
    )
    assert surface.bar_skip("C", 110, 30, 100, 0, 0, 1.0, 9) == config.FILTER_TRADES
    assert surface.bar_skip("C", 110, 30, 100, 0, 0, 0.05, 10) == config.FILTER_VWAP
    assert surface.bar_skip("C", 140, 30, 100, 0, 0, 1.0, 10) == config.FILTER_STRIKE
    # r = q = 0, so the forward is the spot. 110 is OTM for a call and ITM for a put.
    assert surface.bar_skip("C", 90, 30, 100, 0, 0, 1.0, 10) == config.FILTER_OTM
    assert surface.bar_skip("P", 110, 30, 100, 0, 0, 1.0, 10) == config.FILTER_OTM
    assert surface.bar_skip("C", 110, 30, 100, 0, 0, 1.0, 10) is None
    assert surface.bar_skip("P", 90, 30, 100, 0, 0, 1.0, 10) is None


def test_otm_puts_are_below_the_forward_and_calls_above() -> None:
    assert surface.is_otm("P", 99.0, 100.0)
    assert not surface.is_otm("P", 100.0, 100.0)
    assert not surface.is_otm("P", 101.0, 100.0)
    assert surface.is_otm("C", 101.0, 100.0)
    assert not surface.is_otm("C", 100.0, 100.0)
    assert not surface.is_otm("C", 99.0, 100.0)
    with pytest.raises(ValueError):
        surface.is_otm("X", 100.0, 100.0)


def test_fit_smile_recovers_the_quadratic() -> None:
    ks = [-0.2, -0.1, 0.0, 0.1, 0.2]
    coeff = (0.30, -0.10, 0.30)
    ivs = [coeff[0] + coeff[1] * k + coeff[2] * k * k for k in ks]
    weights = [1.0, 5.0, 2.0, 4.0, 3.0]
    assert surface.fit_smile(ks, ivs, weights) == pytest.approx(coeff, abs=1e-10)


def test_smile_keeps_two_strikes_on_each_side() -> None:
    t_years = 30 / config.YEAR_DAYS
    width = 0.20 * math.sqrt(t_years)
    inside = [-1.2 * width, -0.4 * width, 0.4 * width, 1.2 * width]
    kept = surface.fit_points(_flat(inside), t_years)
    assert kept["status"] is None
    assert kept["n_left"] == 2
    assert kept["n_right"] == 2
    assert kept["a"] == pytest.approx(0.20)
    assert kept["dispersion"] == pytest.approx(0.0, abs=1e-12)
    # A wing past |z| = 1.5 does not count, and a zero-volume strike still does.
    far = surface.fit_points(_flat(inside + [-2.0 * width]), t_years)
    assert far["n_left"] == 2
    assert far["status"] is None
    points = _flat([-1.2 * width, 0.4 * width, 1.2 * width])
    points.append({"k": -0.4 * width, "iv": 0.20, "volume": 0.0})
    counted = surface.fit_points(points, t_years)
    assert counted["n_left"] == 2
    assert counted["n_right"] == 2
    assert counted["status"] is None


def test_one_sided_or_short_smile_is_too_few_points() -> None:
    t_years = 30 / config.YEAR_DAYS
    width = 0.20 * math.sqrt(t_years)
    short = surface.fit_points(_flat([-0.4 * width, 0.4 * width, 1.2 * width]), t_years)
    assert short["status"] == config.STATUS_TOO_FEW_POINTS
    assert short["n_left"] == 1
    assert short["n_right"] == 2
    assert short["a"] == pytest.approx(0.20)
    two = surface.fit_points(_flat([-0.4 * width, 0.4 * width]), t_years)
    assert two["status"] == config.STATUS_TOO_FEW_POINTS
    assert two["a"] is None
    assert two["n_points"] == 2
    # Just outside ±1.5 leaves one strike on each side.
    wing = [-1.51 * width, -0.5 * width, 0.5 * width, 1.51 * width]
    outside = surface.fit_points(_flat(wing), t_years)
    assert outside["n_left"] == 1
    assert outside["n_right"] == 1
    assert outside["status"] == config.STATUS_TOO_FEW_POINTS
    empty = surface.fit_points(_flat(wing, volume=0.0), t_years)
    assert empty["status"] == config.STATUS_TOO_FEW_POINTS
    assert empty["a"] is None
    assert empty["n_points"] == 4


def test_non_positive_atm_vol_is_a_bad_fit() -> None:
    t_years = 30 / config.YEAR_DAYS
    width = 0.20 * math.sqrt(t_years)
    ks = [-1.2 * width, -0.4 * width, 0.4 * width, 1.2 * width]
    fitted = surface.fit_points(_flat(ks, sigma=-0.10), t_years)
    assert fitted["status"] == config.STATUS_BAD_FIT
    assert fitted["a"] == pytest.approx(-0.10)
    assert fitted["n_left"] is None
    assert fitted["n_right"] is None


def test_outside_fit_and_missing_bracket_are_null() -> None:
    wide = [_fit(20, 0.30), _fit(40, 0.30)]
    missing_60 = surface.features_for_day(wide)
    assert missing_60["atm30"] == pytest.approx(0.30, abs=1e-12)
    assert missing_60["skew30"] == pytest.approx(0.0, abs=1e-12)
    assert missing_60["atm60"] is None
    assert missing_60["term"] is None
    assert missing_60["status"] == config.STATUS_NO_BRACKET
    empty = surface.features_for_day([_fit(10, 0.30)])
    assert empty["atm30"] is None
    assert empty["skew30"] is None
    assert empty["atm60"] is None
    assert empty["term"] is None
    assert empty["status"] == config.STATUS_NO_BRACKET
    narrow = [
        _fit(20, 0.30, k_min=-0.01, k_max=0.01),
        _fit(40, 0.30, k_min=-0.01, k_max=0.01),
        _fit(90, 0.30, k_min=-0.01, k_max=0.01),
    ]
    outside = surface.features_for_day(narrow)
    assert outside["atm30"] == pytest.approx(0.30, abs=1e-12)
    assert outside["atm60"] == pytest.approx(0.30, abs=1e-12)
    assert outside["skew30"] is None
    assert outside["term"] == pytest.approx(0.0, abs=1e-12)
    assert outside["status"] == config.STATUS_OUTSIDE_FIT
    # The 60-day bracket is missing and the wings are outside, so no_bracket wins.
    mixed = surface.features_for_day(narrow[:2])
    assert mixed["atm30"] == pytest.approx(0.30, abs=1e-12)
    assert mixed["skew30"] is None
    assert mixed["atm60"] is None
    assert mixed["status"] == config.STATUS_NO_BRACKET
    one = _fit(30, 0.30, k_min=-0.01, k_max=0.01)
    assert surface.iv_at(one, 0.0) == pytest.approx(0.30)
    assert surface.iv_at(one, config.SKEW_Z) is None
    assert surface.iv_at(one, -config.SKEW_Z) is None


def test_total_variance_is_exact_on_a_straight_line() -> None:
    assert surface.interpolate_total_variance(0.0, 1.0, 4.0, 9.0, 2.0) == 5.0
    # One expiry: the target time is not used, and the other variance is ignored.
    assert surface.interpolate_total_variance(2.0, 4.0, 2.0, 99.0, 5.0) == 4.0
    c0, c1 = 0.004, 0.05
    fits = [_fit(days, _line_vol(days, c0, c1)) for days in (20, 50, 90)]
    found = surface.features_for_day(fits)
    assert found["atm30"] == pytest.approx(_line_vol(30, c0, c1), abs=1e-12)
    assert found["atm60"] == pytest.approx(_line_vol(60, c0, c1), abs=1e-12)
    assert found["skew30"] == pytest.approx(0.0, abs=1e-12)
    assert found["term"] == pytest.approx(found["atm60"] - found["atm30"], abs=1e-12)
    assert found["status"] is None


def test_target_on_an_expiry_uses_that_fit_alone() -> None:
    found = surface.features_for_day([_fit(10, 0.20), _fit(30, 0.40), _fit(60, 0.50)])
    assert found["atm30"] == pytest.approx(0.40, abs=1e-12)
    assert found["atm60"] == pytest.approx(0.50, abs=1e-12)
    assert found["term"] == pytest.approx(0.10, abs=1e-12)
    assert found["status"] is None


def test_dividend_window_runs_through_expiry() -> None:
    day = date(2024, 6, 10)
    expiry = date(2024, 7, 10)
    dates = [day, day + timedelta(days=5), expiry, expiry + timedelta(days=1)]
    assert not surface.dividend_in_window([day], day, expiry)
    assert surface.dividend_in_window([day + timedelta(days=5)], day, expiry)
    assert surface.dividend_in_window([expiry], day, expiry)
    assert not surface.dividend_in_window([expiry + timedelta(days=1)], day, expiry)
    assert not surface.dividend_in_window(dates[3:], day, expiry)


def test_eligible_needs_36_of_the_previous_60(coverage) -> None:
    pre = date(2023, 12, 1)
    days = [config.OPTION_START + timedelta(days=i) for i in range(80)]
    coverage.executemany(
        "INSERT INTO session (date) VALUES (?)",
        [(pre,)] + [(day,) for day in days],
    )
    # n is the option-window session number, starting at 1. Today is not counted.
    for day in days[20:56]:
        _flag(coverage, "AAA", day, True)
    _flag(coverage, "AAA", days[56], False)
    _flag(coverage, "AAA", pre, True)
    _partial(coverage, "AAA", days[0])
    for day in days:
        _flag(coverage, "SPY", day, True)
    surface.build_coverage(coverage)
    found = _coverage(coverage)
    assert ("AAA", pre) not in found
    assert found[("AAA", days[0])] == (False, 0, False)
    assert found[("AAA", days[55])] == (True, 35, False)
    assert found[("AAA", days[56])] == (False, 36, True)
    assert found[("SPY", days[59])] == (True, 59, True)
    assert found[("SPY", days[60])][1:] == (60, True)
    assert found[("SPY", days[79])][1:] == (60, True)


def test_build_prices_fits_and_covers_a_chain() -> None:
    day = date(2024, 6, 10)
    spot, sigma, q = 100.0, 0.25, 0.0
    rate = config.RATE_FACTOR * math.log(1 + 5.0 / config.RATE_DIVISOR)
    later = config.RATE_FACTOR * math.log(1 + 9.0 / config.RATE_DIVISOR)
    con = _research()
    _market(con, day, spot, q)
    _priced_chain(con, day, spot, rate, q, sigma)
    _rejected(con, day, spot, rate, q)
    next_month = date(2024, 7, 1)
    con.execute(
        "INSERT INTO session (date) VALUES (?), (?)",
        [day, next_month],
    )
    con.execute(
        """
        INSERT INTO surface_feature (underlying, date, atm30, skew30, term, atm60)
        VALUES ('ZZZ', ?, 0.2, 0.01, 0.01, 0.21)
        """,
        [next_month],
    )
    first = surface.run(con, day, day)
    assert first == {
        "option_iv": 11,
        "smile_fit": 4,
        "surface_feature": 1,
        "surface_month": 1,
    }
    assert surface.run(con, day, day) == first
    _assert_ivs(con, rate, later, sigma)
    _assert_fits(con, sigma)
    _assert_features(con, day, sigma)
    _assert_month_drops(con)
    con.close()


def test_no_tiingo_rows_leave_bars_unpriced() -> None:
    day = date(2024, 6, 10)
    spot, sigma = 100.0, 0.25
    rate = config.RATE_FACTOR * math.log(1 + 5.0 / config.RATE_DIVISOR)
    con = _research_views()
    _session_and_spot(con, day, spot)
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES (?, ?)",
        [date(2024, 6, 1), 5.0],
    )
    _priced_chain(con, day, spot, rate, 0.0, sigma)
    q = con.execute(
        "SELECT q FROM dividend_yield WHERE ticker = 'AAA' AND date = ?",
        [day],
    ).fetchone()
    assert q == (None,)
    counts = surface.run(con, day, day)
    assert counts["option_iv"] == 0
    kept = con.execute(
        "SELECT COUNT(*) FROM option_bar AS bars "
        "JOIN option_contract AS contracts ON contracts.contract = bars.contract "
        "WHERE contracts.kept"
    ).fetchone()[0]
    drops = con.execute(
        "SELECT no_dividend_data FROM surface_month WHERE underlying = 'AAA'"
    ).fetchone()
    assert drops == (kept,)
    con.close()


def test_tiingo_rows_with_no_dividends_price_with_q_zero() -> None:
    day = date(2024, 6, 10)
    spot, sigma = 100.0, 0.25
    rate = config.RATE_FACTOR * math.log(1 + 5.0 / config.RATE_DIVISOR)
    con = _research_views()
    _session_and_spot(con, day, spot)
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES (?, ?)",
        [date(2024, 6, 1), 5.0],
    )
    con.execute(
        "INSERT INTO tiingo_daily (ticker, date, div_cash, split_factor) "
        "VALUES ('AAA', ?, 0, 1)",
        [day],
    )
    _priced_chain(con, day, spot, rate, 0.0, sigma)
    q = con.execute(
        "SELECT q FROM dividend_yield WHERE ticker = 'AAA' AND date = ?",
        [day],
    ).fetchone()
    assert q == (0.0,)
    counts = surface.run(con, day, day)
    assert counts["option_iv"] == 11
    stored = con.execute("SELECT DISTINCT q FROM option_iv").fetchall()
    assert stored == [(0.0,)]
    con.close()


def test_one_day_run_rebuilds_the_whole_month() -> None:
    early = date(2024, 6, 3)
    late = date(2024, 6, 10)
    assert surface.whole_month_window(late, late) == (
        date(2024, 6, 1),
        date(2024, 6, 30),
    )
    assert surface.whole_month_window(config.OPTION_START, config.OPTION_END) == (
        config.OPTION_START,
        config.OPTION_END,
    )
    con = _two_month_db(early, late)
    surface.run(con, date(2024, 6, 1), date(2024, 6, 30))
    before = _surface_rows(con)
    month = con.execute(
        """
        SELECT days, market, no_dividend_data, trades, vwap, strike, otm,
               dividend_in_window
        FROM surface_month
        WHERE underlying = 'AAA' AND month = '2024-06'
        """
    ).fetchone()
    dates = con.execute(
        "SELECT DISTINCT date FROM option_iv ORDER BY date"
    ).fetchall()
    assert dates == [(early,), (late,)]
    one_day = surface.run(con, late, late)
    assert _surface_rows(con) == before
    assert one_day["option_iv"] == len(before["option_iv"])
    after = con.execute(
        """
        SELECT days, market, no_dividend_data, trades, vwap, strike, otm,
               dividend_in_window
        FROM surface_month
        WHERE underlying = 'AAA' AND month = '2024-06'
        """
    ).fetchone()
    assert after == month
    con.close()


def test_two_month_window_matches_two_one_month_runs() -> None:
    june = date(2024, 6, 10)
    july = date(2024, 7, 10)
    together = _two_month_db(june, july)
    split = _two_month_db(june, july)
    both = surface.run(together, date(2024, 6, 1), date(2024, 7, 31))
    first = surface.run(split, date(2024, 6, 1), date(2024, 6, 30))
    second = surface.run(split, date(2024, 7, 1), date(2024, 7, 31))
    assert both["option_iv"] == first["option_iv"] + second["option_iv"]
    assert both["smile_fit"] == first["smile_fit"] + second["smile_fit"]
    assert both["surface_feature"] == first["surface_feature"] + second["surface_feature"]
    assert both["surface_month"] == first["surface_month"] + second["surface_month"]
    assert _surface_rows(together) == _surface_rows(split)
    rerun = surface.run(together, date(2024, 6, 1), date(2024, 7, 31))
    assert rerun == both
    assert _surface_rows(together) == _surface_rows(split)
    together.close()
    split.close()


def test_window_rejects_the_holdout() -> None:
    con = duckdb.connect(":memory:")
    with pytest.raises(RuntimeError, match="start is after end"):
        surface.run(con, date(2024, 6, 2), date(2024, 6, 1))
    with pytest.raises(RuntimeError, match="holdout"):
        surface.run(con, config.OPTION_START, config.HOLDOUT_START)
    con.close()


def _flat(ks, sigma=0.20, volume=10.0) -> list[dict]:
    return [{"k": k, "iv": sigma, "volume": volume} for k in ks]


def _fit(days, coeff_a, coeff_b=0.0, coeff_c=0.0, k_min=-1.0, k_max=1.0) -> dict:
    return {
        "days": days,
        "t_years": days / config.YEAR_DAYS,
        "a": coeff_a,
        "b": coeff_b,
        "c": coeff_c,
        "k_min": k_min,
        "k_max": k_max,
    }


def _line_vol(days: int, c0: float, c1: float) -> float:
    t_years = days / config.YEAR_DAYS
    return math.sqrt((c0 + c1 * t_years) / t_years)


@pytest.fixture
def coverage():
    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE session (date DATE PRIMARY KEY)")
    con.execute(
        """
        CREATE TABLE surface_feature (
            underlying VARCHAR, date DATE, atm30 DOUBLE, skew30 DOUBLE,
            term DOUBLE, atm60 DOUBLE, status VARCHAR,
            PRIMARY KEY (underlying, date)
        )
        """
    )
    con.execute(
        """
        CREATE TABLE coverage (
            underlying VARCHAR, date DATE, usable BOOLEAN,
            usable_count_60 INTEGER, eligible BOOLEAN,
            PRIMARY KEY (underlying, date)
        )
        """
    )
    try:
        yield con
    finally:
        con.close()


def _flag(con, ticker: str, day: date, usable: bool) -> None:
    if usable:
        values = (ticker, day, 0.20, 0.01, 0.015, 0.215, None)
    else:
        values = (ticker, day, None, None, None, None, config.STATUS_NO_BRACKET)
    con.execute(
        """
        INSERT INTO surface_feature (
            underlying, date, atm30, skew30, term, atm60, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        values,
    )


def _partial(con, ticker: str, day: date) -> None:
    con.execute(
        """
        INSERT INTO surface_feature (underlying, date, atm30, skew30, term, atm60)
        VALUES (?, ?, 0.20, 0.01, NULL, 0.20)
        """,
        [ticker, day],
    )


def _coverage(con) -> dict:
    rows = con.execute(
        """
        SELECT underlying, date, usable, usable_count_60, eligible
        FROM coverage
        """
    ).fetchall()
    return {(ticker, day): (usable, count, eligible) for ticker, day, usable, count, eligible in rows}


def _two_month_db(june: date, july: date):
    spot, sigma, q = 100.0, 0.25, 0.0
    rate = config.RATE_FACTOR * math.log(1 + 5.0 / config.RATE_DIVISOR)
    con = _research()
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES (?, ?)",
        [date(2024, 6, 1), 5.0],
    )
    for day in (june, july):
        con.execute("INSERT INTO session (date) VALUES (?)", [day])
        con.execute(
            """
            INSERT INTO alpaca_stock_bar (ticker, date, adjustment, vwap)
            VALUES ('AAA', ?, 'raw', ?)
            """,
            [day, spot],
        )
        con.execute(
            "INSERT INTO dividend_yield (ticker, date, q) VALUES ('AAA', ?, ?)",
            [day, q],
        )
        _priced_chain(con, day, spot, rate, q, sigma, prefix=day.isoformat())
    return con


def _surface_rows(con) -> dict:
    return {
        "option_iv": con.execute(
            "SELECT * FROM option_iv ORDER BY contract, date"
        ).fetchall(),
        "smile_fit": con.execute(
            "SELECT * FROM smile_fit ORDER BY underlying, date, expiry"
        ).fetchall(),
        "surface_feature": con.execute(
            "SELECT * FROM surface_feature ORDER BY underlying, date"
        ).fetchall(),
        "surface_month": con.execute(
            "SELECT * FROM surface_month ORDER BY underlying, month"
        ).fetchall(),
        "coverage": con.execute(
            "SELECT * FROM coverage ORDER BY underlying, date"
        ).fetchall(),
    }


def _research():
    con = duckdb.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    con.execute("CREATE TABLE dividend_yield (ticker VARCHAR, date DATE, q DOUBLE)")
    return con


def _research_views():
    con = duckdb.connect(":memory:")
    db.run_sql_file(con, config.RESEARCH_SCHEMA)
    script = config.VIEWS_SQL.read_text(encoding="utf-8")
    script = script.replace("__YEAR_DAYS__", str(config.YEAR_DAYS))
    script = script.replace("__OPTION_START__", config.OPTION_START.isoformat())
    script = script.replace("__OPTION_END__", config.OPTION_END.isoformat())
    con.execute(script)
    return con


def _session_and_spot(con, day: date, spot: float) -> None:
    con.execute("INSERT INTO session (date) VALUES (?)", [day])
    con.execute(
        """
        INSERT INTO alpaca_stock_bar (ticker, date, adjustment, vwap)
        VALUES ('AAA', ?, 'raw', ?)
        """,
        [day, spot],
    )


def _market(con, day: date, spot: float, q: float) -> None:
    con.execute(
        """
        INSERT INTO alpaca_stock_bar (ticker, date, adjustment, vwap)
        VALUES ('AAA', ?, 'raw', ?)
        """,
        [day, spot],
    )
    con.execute(
        "INSERT INTO dividend_yield (ticker, date, q) VALUES ('AAA', ?, ?)",
        [day, q],
    )
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES (?, ?), (?, ?)",
        [date(2024, 6, 1), 5.0, day + timedelta(days=1), 9.0],
    )
    con.executemany(
        "INSERT INTO tiingo_daily (ticker, date, div_cash) VALUES (?, ?, ?)",
        [
            ("AAA", day, 1.0),
            ("AAA", day + timedelta(days=7), 0.0),
            ("AAA", day + timedelta(days=10), 0.4),
        ],
    )


def _priced_chain(con, day, spot, rate, q, sigma, prefix="") -> None:
    for days in (30, 60):
        expiry = day + timedelta(days=days)
        t_years = days / config.YEAR_DAYS
        forward = bs.forward(spot, t_years, rate, q)
        for index, moneyness in enumerate((-0.09, -0.04, 0.04, 0.09)):
            kind = "P" if moneyness < 0 else "C"
            strike = forward * math.exp(moneyness)
            price = bs.bs_price(spot, strike, t_years, rate, q, sigma, kind)
            name = f"{prefix}m{days}-{index}"
            _bar(con, name, expiry, kind, strike, True, day, price, 20, 12.0)
    _one(con, day, spot, rate, q, sigma, 7, f"{prefix}d7")
    _one(con, day, spot, rate, q, sigma, 10, f"{prefix}d10")
    expiry = day + timedelta(days=30)
    t_years = 30 / config.YEAR_DAYS
    forward = bs.forward(spot, t_years, rate, q)
    strike = forward * math.exp(0.07)
    _bar(con, f"{prefix}nosol", expiry, "C", strike, True, day, 1000.0, 20, 12.0)


def _one(con, day, spot, rate, q, sigma, days, name) -> None:
    expiry = day + timedelta(days=days)
    t_years = days / config.YEAR_DAYS
    forward = bs.forward(spot, t_years, rate, q)
    strike = forward * math.exp(0.05)
    price = bs.bs_price(spot, strike, t_years, rate, q, sigma, "C")
    _bar(con, name, expiry, "C", strike, True, day, price, 20, 12.0)


def _rejected(con, day, spot, rate, q) -> None:
    expiry = day + timedelta(days=30)
    t_years = 30 / config.YEAR_DAYS
    forward = bs.forward(spot, t_years, rate, q)
    _bar(con, "itm-call", expiry, "C", 90.0, True, day, 1.0, 20, 12.0)
    _bar(con, "itm-put", expiry, "P", 110.0, True, day, 1.0, 20, 12.0)
    strike = forward * math.exp(0.05)
    _bar(con, "low-trades", expiry, "C", strike, True, day, 1.0, 9, 12.0)
    strike = forward * math.exp(0.06)
    _bar(con, "low-vwap", expiry, "C", strike, True, day, 0.09, 20, 12.0)
    _bar(con, "high-strike", expiry, "C", spot * 1.30, True, day, 1.0, 20, 12.0)
    _bar(con, "low-strike", expiry, "P", spot * 0.74, True, day, 1.0, 20, 12.0)
    _bar(con, "dropped", expiry, "C", strike, False, day, 1.0, 20, 12.0)
    _bar(con, "d6", day + timedelta(days=6), "C", strike, True, day, 1.0, 20, 12.0)
    _bar(con, "d121", day + timedelta(days=121), "C", strike, True, day, 1.0, 20, 12.0)


def _bar(con, name, expiry, kind, strike, kept, day, price, trades, volume) -> None:
    con.execute(
        """
        INSERT INTO option_contract (contract, underlying, expiry, type, strike, kept)
        VALUES (?, 'AAA', ?, ?, ?, ?)
        """,
        [name, expiry, kind, strike, kept],
    )
    con.execute(
        """
        INSERT INTO option_bar (contract, date, vwap, volume, trades)
        VALUES (?, ?, ?, ?, ?)
        """,
        [name, day, price, volume, trades],
    )


def _assert_ivs(con, rate, later, sigma) -> None:
    rows = {
        name: (days, stored_r, q, iv, status)
        for name, days, stored_r, q, iv, status in con.execute(
            "SELECT contract, days, r, q, iv, status FROM option_iv"
        ).fetchall()
    }
    kept = {f"m{days}-{index}" for days in (30, 60) for index in range(4)}
    assert set(rows) == kept | {"nosol", "d7", "d10"}
    for name, (days, stored_r, q, iv, status) in rows.items():
        assert stored_r == pytest.approx(rate)
        assert stored_r != pytest.approx(later)
        assert q == 0.0
        if name == "nosol":
            assert (iv, status, days) == (None, config.STATUS_NO_SOLUTION, 30)
        else:
            assert iv == pytest.approx(sigma, abs=1e-6)
            assert status is None
    assert (rows["d7"][0], rows["d10"][0], rows["m30-0"][0], rows["m60-0"][0]) == (7, 10, 30, 60)


def _assert_fits(con, sigma) -> None:
    fits = {
        days: (n_points, n_left, n_right, status, dividend, coeff_a, dispersion)
        for days, n_points, n_left, n_right, status, dividend, coeff_a, dispersion in con.execute(
            """
            SELECT days, n_points, n_left, n_right, status, dividend_in_window, a, dispersion
            FROM smile_fit
            """
        ).fetchall()
    }
    assert fits[7][:5] == (1, None, None, config.STATUS_TOO_FEW_POINTS, False)
    assert fits[10][:5] == (1, None, None, config.STATUS_TOO_FEW_POINTS, True)
    for days in (30, 60):
        n_points, n_left, n_right, status, dividend, coeff_a, dispersion = fits[days]
        assert (n_points, n_left, n_right, status, dividend) == (4, 2, 2, None, True)
        assert coeff_a == pytest.approx(sigma, abs=1e-6)
        assert dispersion == pytest.approx(0.0, abs=1e-8)


def _assert_features(con, day, sigma) -> None:
    feature = con.execute(
        """
        SELECT atm30, skew30, term, atm60, status
        FROM surface_feature
        WHERE underlying = 'AAA' AND date = ?
        """,
        [day],
    ).fetchone()
    assert feature[0] == pytest.approx(sigma, abs=1e-6)
    assert feature[1] == pytest.approx(0.0, abs=1e-6)
    assert feature[2] == pytest.approx(0.0, abs=1e-6)
    assert feature[3] == pytest.approx(sigma, abs=1e-6)
    assert feature[4] is None
    covered = {
        ticker: (usable, count, eligible)
        for ticker, usable, count, eligible in con.execute(
            "SELECT underlying, usable, usable_count_60, eligible FROM coverage"
        ).fetchall()
    }
    assert covered == {"AAA": (True, 0, False), "ZZZ": (True, 0, False)}


def _assert_month_drops(con) -> None:
    row = con.execute(
        """
        SELECT days, market, no_dividend_data, trades, vwap, strike, otm,
               dividend_in_window
        FROM surface_month
        WHERE underlying = 'AAA' AND month = '2024-06'
        """
    ).fetchone()
    # Hand count of _rejected: d6 and d121; low-trades; low-vwap;
    # high-strike and low-strike; itm-call and itm-put. dropped is not kept.
    assert row == (2, 0, 0, 1, 1, 2, 2, 3)
