"""Tests for pull module."""

from __future__ import annotations

import os
import threading
import time
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from src.pull import (
    PolygonRateLimiter,
    fetch_ndx_members,
    option_gap_range,
    record_empty_sessions,
    same_day_agg_retry_end,
    underlying_needs_fetch,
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


@pytest.fixture
def mock_requests():
    with patch("src.pull.requests.get") as m:
        yield m
