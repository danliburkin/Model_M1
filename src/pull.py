"""
All external data fetching for the NDX watchlist engine.

PRE-BUILD RATE LIMIT TEST (2026-05-24):
- Bulk grouped endpoint (/v2/aggs/grouped/...): HTTP 403 on free tier — not available.
- AAPL ATM window (strike 200-230, 14-60 DTE): 100+ contracts returned (limit hit).
- Total AAPL contracts: 1000+ in one paginated call.
- Conclusion: per-contract OHLCV pulls required. Scope capped at 42 contracts/stock
  (7 strikes × 3 expiries × 2 types). Nightly estimate: ~43 Polygon calls × 100 stocks
  ≈ 4300 calls ÷ 5/min ≈ 14 hours. Full 2-year backfill ≈ 4200 contract-range calls
  ≈ 14 hours one-time (resumable via backfill_progress table).
- Snapshot endpoints (Greeks/IV/OI): HTTP 403 on free tier — IV computed via BSM only.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple, Optional
from urllib.parse import urlencode

import duckdb
import exchange_calendars as xcals
import pandas as pd
import requests
import yfinance as yf
from bs4 import BeautifulSoup
from fredapi import Fred

import settings

log = logging.getLogger(__name__)

NYSE = xcals.get_calendar("XNYS")
_SCHEMA_APPLIED = False


def last_trading_day(d: date | None = None) -> date:
    """Most recent NYSE session on or before d."""
    d = d or date.today()
    ts = pd.Timestamp(d)
    if NYSE.is_session(ts):
        return d
    return NYSE.date_to_session(ts, direction="previous").date()


def _yf_end_exclusive(as_of: date) -> str:
    """yfinance end date (exclusive) covering as_of session."""
    ts = pd.Timestamp(as_of)
    if NYSE.is_session(ts):
        return NYSE.next_session(ts).date().isoformat()
    return (as_of + timedelta(days=1)).isoformat()


class PolygonRateLimiter:
    """Token bucket: RATE_LIMIT_CALLS_PER_MIN calls per 60 seconds.

    The quota check is serialized. The wait itself is not, so several threads
    can hold the slots that are already free.
    """

    def __init__(self, max_calls: int = settings.RATE_LIMIT_CALLS_PER_MIN, window: float = 60.0):
        self.max_calls = max_calls
        self.window = window
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    def wait(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                while self._timestamps and now - self._timestamps[0] >= self.window:
                    self._timestamps.popleft()
                if len(self._timestamps) < self.max_calls:
                    self._timestamps.append(now)
                    return
                sleep_for = self.window - (now - self._timestamps[0]) + 0.05
            if sleep_for > 0:
                log.debug("Rate limiter sleeping %.2fs", sleep_for)
                time.sleep(sleep_for)


_limiter = PolygonRateLimiter()


def _require_keys() -> None:
    if not settings.POLYGON_API_KEY:
        raise RuntimeError("POLYGON_API_KEY not set in .env")
    if not settings.FRED_API_KEY:
        raise RuntimeError("FRED_API_KEY not set in .env")


def _redact_secrets(text: str) -> str:
    """Replace Polygon API key values with [REDACTED] for safe logging."""
    if not text:
        return text
    key = os.getenv("POLYGON_API_KEY") or settings.POLYGON_API_KEY or ""
    redacted = text.replace(key, "[REDACTED]") if key else text
    return re.sub(r"([?&]apiKey=)[^&\s\"']+", r"\1[REDACTED]", redacted, flags=re.IGNORECASE)


def get_db() -> duckdb.DuckDBPyConnection:
    global _SCHEMA_APPLIED
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(settings.DB_PATH))
    if not _SCHEMA_APPLIED and settings.SCHEMA_PATH.exists():
        con.execute(settings.SCHEMA_PATH.read_text())
        con.execute(
            "ALTER TABLE features_daily ADD COLUMN IF NOT EXISTS iv_minus_ewma_rv DOUBLE"
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS options_empty_days (
                ticker VARCHAR NOT NULL,
                date   DATE    NOT NULL,
                PRIMARY KEY (ticker, date)
            )
            """
        )
        _SCHEMA_APPLIED = True
    return con


def polygon_get(
    url: str,
    params: Optional[dict] = None,
    max_retries: int = 4,
    log_con: Optional[duckdb.DuckDBPyConnection] = None,
    log_rows: Optional[list] = None,
) -> requests.Response:
    """GET with token-bucket rate limit, logging, and exponential backoff on 429."""
    _require_keys()
    params = dict(params or {})
    params["apiKey"] = settings.POLYGON_API_KEY
    full_url = f"{url}?{urlencode(params)}" if params else url
    safe_url = _redact_secrets(full_url)

    backoff = 15.0
    for attempt in range(max_retries):
        _limiter.wait()
        t0 = time.monotonic()
        try:
            r = requests.get(url, params=params, timeout=60)
        except requests.RequestException as exc:
            elapsed_ms = (time.monotonic() - t0) * 1000
            log.error(
                "Polygon request failed url=%s error=%s elapsed_ms=%.0f",
                safe_url,
                _redact_secrets(str(exc)),
                elapsed_ms,
            )
            if attempt == max_retries - 1:
                raise
            time.sleep(backoff)
            backoff *= 2
            continue

        elapsed_ms = (time.monotonic() - t0) * 1000
        log.info("Polygon GET url=%s status=%s elapsed_ms=%.0f", safe_url, r.status_code, elapsed_ms)

        log_entry = (datetime.now(), safe_url[:2000], r.status_code, elapsed_ms)
        if log_rows is not None:
            log_rows.append(log_entry)
        if log_con is not None:
            try:
                log_con.execute(
                    "INSERT INTO pull_log VALUES (?, ?, ?, ?)",
                    list(log_entry),
                )
            except Exception as exc:
                log.debug("pull_log insert failed: %s", exc)

        if r.status_code == 429 and attempt < max_retries - 1:
            log.warning("Polygon 429 — backing off %.0fs (attempt %d)", backoff, attempt + 1)
            time.sleep(backoff)
            backoff *= 2
            continue
        return r
    return r  # type: ignore[possibly-undefined]


def fetch_ndx_members(force: bool = False) -> list[str]:
    """Fetch NDX-100 tickers from Wikipedia; weekly cache."""
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if (
        not force
        and settings.NDX_CACHE_PATH.exists()
        and (datetime.now().timestamp() - settings.NDX_CACHE_PATH.stat().st_mtime)
        < settings.NDX_CACHE_DAYS * 86400
    ):
        return json.loads(settings.NDX_CACHE_PATH.read_text())

    log.info("Fetching NDX-100 membership from Wikipedia")
    r = requests.get(settings.NDX_MEMBERSHIP_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    tickers: list[str] = []
    for table in soup.find_all("table"):
        headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
        if "ticker" in headers or "symbol" in headers:
            col_idx = headers.index("ticker") if "ticker" in headers else headers.index("symbol")
            for row in table.find_all("tr")[1:]:
                cells = row.find_all(["td", "th"])
                if len(cells) > col_idx:
                    t = cells[col_idx].get_text(strip=True).replace(".", "-")
                    if t and (t.replace("-", "").isalnum()):
                        tickers.append(t)
            if tickers:
                break
    if not tickers:
        if settings.NDX_CACHE_PATH.exists():
            cached = json.loads(settings.NDX_CACHE_PATH.read_text())
            log.warning(
                "Wikipedia NDX parse failed; using cached %d tickers from %s",
                len(cached),
                settings.NDX_CACHE_PATH,
            )
            return cached
        raise RuntimeError("Could not parse NDX-100 tickers from Wikipedia")

    settings.NDX_CACHE_PATH.write_text(json.dumps(sorted(set(tickers))))
    log.info("Cached %d NDX tickers", len(tickers))
    return sorted(set(tickers))


def fetch_stock_ohlcv(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Bulk download stock OHLCV via yfinance."""
    log.info("Fetching stock OHLCV for %d tickers %s to %s", len(tickers), start, end)
    data = yf.download(
        tickers,
        start=start,
        end=(datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d"),
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )
    rows: list[dict] = []
    if len(tickers) == 1:
        t = tickers[0]
        df = data.copy()
        df.columns = [c if isinstance(c, str) else c[0] for c in df.columns]
        for idx, row in df.iterrows():
            rows.append(
                {
                    "date": idx.date(),
                    "ticker": t,
                    "open": float(row.get("Open", float("nan"))),
                    "high": float(row.get("High", float("nan"))),
                    "low": float(row.get("Low", float("nan"))),
                    "close": float(row.get("Close", float("nan"))),
                    "volume": float(row.get("Volume", float("nan"))),
                }
            )
    else:
        for t in tickers:
            if t not in data.columns.get_level_values(0):
                continue
            df = data[t].dropna(how="all")
            for idx, row in df.iterrows():
                rows.append(
                    {
                        "date": idx.date(),
                        "ticker": t,
                        "open": float(row["Open"]),
                        "high": float(row["High"]),
                        "low": float(row["Low"]),
                        "close": float(row["Close"]),
                        "volume": float(row["Volume"]),
                    }
                )
    return pd.DataFrame(rows)


def _nearest_strikes(stock_price: float, available: list[float], n_each_side: int) -> list[float]:
    unique = sorted(set(available))
    if not unique:
        return []
    atm_idx = min(range(len(unique)), key=lambda i: abs(unique[i] - stock_price))
    lo = max(0, atm_idx - n_each_side)
    hi = min(len(unique), atm_idx + n_each_side + 1)
    return unique[lo:hi]


def _select_expiries(expiry_dates: list[date], as_of: date) -> list[date]:
    dtes = [(e, (e - as_of).days) for e in sorted(set(expiry_dates))]
    in_window = [e for e, d in dtes if settings.MIN_DTE <= d <= settings.MAX_DTE]
    return in_window[: settings.NUM_EXPIRIES]


def _yahoo_session_close(ticker: str, as_of: date) -> float | None:
    """One session's Yahoo close. The latest adjusted close is the raw close."""
    stock_row = yf.download(
        ticker,
        start=as_of.isoformat(),
        end=_yf_end_exclusive(as_of),
        progress=False,
    )
    if stock_row.empty:
        return None
    value = stock_row["Close"].iloc[-1]
    price = float(value) if hasattr(value, "__float__") else float(value.item())
    if pd.isna(price):
        return None
    return price


def fetch_options_chain(ticker: str, as_of: str) -> list[dict]:
    """
    Fetch daily OHLCV for options contracts in the ATM window.
    Returns list of raw contract dicts ready for storage.
    """
    as_of_date = datetime.strptime(as_of, "%Y-%m-%d").date()

    stock_price = _yahoo_session_close(ticker, as_of_date)
    if stock_price is None:
        log.warning("No stock price for %s on %s", ticker, as_of)
        return []

    lo = stock_price * 0.85
    hi = stock_price * 1.15
    r = polygon_get(
        f"{settings.POLYGON_BASE}/v3/reference/options/contracts",
        {
            "underlying_ticker": ticker,
            "as_of": as_of,
            "strike_price.gte": lo,
            "strike_price.lte": hi,
            "expiration_date.gte": as_of,
            "limit": 1000,
        },
    )
    if not r.ok:
        log.error("Contract reference failed for %s: %s", ticker, r.text[:200])
        return []

    contracts = r.json().get("results", [])
    if not contracts:
        return []

    strikes = _nearest_strikes(stock_price, [c["strike_price"] for c in contracts], settings.STRIKES_EACH_SIDE)
    expiries = _select_expiries(
        [datetime.strptime(c["expiration_date"], "%Y-%m-%d").date() for c in contracts],
        as_of_date,
    )
    expiry_strs = {e.isoformat() for e in expiries}

    filtered = [
        c
        for c in contracts
        if c["strike_price"] in strikes and c["expiration_date"] in expiry_strs
    ][: settings.STRIKES_EACH_SIDE * 2 * settings.NUM_EXPIRIES + 10]

    results: list[dict] = []
    for c in filtered:
        cticker = c["ticker"]
        url = f"{settings.POLYGON_BASE}/v2/aggs/ticker/{cticker}/range/1/day/{as_of}/{as_of}"
        ar = polygon_get(url, {"adjusted": "true", "sort": "asc", "limit": 1})
        if not ar.ok:
            log.debug("No agg for %s on %s: %s", cticker, as_of, ar.status_code)
            continue
        bars = ar.json().get("results", [])
        if not bars:
            continue
        bar = bars[0]
        n_txn = int(bar.get("n", 0))
        if n_txn < settings.MIN_TRANSACTIONS_FOR_IV:
            log.debug("Stale contract %s n=%d", cticker, n_txn)
            continue
        results.append(
            {
                "date": as_of_date,
                "ticker": cticker,
                "underlying": ticker,
                "strike": float(c["strike_price"]),
                "expiry": c["expiration_date"],
                "contract_type": c["contract_type"],
                "open": bar.get("o"),
                "high": bar.get("h"),
                "low": bar.get("l"),
                "close": bar.get("c"),
                "volume": bar.get("v"),
                "vwap": bar.get("vw"),
                "transactions": n_txn,
            }
        )
    log.info("%s %s: %d option rows from %d contracts", ticker, as_of, len(results), len(filtered))
    return results


BACKFILL_FULL_START = date(2024, 9, 15)
BACKFILL_RECENT_DAYS = 5
BACKFILL_STALE_DAYS = 30
FRED_NULL_LOOKBACK_SESSIONS = 10
STOCK_OVERLAP_SESSIONS = 5
CLOSE_REBASIS_TOLERANCE = 1e-4


def _as_date(value: date | datetime | str | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def xnys_sessions(start: date, end: date) -> list[date]:
    """Inclusive NYSE sessions between start and end."""
    if start > end:
        return []
    idx = NYSE.sessions_in_range(start.isoformat(), end.isoformat())
    return [pd.Timestamp(ts).date() for ts in idx]


def _table_exists(con: duckdb.DuckDBPyConnection, name: str) -> bool:
    row = con.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_name = ?",
        [name],
    ).fetchone()
    return row is not None


def option_gap_from_dates(
    stored: set[date],
    empty: set[date],
    end: date,
    *,
    full_start: date | None = None,
    expiry: date | datetime | str | None = None,
    sessions: list[date] | None = None,
) -> tuple[date, date] | None:
    """Return min/max NYSE sessions still missing for one option contract.

    Missing = expected sessions minus stored bars minus confirmed-empty days.
    Expected window starts at full_start if the contract has no bars, otherwise
    at the first stored date (interior holes and forward gaps, not pre-history).
    ``sessions`` is the NYSE calendar from full_start through end. When it is
    omitted, the window is built on its own.
    """
    full_start = full_start or BACKFILL_FULL_START
    cap_end = end
    exp = _as_date(expiry)
    if exp is not None:
        cap_end = min(cap_end, exp - timedelta(days=1))
    if cap_end < full_start:
        return None

    first_stored = min(stored) if stored else None
    window_start = full_start if first_stored is None else max(full_start, first_stored)
    if window_start > cap_end:
        return None

    if sessions is None:
        expected = xnys_sessions(window_start, cap_end)
    else:
        expected = [d for d in sessions if window_start <= d <= cap_end]
    missing = [d for d in expected if d not in stored and d not in empty]
    if not missing:
        return None
    return missing[0], missing[-1]


def option_gap_range(
    con: duckdb.DuckDBPyConnection,
    contract_ticker: str,
    end: date,
    *,
    full_start: date | None = None,
    expiry: date | datetime | str | None = None,
    sessions: list[date] | None = None,
) -> tuple[date, date] | None:
    """Load one contract's dates and return its missing session range."""
    full_start = full_start or BACKFILL_FULL_START
    stored_rows = con.execute(
        "SELECT date FROM options_daily WHERE ticker = ?",
        [contract_ticker],
    ).fetchall()
    stored = {_as_date(r[0]) for r in stored_rows if _as_date(r[0]) is not None}

    empty: set[date] = set()
    if _table_exists(con, "options_empty_days"):
        empty_rows = con.execute(
            "SELECT date FROM options_empty_days WHERE ticker = ?",
            [contract_ticker],
        ).fetchall()
        empty = {_as_date(r[0]) for r in empty_rows if _as_date(r[0]) is not None}

    return option_gap_from_dates(
        stored,
        empty,
        end,
        full_start=full_start,
        expiry=expiry,
        sessions=sessions,
    )


@dataclass
class ContractCoverage:
    stored: set[date] = field(default_factory=set)
    empty: set[date] = field(default_factory=set)
    expiry: date | None = None


def contract_coverage(
    con: duckdb.DuckDBPyConnection, underlying: str
) -> dict[str, ContractCoverage]:
    """Bars and confirmed-empty days for every stored contract of one name."""
    if not _table_exists(con, "options_daily"):
        return {}
    rows = con.execute(
        "SELECT ticker, date, expiry FROM options_daily WHERE underlying = ?",
        [underlying],
    ).fetchall()
    found: dict[str, ContractCoverage] = {}
    for ticker, raw_date, raw_expiry in rows:
        cov = found.get(ticker)
        if cov is None:
            cov = ContractCoverage()
            found[ticker] = cov
        parsed = _as_date(raw_date)
        if parsed is not None:
            cov.stored.add(parsed)
        exp = _as_date(raw_expiry)
        if exp is not None and (cov.expiry is None or exp > cov.expiry):
            cov.expiry = exp
    if not found or not _table_exists(con, "options_empty_days"):
        return found
    empty_rows = con.execute(
        """
        SELECT ticker, date FROM options_empty_days
        WHERE ticker IN (SELECT DISTINCT ticker FROM options_daily WHERE underlying = ?)
        """,
        [underlying],
    ).fetchall()
    for ticker, raw_date in empty_rows:
        cov = found.get(ticker)
        parsed = _as_date(raw_date)
        if cov is None or parsed is None:
            continue
        cov.empty.add(parsed)
    return found


def coverage_has_gap(
    coverage: dict[str, ContractCoverage],
    end: date,
    *,
    full_start: date | None = None,
    sessions: list[date] | None = None,
) -> bool:
    """True when the chain must be listed: no rows, or any stored contract has a gap."""
    if not coverage:
        return True
    full_start = full_start or BACKFILL_FULL_START
    calendar = sessions if sessions is not None else xnys_sessions(full_start, end)
    for cov in coverage.values():
        if (
            option_gap_from_dates(
                cov.stored,
                cov.empty,
                end,
                full_start=full_start,
                expiry=cov.expiry,
                sessions=calendar,
            )
            is not None
        ):
            return True
    return False


def record_empty_sessions(
    con: duckdb.DuckDBPyConnection,
    contract_ticker: str,
    range_start: date,
    range_end: date,
    bar_dates: set[date],
) -> None:
    """Mark NYSE sessions in a successful agg range that had no bar."""
    if not _table_exists(con, "options_empty_days"):
        return
    rows = [
        [contract_ticker, d]
        for d in xnys_sessions(range_start, range_end)
        if d not in bar_dates
    ]
    if not rows:
        return
    con.executemany(
        "INSERT OR REPLACE INTO options_empty_days (ticker, date) VALUES (?, ?)",
        rows,
    )


def underlying_needs_fetch(
    con: duckdb.DuckDBPyConnection,
    underlying: str,
    end: date,
    *,
    full_start: date | None = None,
    sessions: list[date] | None = None,
) -> bool:
    """True if the chain must be listed: no rows, or any stored contract has a gap."""
    full_start = full_start or BACKFILL_FULL_START
    return coverage_has_gap(
        contract_coverage(con, underlying),
        end,
        full_start=full_start,
        sessions=sessions,
    )


def vix_pull_start(
    con: duckdb.DuckDBPyConnection, end: date, full_start: date
) -> date | None:
    """Day after the latest market row. None when that day is past end."""
    if not _table_exists(con, "market_daily"):
        return full_start
    row = con.execute("SELECT MAX(date) FROM market_daily").fetchone()
    max_date = _as_date(row[0]) if row else None
    if max_date is None:
        return full_start
    start = max_date + timedelta(days=1)
    if start > end:
        return None
    return start


def fred_pull_start(
    con: duckdb.DuckDBPyConnection,
    end: date,
    full_start: date,
    sessions: list[date],
) -> date | None:
    """Refetch a late FRED print inside the last few sessions.

    HY OAS and the 3-month bill often arrive after the VIX row for that date
    already exists. A null in that window is pulled again. An older null does
    not move the start.
    """
    if not _table_exists(con, "market_daily"):
        return full_start
    row = con.execute("SELECT MAX(date) FROM market_daily").fetchone()
    max_date = _as_date(row[0]) if row else None
    if max_date is None:
        return full_start
    window = [d for d in sessions if d <= end][-FRED_NULL_LOOKBACK_SESSIONS:]
    if window:
        null_row = con.execute(
            """
            SELECT MIN(date) FROM market_daily
            WHERE date >= ? AND date <= ?
              AND (hy_oas IS NULL OR t_bill_3m IS NULL)
            """,
            [window[0], window[-1]],
        ).fetchone()
        null_date = _as_date(null_row[0]) if null_row else None
        if null_date is not None:
            return null_date
    start = max_date + timedelta(days=1)
    if start > end:
        return None
    return start


def same_day_agg_retry_end(requested_end: date, today: date | None = None) -> date | None:
    """Previous NYSE session when a same-day options agg is likely 403."""
    today = today or date.today()
    if requested_end != today:
        return None
    prev = last_trading_day(today - timedelta(days=1))
    if prev < requested_end:
        return prev
    return None


def backfill_range_for_ticker(
    con: duckdb.DuckDBPyConnection,
    ticker: str,
    end: date,
    *,
    full_start: date | None = None,
    recent_days: int = BACKFILL_RECENT_DAYS,
    stale_days: int = BACKFILL_STALE_DAYS,
) -> tuple[date, str]:
    """Choose the options pull window from existing DB history.

    - No rows, or last bar older than ``stale_days``: full history from 2024-09-15.
    - Last bar within ``stale_days`` (typical nightly case: last 5 days):
      incremental from max_date + 1.
    """
    full_start = full_start or BACKFILL_FULL_START
    row = con.execute(
        "SELECT MAX(date) FROM options_daily WHERE underlying = ?",
        [ticker],
    ).fetchone()
    max_date = row[0] if row else None
    if isinstance(max_date, datetime):
        max_date = max_date.date()

    if max_date is None:
        return full_start, "first run"

    age = (end - max_date).days
    if age <= recent_days:
        return max_date + timedelta(days=1), f"incremental, last: {max_date}"
    if age > stale_days:
        return full_start, "first run"
    return max_date + timedelta(days=1), f"incremental, last: {max_date}"


class ContractList(NamedTuple):
    contracts: list[dict]
    called: bool
    ok: bool
    status_code: int | None
    logs: list[tuple]


def list_contracts_for_backfill(
    ticker: str, as_of: str, stock_price: float | None = None
) -> ContractList:
    """List contract metadata for backfill scope.

    ``stock_price`` is that session's close. Yahoo is used only when it is missing.
    Pages follow ``next_url`` with no extra filters; the expiry cap is on the first request.
    """
    as_of_date = datetime.strptime(as_of, "%Y-%m-%d").date()
    if stock_price is None:
        stock_price = _yahoo_session_close(ticker, as_of_date)
    if stock_price is None:
        return ContractList([], False, True, None, [])
    logs: list[tuple] = []
    r = polygon_get(
        f"{settings.POLYGON_BASE}/v3/reference/options/contracts",
        {
            "underlying_ticker": ticker,
            "as_of": as_of,
            "strike_price.gte": stock_price * 0.85,
            "strike_price.lte": stock_price * 1.15,
            "expiration_date.gte": as_of,
            "expiration_date.lte": (as_of_date + timedelta(days=settings.MAX_DTE)).isoformat(),
            "limit": 1000,
        },
        log_rows=logs,
    )
    if not r.ok:
        return ContractList([], True, False, r.status_code, logs)
    payload = r.json()
    contracts = list(payload.get("results") or [])
    status = r.status_code
    next_url = payload.get("next_url")
    while next_url:
        r = polygon_get(next_url, log_rows=logs)
        if not r.ok:
            return ContractList([], True, False, r.status_code, logs)
        payload = r.json()
        contracts.extend(payload.get("results") or [])
        status = r.status_code
        next_url = payload.get("next_url")
    strikes = _nearest_strikes(
        stock_price, [c["strike_price"] for c in contracts], settings.STRIKES_EACH_SIDE
    )
    expiries = _select_expiries(
        [datetime.strptime(c["expiration_date"], "%Y-%m-%d").date() for c in contracts],
        as_of_date,
    )
    expiry_strs = {e.isoformat() for e in expiries}
    filtered = [
        c
        for c in contracts
        if c["strike_price"] in strikes and c["expiration_date"] in expiry_strs
    ]
    return ContractList(filtered, True, True, status, logs)


def fetch_market_indices(start: str, end: str) -> pd.DataFrame:
    """VIX and VIX3M from yfinance."""
    end_date = datetime.strptime(end, "%Y-%m-%d").date()
    yf_end = _yf_end_exclusive(end_date)
    rows: list[dict] = []
    for sym, col in [("^VIX", "vix"), ("^VIX3M", "vix3m")]:
        df = yf.download(sym, start=start, end=yf_end, progress=False)
        for idx, row in df.iterrows():
            d = idx.date() if hasattr(idx, "date") else idx
            existing = next((r for r in rows if r["date"] == d), None)
            if existing is None:
                existing = {"date": d}
                rows.append(existing)
            existing[col] = float(row["Close"].iloc[0] if hasattr(row["Close"], "iloc") else row["Close"])
    return pd.DataFrame(rows)


def fetch_fred_series(start: str, end: str) -> pd.DataFrame:
    """HY OAS and 3-month T-bill from FRED."""
    _require_keys()
    fred = Fred(api_key=settings.FRED_API_KEY)
    rows: dict[date, dict] = {}
    for col, series_id in settings.FRED_SERIES.items():
        s = fred.get_series(series_id, observation_start=start, observation_end=end)
        for idx, val in s.items():
            d = idx.date() if hasattr(idx, "date") else idx
            rows.setdefault(d, {"date": d})
            if col == "t_bill_3m":
                rows[d][col] = float(val) / 100.0 if pd.notna(val) else None
            else:
                rows[d][col] = float(val) if pd.notna(val) else None
    return pd.DataFrame(rows.values())


def fetch_cboe_metrics(as_of: str) -> dict[str, Optional[float]]:
    """Scrape DSPX and COR1M from CBOE daily statistics page."""
    result: dict[str, Optional[float]] = {"dspx": None, "cor1m": None}
    try:
        r = requests.get(settings.CBOE_DSPX_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        if not r.ok:
            log.warning("CBOE fetch failed: %s", r.status_code)
            return result
        soup = BeautifulSoup(r.text, "html.parser")
        text = soup.get_text(" ")
        for label, key in [("DSPX", "dspx"), ("COR1M", "cor1m"), ("Implied Correlation", "cor1m")]:
            m = re.search(rf"{label}[:\s]+([0-9]+\.[0-9]+)", text, re.I)
            if m:
                result[key] = float(m.group(1))
    except Exception as exc:
        log.warning("CBOE scrape error: %s", exc)
    return result


def store_options(con: duckdb.DuckDBPyConnection, rows: list[dict]) -> None:
    if not rows:
        return
    df = pd.DataFrame(rows)
    con.register("_opts", df)
    con.execute(
        """
        INSERT OR REPLACE INTO options_daily
        (date, ticker, underlying, strike, expiry, contract_type,
         open, high, low, close, volume, vwap, transactions)
        SELECT date, ticker, underlying, strike, expiry, contract_type,
               open, high, low, close, volume, vwap, transactions
        FROM _opts
        """
    )


def store_stocks(con: duckdb.DuckDBPyConnection, df: pd.DataFrame) -> None:
    if df.empty:
        return
    con.register("_stocks", df)
    con.execute(
        """
        INSERT OR REPLACE INTO stock_daily (date, ticker, open, high, low, close, volume)
        SELECT date, ticker, open, high, low, close, volume FROM _stocks
        """
    )


def _finite_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        return None
    return float(value)


def combine_market_quotes(
    mkt: pd.DataFrame | None, fred: pd.DataFrame | None
) -> list[dict]:
    """Union VIX and FRED rows by date. A missing value stays None."""
    by_date: dict[date, dict] = {}

    def slot(d: date) -> dict:
        row = by_date.get(d)
        if row is None:
            row = {"date": d, "vix": None, "vix3m": None, "hy_oas": None, "t_bill_3m": None}
            by_date[d] = row
        return row

    if mkt is not None and not mkt.empty:
        for _, mrow in mkt.iterrows():
            d = _as_date(mrow["date"])
            if d is None:
                continue
            row = slot(d)
            if "vix" in mrow:
                row["vix"] = _finite_float(mrow["vix"])
            if "vix3m" in mrow:
                row["vix3m"] = _finite_float(mrow["vix3m"])
    if fred is not None and not fred.empty:
        for _, frow in fred.iterrows():
            d = _as_date(frow["date"])
            if d is None:
                continue
            row = slot(d)
            for col in ("hy_oas", "t_bill_3m"):
                if col in frow:
                    row[col] = _finite_float(frow[col])
    return [by_date[d] for d in sorted(by_date)]


def store_market_quotes(con: duckdb.DuckDBPyConnection, rows: list[dict]) -> None:
    """Upsert VIX and FRED columns. A null does not clear a stored value or dspx/cor1m."""
    if not rows:
        return
    con.executemany(
        """
        INSERT INTO market_daily (date, vix, vix3m, hy_oas, t_bill_3m)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (date) DO UPDATE SET
            vix = COALESCE(EXCLUDED.vix, market_daily.vix),
            vix3m = COALESCE(EXCLUDED.vix3m, market_daily.vix3m),
            hy_oas = COALESCE(EXCLUDED.hy_oas, market_daily.hy_oas),
            t_bill_3m = COALESCE(EXCLUDED.t_bill_3m, market_daily.t_bill_3m)
        """,
        [
            [row.get("date"), row.get("vix"), row.get("vix3m"), row.get("hy_oas"), row.get("t_bill_3m")]
            for row in rows
        ],
    )


def session_spots(
    con: duckdb.DuckDBPyConnection, tickers: list[str], day: date
) -> dict[str, float]:
    """Close from stock_daily for one session."""
    if not tickers or not _table_exists(con, "stock_daily"):
        return {}
    placeholders = ",".join("?" * len(tickers))
    rows = con.execute(
        f"""
        SELECT ticker, close FROM stock_daily
        WHERE date = ? AND ticker IN ({placeholders})
        """,
        [day, *tickers],
    ).fetchall()
    spots: dict[str, float] = {}
    for ticker, close in rows:
        price = _finite_float(close)
        if price is not None:
            spots[ticker] = price
    return spots


def load_recent_closes(
    con: duckdb.DuckDBPyConnection,
    tickers: list[str],
    n: int = STOCK_OVERLAP_SESSIONS,
) -> dict[str, list[tuple[date, float | None]]]:
    """Oldest-first closes for the last n stored sessions of each ticker."""
    if not tickers or not _table_exists(con, "stock_daily"):
        return {}
    placeholders = ",".join("?" * len(tickers))
    rows = con.execute(
        f"""
        SELECT ticker, date, close FROM (
            SELECT ticker, date, close,
                   ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) AS rn
            FROM stock_daily
            WHERE ticker IN ({placeholders})
        )
        WHERE rn <= ?
        ORDER BY ticker, date
        """,
        [*tickers, n],
    ).fetchall()
    out: dict[str, list[tuple[date, float | None]]] = {}
    for ticker, raw_date, close in rows:
        parsed = _as_date(raw_date)
        if parsed is None:
            continue
        out.setdefault(ticker, []).append((parsed, _finite_float(close)))
    return out


def quote_changed(
    stored: float, fresh: float, tolerance: float = CLOSE_REBASIS_TOLERANCE
) -> bool:
    """True when two closes differ by more than the relative tolerance."""
    scale = max(abs(stored), abs(fresh))
    if scale == 0:
        return False
    return abs(fresh - stored) / scale > tolerance


def overlap_needs_full_pull(
    stored: list[tuple[date, float | None]],
    fresh: dict[date, float | None],
) -> bool:
    """True when an overlapping adjusted close moved, or none could be compared."""
    compared = False
    for d, stored_close in stored:
        if stored_close is None:
            continue
        fresh_close = fresh.get(d)
        if fresh_close is None:
            continue
        compared = True
        if quote_changed(stored_close, fresh_close):
            return True
    return not compared


def _rows_by_ticker(df: pd.DataFrame) -> dict[str, list[dict]]:
    if df is None or df.empty:
        return {}
    grouped: dict[str, list[dict]] = {}
    for row in df.to_dict("records"):
        parsed = _as_date(row.get("date"))
        ticker = row.get("ticker")
        if parsed is None or not ticker:
            continue
        item = dict(row)
        item["date"] = parsed
        grouped.setdefault(str(ticker), []).append(item)
    return grouped


def refresh_stock_history(
    con: duckdb.DuckDBPyConnection,
    tickers: list[str],
    full_start: date,
    end: date,
    *,
    fetch=None,
) -> None:
    """Append new stock sessions, or replace history when the adjusted basis moved.

    Yahoo auto-adjusts the whole series after a split or dividend. The last few
    stored closes are compared to a fresh download. A move beyond
    CLOSE_REBASIS_TOLERANCE re-pulls that ticker from full_start.
    """
    fetch = fetch or fetch_stock_ohlcv
    names = list(dict.fromkeys(tickers))
    recent = load_recent_closes(con, names)
    missing = [ticker for ticker in names if not recent.get(ticker)]
    present = [ticker for ticker in names if recent.get(ticker)]
    if missing:
        log.info("Stock history %s to %s for %d new tickers", full_start, end, len(missing))
        store_stocks(con, fetch(missing, full_start.isoformat(), end.isoformat()))
    if not present:
        return
    overlap_start = min(pairs[0][0] for pairs in (recent[ticker] for ticker in present))
    log.info(
        "Checking adjusted closes %s to %s for %d tickers",
        overlap_start,
        end,
        len(present),
    )
    fresh = _rows_by_ticker(fetch(present, overlap_start.isoformat(), end.isoformat()))
    rebasing: list[str] = []
    tail: list[dict] = []
    for ticker in present:
        rows = fresh.get(ticker, [])
        by_date = {row["date"]: _finite_float(row.get("close")) for row in rows}
        if overlap_needs_full_pull(recent[ticker], by_date):
            rebasing.append(ticker)
            continue
        previous_max = recent[ticker][-1][0]
        tail.extend(row for row in rows if row["date"] > previous_max)
    if tail:
        store_stocks(con, pd.DataFrame(tail))
    if not rebasing:
        return
    log.info("Re-pulling %d tickers after an adjusted close change", len(rebasing))
    store_stocks(con, fetch(rebasing, full_start.isoformat(), end.isoformat()))


def store_market(con: duckdb.DuckDBPyConnection, row: dict) -> None:
    con.execute(
        """
        INSERT OR REPLACE INTO market_daily
        (date, vix, vix3m, hy_oas, t_bill_3m, dspx, cor1m)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            row.get("date"),
            row.get("vix"),
            row.get("vix3m"),
            row.get("hy_oas"),
            row.get("t_bill_3m"),
            row.get("dspx"),
            row.get("cor1m"),
        ],
    )


def run(as_of: str, tickers: Optional[list[str]] = None) -> None:
    """Pull all external data for one date."""
    _require_keys()
    tickers = tickers or fetch_ndx_members()
    con = get_db()

    start = (datetime.strptime(as_of, "%Y-%m-%d") - timedelta(days=5)).strftime("%Y-%m-%d")
    stocks = fetch_stock_ohlcv(tickers + [settings.UNIVERSE_TICKER], start, as_of)
    store_stocks(con, stocks)

    all_opts: list[dict] = []
    for t in tickers:
        try:
            all_opts.extend(fetch_options_chain(t, as_of))
        except Exception as exc:
            log.error("Options pull failed for %s: %s", t, exc)

    store_options(con, all_opts)

    as_of_date = datetime.strptime(as_of, "%Y-%m-%d").date()
    mkt = fetch_market_indices(start, as_of)
    fred = fetch_fred_series(start, as_of)
    cboe = fetch_cboe_metrics(as_of)

    row: dict[str, Any] = {"date": as_of_date}
    if not mkt.empty:
        m = mkt[mkt["date"] == as_of_date]
        if not m.empty:
            row.update(m.iloc[0].to_dict())
    if not fred.empty:
        f = fred[fred["date"] == as_of_date]
        if not f.empty:
            for c in ("hy_oas", "t_bill_3m"):
                if c in f.columns:
                    row[c] = f.iloc[0][c]
    row.update(cboe)
    store_market(con, row)
    con.close()
    log.info("Pull complete for %s", as_of)
