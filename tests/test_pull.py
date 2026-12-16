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
    fetch_ndx_members,
    fred_pull_start,
    list_contracts_for_backfill,
    option_gap_range,
    quote_changed,
    record_empty_sessions,
    refresh_stock_history,
    same_day_agg_retry_end,
    store_market_quotes,
    underlying_needs_fetch,
    vix_pull_start,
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


def test_option_gap_range_empty_is_full_window():
    con = _options_con()
    gap = option_gap_range(con, "O:AAPL261120C00335000", date(2026, 11, 6))
    assert gap == (date(2024, 9, 16), date(2026, 11, 6))


def test_option_gap_range_stale_last_bar_is_forward_only():
    con = _options_con([("2026-09-14", "O:AAPL261120C00335000")])
    gap = option_gap_range(con, "O:AAPL261120C00335000", date(2026, 11, 6))
    assert gap == (date(2026, 9, 15), date(2026, 11, 6))


def test_option_gap_range_caught_up_skips():
    con = _options_con([("2026-11-06", "O:AAPL261120C00335000")])
    assert option_gap_range(con, "O:AAPL261120C00335000", date(2026, 11, 6)) is None


def test_option_gap_range_caps_at_expiry():
    con = _options_con([("2026-10-01", "O:AAPL261120C00335000")])
    gap = option_gap_range(
        con,
        "O:AAPL261120C00335000",
        date(2026, 11, 6),
        expiry="2026-10-15",
    )
    assert gap == (date(2026, 10, 2), date(2026, 10, 14))


def test_option_gap_range_interior_hole():
    ct = "O:AAPL261120C00335000"
    con = _options_con([(d, ct) for d in ("2026-11-04", "2026-11-06")])
    assert option_gap_range(con, ct, date(2026, 11, 6)) == (date(2026, 11, 5), date(2026, 11, 5))


def test_option_gap_range_confirmed_empty_skips_hole():
    ct = "O:AAPL261120C00335000"
    con = _options_con([(d, ct) for d in ("2026-11-04", "2026-11-06")])
    con.execute("INSERT INTO options_empty_days VALUES (?, ?)", [ct, date(2026, 11, 5)])
    assert option_gap_range(con, ct, date(2026, 11, 6)) is None


def test_option_gap_range_forward_after_last_bar():
    ct = "O:AAPL261120C00335000"
    con = _options_con([("2026-11-04", ct)])
    assert option_gap_range(con, ct, date(2026, 11, 6)) == (date(2026, 11, 5), date(2026, 11, 6))


def test_record_empty_sessions_then_skip():
    ct = "O:AAPL261120C00335000"
    con = _options_con([("2026-11-04", ct)])
    record_empty_sessions(con, ct, date(2026, 11, 4), date(2026, 11, 6), {date(2026, 11, 4)})
    assert option_gap_range(con, ct, date(2026, 11, 6)) is None


def test_underlying_needs_fetch_false_when_caught_up():
    ct = "O:AAPL261120C00335000"
    con = _underlying_con([(date(2026, 11, 6), ct, "AAPL", date(2026, 11, 20))])
    assert underlying_needs_fetch(con, "AAPL", date(2026, 11, 6)) is False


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
            PRIMARY KEY (date, ticker)
        )
        """
    )
    return con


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
        con.execute(
            "INSERT INTO stock_daily VALUES (?, ?, ?, ?, ?, ?, ?)",
            [day, "AAPL", 100.0, 100.0, 100.0, 100.0, 1.0],
        )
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
        con.execute(
            "INSERT INTO stock_daily VALUES (?, ?, ?, ?, ?, ?, ?)",
            [day, "AAPL", 100.0, 100.0, 100.0, 100.0, 1.0],
        )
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
    listed = list_contracts_for_backfill("AAPL", "2026-11-06", stock_price=100.0)
    assert calls[0][1]["expiration_date.lte"] == (
        date(2026, 11, 6) + timedelta(days=60)
    ).isoformat()
    assert calls[1] == (
        "https://api.polygon.io/v3/reference/options/contracts?cursor=abc",
        None,
    )
    assert listed.ok is True
    assert {row["ticker"] for row in listed.contracts} == {"O:ONE", "O:TWO"}


@pytest.fixture
def mock_requests():
    with patch("src.pull.requests.get") as m:
        yield m
