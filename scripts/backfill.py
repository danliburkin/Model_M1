#!/usr/bin/env python3
"""
Pull options OHLCV history from Polygon.

Per-contract gap fill from NYSE sessions minus stored bars minus confirmed-empty
days. Skip the Polygon chain list when every known contract has no missing
sessions. 403 leaves the gap; 200 with no bar records options_empty_days.
Same-day 403 retries once through the previous NYSE session.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

import settings
from src.pull import (
    BACKFILL_FULL_START,
    fetch_fred_series,
    fetch_market_indices,
    fetch_ndx_members,
    fetch_stock_ohlcv,
    get_db,
    last_trading_day,
    list_contracts_for_backfill,
    option_gap_range,
    polygon_get,
    record_empty_sessions,
    same_day_agg_retry_end,
    store_market,
    store_options,
    store_stocks,
    underlying_needs_fetch,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("backfill")


def _agg_url(contract_ticker: str, start, end) -> str:
    return (
        f"{settings.POLYGON_BASE}/v2/aggs/ticker/{contract_ticker}/range/1/day/"
        f"{start.isoformat()}/{end.isoformat()}"
    )


def _fetch_contract_aggs(ct: str, start, end, con):
    """GET daily aggs; on same-day 403, retry once through the prior session."""
    params = {"adjusted": "true", "sort": "asc", "limit": 50000}
    r = polygon_get(_agg_url(ct, start, end), params, log_con=con)
    if r.status_code != 403:
        return r, end
    retry_end = same_day_agg_retry_end(end)
    if retry_end is None or retry_end < start:
        return r, end
    log.warning("%s 403 through %s; retrying through %s", ct, end, retry_end)
    r = polygon_get(_agg_url(ct, start, retry_end), params, log_con=con)
    return r, retry_end


def main() -> None:
    end = last_trading_day()
    full_start = BACKFILL_FULL_START
    as_of = end.isoformat()
    tickers = fetch_ndx_members()
    con = get_db()

    log.info("Backfill %s to %s for %d tickers", full_start, end, len(tickers))

    for i, ticker in enumerate(tickers):
        log.info("Ticker %d/%d: %s", i + 1, len(tickers), ticker)
        if not underlying_needs_fetch(con, ticker, end, full_start=full_start):
            log.info("ticker %s: skip (no missing sessions)", ticker)
            continue

        try:
            contracts = list_contracts_for_backfill(ticker, as_of)
        except Exception as exc:
            log.error("Contract list failed for %s: %s", ticker, exc)
            continue

        for c in contracts:
            ct = c["ticker"]
            gap = option_gap_range(
                con, ct, end, full_start=full_start, expiry=c.get("expiration_date")
            )
            if gap is None:
                log.info("  %s: skip", ct)
                continue

            start, gap_end = gap
            kind = "full" if start == full_start else "gap"
            log.info("  %s: %s %s..%s", ct, kind, start, gap_end)

            r, fetched_end = _fetch_contract_aggs(ct, start, gap_end, con)
            if not r.ok:
                log.warning("Failed %s: %s", ct, r.status_code)
                continue

            rows = []
            for bar in r.json().get("results", []) or []:
                ts = datetime.fromtimestamp(bar["t"] / 1000, tz=timezone.utc).date()
                rows.append(
                    {
                        "date": ts,
                        "ticker": ct,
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
                        "transactions": int(bar.get("n", 0)),
                    }
                )
            bar_dates = {row["date"] for row in rows}
            record_empty_sessions(con, ct, start, fetched_end, bar_dates)
            if not rows:
                log.info("  %s: 0 bars, marked empty %s..%s", ct, start, fetched_end)
                continue

            store_options(con, rows)
            con.execute(
                """
                INSERT OR REPLACE INTO backfill_progress (ticker, contract_ticker, last_date)
                VALUES (?, ?, ?)
                """,
                [ticker, ct, fetched_end],
            )
            log.info("  %s: %d bars", ct, len(rows))

    log.info("Pulling stock OHLCV for %d tickers", len(tickers))
    stocks = fetch_stock_ohlcv(
        tickers + [settings.UNIVERSE_TICKER], full_start.isoformat(), end.isoformat()
    )
    store_stocks(con, stocks)

    log.info("Pulling market indices and FRED series")
    mkt = fetch_market_indices(full_start.isoformat(), end.isoformat())
    fred = fetch_fred_series(full_start.isoformat(), end.isoformat())
    for _, mrow in mkt.iterrows():
        d = mrow["date"]
        if hasattr(d, "date"):
            d = d.date() if hasattr(d, "date") else d
        frow = fred[fred["date"] == mrow["date"]] if not fred.empty else pd.DataFrame()
        row = {"date": d, "vix": mrow.get("vix"), "vix3m": mrow.get("vix3m")}
        if not frow.empty:
            for c in ("hy_oas", "t_bill_3m"):
                if c in frow.columns:
                    row[c] = frow.iloc[0][c]
        store_market(con, row)

    con.close()
    log.info("Backfill complete")


if __name__ == "__main__":
    main()
