"""Tests for pull module."""

from __future__ import annotations

import os
import time
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from src.pull import (
    PolygonRateLimiter,
    fetch_ndx_members,
    option_gap_range,
    same_day_agg_retry_end,
)


def test_rate_limiter_enforces_window():
    limiter = PolygonRateLimiter(max_calls=2, window=1.0)
    t0 = time.monotonic()
    limiter.wait()
    limiter.wait()
    limiter.wait()
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.9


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
    if rows:
        con.executemany("INSERT INTO options_daily VALUES (?, ?)", rows)
    return con


def test_option_gap_range_empty_is_full_window():
    con = _options_con()
    gap = option_gap_range(con, "O:AAPL261120C00335000", date(2026, 11, 6))
    assert gap == (date(2024, 9, 15), date(2026, 11, 6))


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
    assert gap == (date(2026, 10, 2), date(2026, 10, 15))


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
