"""Tests for pull module."""

from __future__ import annotations

import os
import threading
import time
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.pull import (
    PolygonRateLimiter,
    backfill_window_start,
    contracts_for_history,
    dte_bounds,
    collapse_legacy_empty_days,
    ensure_contract_coverage,
    fetch_ndx_members,
    fred_pull_start,
    list_contracts_for_backfill,
    listing_expiry_floor,
    option_gap_range,
    quote_changed,
    record_checked_range,
    refresh_stock_history,
    sealed_range_end,
    stock_rows_from_download,
    same_day_agg_retry_end,
    store_market_quotes,
    underlying_needs_fetch,
    vix_pull_start,
    window_closes,
    xnys_sessions,
)


def test_rate_limiter_enforces_window():
    limiter = PolygonRateLimiter(max_calls=2, window=1.0)
    t0 = time.monotonic()
    limiter.wait()
    limiter.wait()
    limiter.wait()
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.9


def test_rate_limiter_lets_a_burst_proceed_together():
    limiter = PolygonRateLimiter(max_calls=2, window=5.0)
    barrier = threading.Barrier(2)
    errors = []

    def go():
        try:
            limiter.wait()
            barrier.wait(timeout=1)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=go) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []


def test_rate_limiter_threads_respect_window():
    limiter = PolygonRateLimiter(max_calls=2, window=0.4)
    starts = []
    lock = threading.Lock()

    def go():
        limiter.wait()
        with lock:
            starts.append(time.monotonic())

    threads = [threading.Thread(target=go) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    starts.sort()
    assert len(starts) == 4
    assert len([stamp for stamp in starts if stamp - starts[0] < 0.2]) <= 2
    assert starts[2] - starts[0] >= 0.3


def test_fetch_ndx_members_uses_cache(tmp_path, monkeypatch):
    import settings

    cache = tmp_path / "ndx_members.json"
    cache.write_text('["AAPL", "MSFT"]')
    monkeypatch.setattr(settings, "NDX_CACHE_PATH", cache)
    monkeypatch.setattr(settings, "NDX_CACHE_DAYS", 7)
    members = fetch_ndx_members()
    assert "AAPL" in members
    assert "MSFT" in members


def test_redact_secrets():
    from src.pull import _redact_secrets

    with patch.dict(os.environ, {"POLYGON_API_KEY": "secret_key_abc123"}):
        url = "https://api.polygon.io/v3/foo?limit=5&apiKey=secret_key_abc123"
        assert "secret_key_abc123" not in _redact_secrets(url)
        assert "apiKey=[REDACTED]" in _redact_secrets(url)


def test_polygon_get_logs_and_returns(mock_requests):
    from src.pull import polygon_get

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.ok = True
    mock_requests.return_value = mock_resp

    mock_con = MagicMock()
    with patch("src.pull.settings.POLYGON_API_KEY", "test_key"):
        r = polygon_get(
            "https://api.polygon.io/v3/reference/options/contracts",
            {"limit": 1},
            log_con=mock_con,
        )
    assert r.status_code == 200
    mock_con.execute.assert_called_once()


def _progress(con) -> None:
    con.execute(
        """
        CREATE TABLE backfill_progress (
            ticker VARCHAR,
            contract_ticker VARCHAR,
            last_date DATE,
            checked_from DATE,
            checked_to DATE,
            first_bar_date DATE,
            PRIMARY KEY (ticker, contract_ticker)
        )
        """
    )


def _options_con(rows: list[tuple[str, str]] | None = None):
    import duckdb

    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE options_daily (date DATE, ticker VARCHAR)")
    con.execute(
        "CREATE TABLE options_empty_days (ticker VARCHAR, date DATE, PRIMARY KEY (ticker, date))"
    )
    if rows:
        con.executemany("INSERT INTO options_daily VALUES (?, ?)", rows)
    return con


def _underlying_con(rows: list[tuple] | None = None):
    import duckdb

    con = duckdb.connect(":memory:")
    con.execute(
        """
        CREATE TABLE options_daily (
            date DATE, ticker VARCHAR, underlying VARCHAR, expiry DATE
        )
        """
    )
    con.execute(
        "CREATE TABLE options_empty_days (ticker VARCHAR, date DATE, PRIMARY KEY (ticker, date))"
    )
    if rows:
        con.executemany(
            "INSERT INTO options_daily VALUES (?, ?, ?, ?)",
            rows,
        )
    return con


def test_backfill_window_start_is_inside_the_free_tier():
    assert backfill_window_start(date(2026, 11, 6)) == date(2024, 11, 13)
    assert backfill_window_start(date(2024, 9, 20)) == date(2024, 9, 15)
    assert backfill_window_start(date(2028, 2, 29)) == date(2026, 3, 7)


def test_option_gap_range_empty_is_the_dte_window():
    con = _options_con()
    end = date(2026, 11, 6)
    gap = option_gap_range(con, "O:AAPL261120C00335000", end)
    assert gap == dte_bounds(date(2026, 11, 20), backfill_window_start(end), end)


def test_option_gap_range_one_bar_does_not_cover_earlier_dte_days():
    ct = "O:AAPL261120C00335000"
    con = _options_con([("2026-11-06", ct)])
    gap = option_gap_range(con, ct, date(2026, 11, 6))
    assert gap is not None
    assert gap[0] < date(2026, 11, 6)
    assert gap[1] == date(2026, 11, 5)


def test_option_gap_range_stops_fourteen_days_before_expiry():
    con = _options_con([("2026-09-01", "O:AAPL261015C00335000")])
    gap = option_gap_range(
        con,
        "O:AAPL261015C00335000",
        date(2026, 11, 6),
        expiry="2026-10-15",
    )
    assert gap is not None
    assert gap[1] == date(2026, 10, 1)


def test_recent_sessions_stay_open_without_a_bar():
    ct = "O:AAPL261120C00335000"
    end = date(2026, 11, 6)
    con = _options_con()
    span = dte_bounds(date(2026, 11, 20), backfill_window_start(end), end)
    assert span is not None
    _progress(con)
    record_checked_range(con, "AAPL", ct, span[0], span[1], set())
    assert option_gap_range(con, ct, end) == (date(2026, 11, 5), date(2026, 11, 6))


def test_recent_sessions_are_done_when_the_bars_exist():
    ct = "O:AAPL261120C00335000"
    end = date(2026, 11, 6)
    con = _options_con([(day.isoformat(), ct) for day in (date(2026, 11, 5), end)])
    span = dte_bounds(date(2026, 11, 20), backfill_window_start(end), end)
    assert span is not None
    _progress(con)
    record_checked_range(con, "AAPL", ct, span[0], span[1], {date(2026, 11, 5), end})
    assert option_gap_range(con, ct, end) is None


def test_record_checked_range_then_skip():
    ct = "O:AAPL261120C00335000"
    end = date(2026, 11, 6)
    con = _options_con([("2026-11-04", ct)])
    span = dte_bounds(date(2026, 11, 20), backfill_window_start(end), end)
    assert span is not None
    _progress(con)
    con.execute(
        "INSERT INTO options_empty_days VALUES (?, ?)",
        [ct, span[0]],
    )
    record_checked_range(
        con, "AAPL", ct, span[0], span[1], {date(2026, 11, 4)}, as_of=end
    )
    assert option_gap_range(con, ct, end) == (date(2026, 11, 5), date(2026, 11, 6))
    assert con.execute("SELECT COUNT(*) FROM options_empty_days").fetchone()[0] == 0
    row = con.execute(
        """
        SELECT checked_from, checked_to, first_bar_date
        FROM backfill_progress
        WHERE contract_ticker = ?
        """,
        [ct],
    ).fetchone()
    assert row[0] == span[0]
    assert row[1] == date(2026, 11, 4)
    assert row[2] == date(2026, 11, 4)


def test_record_checked_range_keeps_the_earlier_first_bar():
    ct = "O:AAPL261120C00335000"
    con = _options_con()
    _progress(con)
    record_checked_range(
        con, "AAPL", ct, date(2026, 11, 5), date(2026, 11, 6), {date(2026, 11, 6)}
    )
    record_checked_range(
        con, "AAPL", ct, date(2026, 11, 4), date(2026, 11, 5), {date(2026, 11, 4)}
    )
    row = con.execute(
        "SELECT checked_from, checked_to, first_bar_date FROM backfill_progress"
    ).fetchone()
    assert row[0] == date(2026, 11, 4)
    assert row[1] == date(2026, 11, 6)
    assert row[2] == date(2026, 11, 4)


def test_legacy_empty_days_cover_the_dte_window():
    ct = "O:AAPL261120C00335000"
    end = date(2026, 11, 6)
    con = _options_con()
    span = dte_bounds(date(2026, 11, 20), backfill_window_start(end), end)
    assert span is not None
    days = xnys_sessions(span[0], span[1])
    con.executemany("INSERT INTO options_empty_days VALUES (?, ?)", [(ct, day) for day in days])
    assert option_gap_range(con, ct, end) == (date(2026, 11, 5), date(2026, 11, 6))


def test_ensure_contract_coverage_collapses_a_continuous_span():
    import duckdb

    con = duckdb.connect(":memory:")
    con.execute(
        """
        CREATE TABLE options_daily (
            date DATE, ticker VARCHAR, underlying VARCHAR
        )
        """
    )
    con.execute("CREATE TABLE options_empty_days (ticker VARCHAR, date DATE)")
    con.execute(
        """
        CREATE TABLE backfill_progress (
            ticker VARCHAR,
            contract_ticker VARCHAR,
            last_date DATE,
            checked_from DATE,
            checked_to DATE,
            first_bar_date DATE,
            PRIMARY KEY (ticker, contract_ticker)
        )
        """
    )
    continuous = "O:AAPL261120C00335000"
    hole = "O:AAPL261218C00335000"
    con.execute(
        "INSERT INTO options_daily VALUES (?, ?, ?)",
        [date(2026, 11, 6), continuous, "AAPL"],
    )
    con.execute(
        "INSERT INTO options_empty_days VALUES (?, ?)",
        [continuous, date(2026, 11, 5)],
    )
    con.execute(
        "INSERT INTO options_daily VALUES (?, ?, ?)",
        [date(2026, 11, 4), hole, "AAPL"],
    )
    con.execute("INSERT INTO options_empty_days VALUES (?, ?)", [hole, date(2026, 11, 6)])
    ensure_contract_coverage(con)
    assert con.execute("SELECT COUNT(*) FROM options_empty_days").fetchone()[0] == 2
    collapse_legacy_empty_days(con)
    row = con.execute(
        """
        SELECT checked_from, checked_to, first_bar_date
        FROM backfill_progress
        WHERE contract_ticker = ?
        """,
        [continuous],
    ).fetchone()
    assert row == (date(2026, 11, 5), date(2026, 11, 6), date(2026, 11, 6))
    left = con.execute("SELECT ticker, date FROM options_empty_days").fetchall()
    assert left == [(hole, date(2026, 11, 6))]
    collapse_legacy_empty_days(con)
    assert con.execute("SELECT COUNT(*) FROM options_empty_days").fetchone()[0] == 1


def test_underlying_needs_fetch_false_when_caught_up():
    ct = "O:AAPL261120C00335000"
    end = date(2026, 11, 6)
    con = _underlying_con(
        [
            (date(2026, 11, 5), ct, "AAPL", date(2026, 11, 20)),
            (end, ct, "AAPL", date(2026, 11, 20)),
        ]
    )
    span = dte_bounds(date(2026, 11, 20), backfill_window_start(end), end)
    assert span is not None
    _progress(con)
    record_checked_range(con, "AAPL", ct, span[0], span[1], {date(2026, 11, 5), end})
    assert underlying_needs_fetch(con, "AAPL", end) is False


def test_underlying_needs_fetch_true_when_every_contract_has_expired():
    ct = "O:AAPL260918C00335000"
    end = date(2026, 11, 6)
    con = _underlying_con([(date(2026, 9, 1), ct, "AAPL", date(2026, 9, 18))])
    span = dte_bounds(date(2026, 9, 18), backfill_window_start(end), end)
    assert span is not None
    _progress(con)
    record_checked_range(con, "AAPL", ct, span[0], span[1], {date(2026, 9, 1)})
    assert underlying_needs_fetch(con, "AAPL", end) is True


def test_underlying_needs_fetch_true_on_interior_hole():
    ct = "O:AAPL261120C00335000"
    con = _underlying_con(
        [
            (date(2026, 11, 4), ct, "AAPL", date(2026, 11, 20)),
            (date(2026, 11, 6), ct, "AAPL", date(2026, 11, 20)),
        ]
    )
    assert underlying_needs_fetch(con, "AAPL", date(2026, 11, 6)) is True


def test_underlying_needs_fetch_true_when_no_rows():
    con = _underlying_con()
    assert underlying_needs_fetch(con, "AAPL", date(2026, 11, 6)) is True


def test_same_day_agg_retry_end_on_session():
    today = date(2026, 11, 6)  # Friday
    prev = same_day_agg_retry_end(today, today=today)
    assert prev == date(2026, 11, 5)


def test_same_day_agg_retry_end_not_today():
    assert same_day_agg_retry_end(date(2026, 11, 6), today=date(2026, 11, 7)) is None


def _market_con():
    import duckdb

    con = duckdb.connect(":memory:")
    con.execute(
        """
        CREATE TABLE market_daily (
            date DATE PRIMARY KEY,
            vix DOUBLE,
            vix3m DOUBLE,
            hy_oas DOUBLE,
            t_bill_3m DOUBLE,
            dspx DOUBLE,
            cor1m DOUBLE
        )
        """
    )
    return con


def test_store_market_quotes_keeps_nulls_from_clearing_values():
    con = _market_con()
    day = date(2026, 11, 6)
    con.execute(
        "INSERT INTO market_daily VALUES (?, ?, ?, ?, ?, ?, ?)",
        [day, 10.0, 11.0, 4.0, 0.05, 18.0, 12.0],
    )
    store_market_quotes(
        con,
        [{"date": day, "vix": 12.0, "vix3m": None, "hy_oas": None, "t_bill_3m": 0.06}],
    )
    row = con.execute(
        "SELECT vix, vix3m, hy_oas, t_bill_3m, dspx, cor1m FROM market_daily WHERE date = ?",
        [day],
    ).fetchone()
    assert row == (12.0, 11.0, 4.0, 0.06, 18.0, 12.0)


def test_fred_pull_start_refetches_a_recent_null_only():
    con = _market_con()
    sessions = [date(2026, 10, 1) + timedelta(days=i) for i in range(15)]
    end = sessions[-1]
    full_start = date(2024, 9, 15)
    for d in sessions:
        con.execute(
            "INSERT INTO market_daily (date, vix, hy_oas, t_bill_3m) VALUES (?, ?, ?, ?)",
            [d, 15.0, 4.0, 0.04],
        )
    assert fred_pull_start(con, end, full_start, sessions) is None
    assert vix_pull_start(con, end, full_start) is None

    con.execute("UPDATE market_daily SET hy_oas = NULL WHERE date = ?", [sessions[0]])
    assert fred_pull_start(con, end, full_start, sessions) is None

    con.execute("DELETE FROM market_daily WHERE date = ?", [end])
    assert fred_pull_start(con, end, full_start, sessions) == end
    assert vix_pull_start(con, end, full_start) == end

    con.execute(
        "INSERT INTO market_daily (date, vix, hy_oas, t_bill_3m) VALUES (?, ?, ?, ?)",
        [end, 15.0, None, 0.04],
    )
    assert fred_pull_start(con, end, full_start, sessions) == end

    con.execute("UPDATE market_daily SET hy_oas = NULL WHERE date = ?", [sessions[-3]])
    assert fred_pull_start(con, end, full_start, sessions) == sessions[-3]

    empty = _market_con()
    assert fred_pull_start(empty, end, full_start, sessions) == full_start
    assert vix_pull_start(empty, end, full_start) == full_start


def test_quote_changed_uses_relative_tolerance():
    assert quote_changed(100.0, 100.02) is True
    assert quote_changed(100.0, 100.005) is False


def _stock_con():
    import duckdb

    con = duckdb.connect(":memory:")
    con.execute(
        """
        CREATE TABLE stock_daily (
            date DATE,
            ticker VARCHAR,
            open DOUBLE,
            high DOUBLE,
            low DOUBLE,
            close DOUBLE,
            volume DOUBLE,
            close_raw DOUBLE,
            PRIMARY KEY (date, ticker)
        )
        """
    )
    return con


def _insert_stock(con, day: date, close: float, raw: float | None = None) -> None:
    con.execute(
        "INSERT INTO stock_daily VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [day, "AAPL", close, close, close, close, 1.0, close if raw is None else raw],
    )


def _bar(day: date, close: float, ticker: str = "AAPL") -> dict:
    return {
        "date": day,
        "ticker": ticker,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 1.0,
    }


def test_refresh_stock_history_stores_only_the_new_tail_when_overlap_matches():
    con = _stock_con()
    stored_days = [date(2026, 11, d) for d in (2, 3, 4, 5, 6, 9)]
    for day in stored_days:
        _insert_stock(con, day, 100.0)
    calls = []

    def fetch(tickers, start, end):
        calls.append((list(tickers), start, end))
        rows = [_bar(day, 100.005) for day in stored_days if day >= date(2026, 11, 3)]
        rows.append(_bar(date(2026, 11, 10), 101.0))
        return pd.DataFrame(rows)

    refresh_stock_history(
        con,
        ["AAPL"],
        date(2024, 9, 15),
        date(2026, 11, 10),
        fetch=fetch,
    )
    assert calls == [(["AAPL"], "2026-11-03", "2026-11-10")]
    overlap = con.execute(
        "SELECT close FROM stock_daily WHERE date = ?", [date(2026, 11, 6)]
    ).fetchone()[0]
    added = con.execute(
        "SELECT close FROM stock_daily WHERE date = ?", [date(2026, 11, 10)]
    ).fetchone()[0]
    assert overlap == 100.0
    assert added == 101.0


def test_refresh_stock_history_repulls_when_adjusted_close_moves():
    con = _stock_con()
    stored_days = [date(2026, 11, d) for d in (2, 3, 4, 5, 6, 9)]
    for day in stored_days:
        _insert_stock(con, day, 100.0)
    calls = []
    replaced = [_bar(day, 50.0) for day in stored_days]
    replaced.append(_bar(date(2026, 11, 10), 50.0))

    def fetch(tickers, start, end):
        calls.append((list(tickers), start, end))
        if len(calls) == 1:
            moved = [_bar(day, 100.0) for day in stored_days if day >= date(2026, 11, 3)]
            moved[-1] = _bar(date(2026, 11, 9), 50.0)
            return pd.DataFrame(moved)
        return pd.DataFrame(replaced)

    refresh_stock_history(
        con,
        ["AAPL"],
        date(2024, 9, 15),
        date(2026, 11, 10),
        fetch=fetch,
    )
    assert calls[0] == (["AAPL"], "2026-11-03", "2026-11-10")
    assert calls[1] == (["AAPL"], "2024-09-15", "2026-11-10")
    close = con.execute(
        "SELECT close FROM stock_daily WHERE date = ?", [date(2026, 11, 9)]
    ).fetchone()[0]
    assert close == 50.0


def test_refresh_stock_history_repulls_when_raw_close_is_missing():
    con = _stock_con()
    _insert_stock(con, date(2026, 11, 6), 10.0, raw=float("nan"))
    con.execute("UPDATE stock_daily SET close_raw = NULL")
    calls = []

    def fetch(tickers, start, end):
        calls.append((list(tickers), start, end))
        row = _bar(date(2026, 11, 6), 10.0)
        row["close_raw"] = 150.0
        return pd.DataFrame([row])

    refresh_stock_history(con, ["AAPL"], date(2024, 9, 15), date(2026, 11, 10), fetch=fetch)
    assert calls == [(["AAPL"], "2024-09-15", "2026-11-10")]
    stored = con.execute("SELECT close, close_raw FROM stock_daily").fetchone()
    assert stored == (10.0, 150.0)


def test_window_closes_uses_the_raw_close():
    con = _stock_con()
    _insert_stock(con, date(2026, 11, 6), 10.0, raw=150.0)
    closes = window_closes(con, "AAPL", date(2026, 11, 1), date(2026, 11, 6))
    assert closes == {date(2026, 11, 6): 150.0}


def test_get_db_clears_a_split_adjusted_close_raw_once(tmp_path, monkeypatch):
    import settings
    import src.pull as pull

    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "db.duckdb")
    monkeypatch.setattr(pull, "_SCHEMA_APPLIED", False)
    con = pull.get_db()
    con.execute("DELETE FROM schema_note WHERE key = 'close_raw_undoes_splits'")
    con.execute(
        "INSERT INTO stock_daily (date, ticker, close, close_raw) VALUES (?, ?, ?, ?)",
        [date(2025, 6, 2), "ORLY", 90.0, 100.0],
    )
    monkeypatch.setattr(pull, "_SCHEMA_APPLIED", False)
    con = pull.get_db()
    assert con.execute("SELECT close_raw FROM stock_daily").fetchone()[0] is None
    con.execute("UPDATE stock_daily SET close_raw = 1500")
    monkeypatch.setattr(pull, "_SCHEMA_APPLIED", False)
    con = pull.get_db()
    assert con.execute("SELECT close_raw FROM stock_daily").fetchone()[0] == 1500.0


def test_chain_listing_keeps_the_earliest_completed_floor():
    import duckdb

    from src.pull import chain_listing_for, record_chain_listing

    con = duckdb.connect(":memory:")
    assert chain_listing_for(con, "AAPL") is None
    record_chain_listing(con, "AAPL", date(2025, 1, 5), date(2026, 12, 15))
    record_chain_listing(con, "AAPL", date(2026, 12, 1), date(2026, 12, 16))
    assert chain_listing_for(con, "AAPL") == (date(2025, 1, 5), date(2026, 12, 16))


def test_stock_rows_restore_the_pre_split_traded_close():
    index = pd.to_datetime(["2025-06-02", "2025-06-03"])
    frame = pd.DataFrame(
        {
            ("ORLY", "Open"): [100.0, 101.0],
            ("ORLY", "High"): [102.0, 103.0],
            ("ORLY", "Low"): [99.0, 100.0],
            ("ORLY", "Close"): [100.0, 101.0],
            ("ORLY", "Adj Close"): [90.0, 101.0],
            ("ORLY", "Volume"): [1.0, 1.0],
            ("ORLY", "Stock Splits"): [0.0, 15.0],
        },
        index=index,
    )
    rows = {row["date"]: row for row in stock_rows_from_download(frame, ["ORLY"])}
    assert rows[date(2025, 6, 2)]["close_raw"] == 1500.0
    assert rows[date(2025, 6, 3)]["close_raw"] == 101.0
    assert rows[date(2025, 6, 2)]["close"] == 90.0
    assert rows[date(2025, 6, 2)]["open"] == pytest.approx(90.0)


def test_stock_rows_keep_adjusted_close_and_raw_close():
    index = pd.to_datetime(["2026-11-06"])
    frame = pd.DataFrame(
        {
            ("ORLY", "Open"): [1500.0],
            ("ORLY", "High"): [1510.0],
            ("ORLY", "Low"): [1490.0],
            ("ORLY", "Close"): [1500.0],
            ("ORLY", "Adj Close"): [100.0],
            ("ORLY", "Volume"): [20.0],
        },
        index=index,
    )
    rows = stock_rows_from_download(frame, ["ORLY"])
    assert rows[0]["close_raw"] == 1500.0
    assert rows[0]["close"] == 100.0
    assert rows[0]["open"] == pytest.approx(100.0)


def test_listing_expiry_floor_stays_wide_until_a_full_chain_is_listed():
    from src.pull import ContractCoverage

    end = date(2026, 12, 15)
    wide = backfill_window_start(end) + timedelta(days=14)
    assert wide == date(2025, 1, 5)
    window = backfill_window_start(end)
    span = dte_bounds(date(2027, 1, 15), window, end)
    assert span is not None
    calendar = xnys_sessions(window, end)
    caught_up = ContractCoverage(
        expiry=date(2027, 1, 15),
        stored=set(calendar[-2:]),
        checked_from=span[0],
        checked_to=span[1],
    )
    missing_recent = ContractCoverage(
        expiry=date(2027, 1, 15),
        stored=set(calendar[-4:-2]),
        checked_from=span[0],
        checked_to=span[1],
    )
    assert listing_expiry_floor({"live": caught_up}, end, sessions=calendar) == wide
    assert listing_expiry_floor({"live": missing_recent}, end, sessions=calendar) == wide
    assert (
        listing_expiry_floor(
            {"live": missing_recent},
            end,
            sessions=calendar,
            listed_run_end=date(2026, 12, 1),
        )
        == date(2026, 12, 15)
    )
    assert (
        listing_expiry_floor(
            {"live": ContractCoverage(expiry=date(2026, 11, 1))},
            end,
            sessions=calendar,
            listed_run_end=date(2026, 12, 1),
        )
        == date(2026, 11, 1)
    )


def test_sealed_range_end_holds_the_last_two_sessions():
    end = date(2026, 11, 6)
    sessions = xnys_sessions(date(2026, 11, 2), end)
    assert sealed_range_end(date(2026, 9, 21), end, set(), end, sessions) == date(2026, 11, 4)
    assert (
        sealed_range_end(
            date(2026, 9, 21),
            end,
            {date(2026, 11, 5), end},
            end,
            sessions,
        )
        == end
    )
    assert sealed_range_end(end, end, set(), end, sessions) is None


def test_contracts_for_history_uses_each_days_close():
    strikes = [
        10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100, 105, 110, 120, 130, 140,
        150, 160, 170, 180, 190, 195, 200, 205, 210, 220, 230, 240, 250,
    ]
    contracts = [
        {
            "ticker": f"O:{strike}",
            "strike_price": float(strike),
            "expiration_date": "2026-12-18",
            "contract_type": "call",
        }
        for strike in strikes
    ]
    closes = {date(2026, 11, 2): 100.0, date(2026, 11, 6): 200.0}
    selected = {
        contract["ticker"]
        for contract in contracts_for_history(
            contracts, closes, date(2024, 11, 13), date(2026, 11, 6)
        )
    }
    assert "O:100" in selected
    assert "O:200" in selected
    assert "O:50" not in selected
    assert "O:250" not in selected


def test_list_contracts_follows_next_url_without_extra_params(monkeypatch):
    first = MagicMock()
    first.ok = True
    first.status_code = 200
    first.json.return_value = {
        "results": [
            {
                "ticker": "O:ONE",
                "strike_price": 100.0,
                "expiration_date": "2026-12-18",
                "contract_type": "call",
            }
        ],
        "next_url": "https://api.polygon.io/v3/reference/options/contracts?cursor=abc",
    }
    second = MagicMock()
    second.ok = True
    second.status_code = 200
    second.json.return_value = {
        "results": [
            {
                "ticker": "O:TWO",
                "strike_price": 105.0,
                "expiration_date": "2026-12-18",
                "contract_type": "call",
            }
        ],
        "next_url": None,
    }
    calls = []

    def fake(url, params=None, **kwargs):
        calls.append((url, params))
        return first if len(calls) == 1 else second

    monkeypatch.setattr("src.pull.polygon_get", fake)
    window_start = date(2024, 11, 13)
    window_end = date(2026, 11, 6)
    listed = list_contracts_for_backfill("AAPL", window_start, window_end, 100.0, 120.0)
    params = calls[0][1]
    assert params["expired"] == "true"
    assert params["strike_price.gte"] == 85.0
    assert params["strike_price.lte"] == 138.0
    assert params["expiration_date.gte"] == (window_start + timedelta(days=14)).isoformat()
    assert params["expiration_date.lte"] == (window_end + timedelta(days=60)).isoformat()
    assert params["sort"] == "expiration_date"
    assert params["order"] == "asc"
    assert "as_of" not in params
    assert calls[1] == (
        "https://api.polygon.io/v3/reference/options/contracts?cursor=abc",
        None,
    )
    assert listed.ok is True
    assert {row["ticker"] for row in listed.contracts} == {"O:ONE", "O:TWO"}


def test_list_contracts_can_raise_the_expiry_floor_and_stop_at_one_page(monkeypatch):
    first = MagicMock()
    first.ok = True
    first.status_code = 200
    first.json.return_value = {
        "results": [{"ticker": "O:ONE", "strike_price": 100.0, "expiration_date": "2026-12-18"}],
        "next_url": "https://api.polygon.io/v3/reference/options/contracts?cursor=abc",
    }
    calls = []

    def fake(url, params=None, **kwargs):
        calls.append((url, params))
        return first

    monkeypatch.setattr("src.pull.polygon_get", fake)
    floor = date(2026, 12, 1)
    listed = list_contracts_for_backfill(
        "AAPL",
        date(2024, 11, 13),
        date(2026, 11, 6),
        100.0,
        120.0,
        expiry_gte=floor,
        max_pages=1,
    )
    assert calls[0][1]["expiration_date.gte"] == floor.isoformat()
    assert calls[0][1]["expired"] == "true"
    assert len(calls) == 1
    assert [row["ticker"] for row in listed.contracts] == ["O:ONE"]


@pytest.fixture
def mock_requests():
    with patch("src.pull.requests.get") as m:
        yield m
