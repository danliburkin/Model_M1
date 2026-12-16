"""Massive (Polygon) REST. Authorization header only; adjusted=false."""

from __future__ import annotations

from datetime import date

from panel.const import MIN_MASSIVE_INTERVAL
from panel.http import PacedGet, url_without_key

BASE = "https://api.polygon.io"


class MassiveClient:
    def __init__(self, api_key: str, *, send=None, sleep=None, now=None, on_call=None):
        self.api_key = api_key
        self.http = PacedGet(
            min_interval=MIN_MASSIVE_INTERVAL,
            api_key=api_key,
            send=send,
            sleep=sleep,
            now=now,
        )
        self.on_call = on_call
        self.headers = {"Authorization": f"Bearer {api_key}"}

    def _get(self, url: str, params: dict | None):
        result = self.http.get(url, params, self.headers)
        if self.on_call is not None:
            self.on_call("massive", result)
        return result

    def _collect(self, url: str, params: dict | None) -> tuple[object, list]:
        result = self._get(url, params)
        if not result.ok:
            return result, []
        rows = list((result.payload or {}).get("results") or [])
        next_url = (result.payload or {}).get("next_url")
        while next_url:
            result = self._get(url_without_key(next_url, self.api_key), None)
            if not result.ok:
                return result, rows
            rows.extend((result.payload or {}).get("results") or [])
            next_url = (result.payload or {}).get("next_url")
        return result, rows

    def stock_bars(self, ticker: str, start: date, end: date):
        return self._collect(
            f"{BASE}/v2/aggs/ticker/{ticker}/range/1/day/{start.isoformat()}/{end.isoformat()}",
            {"adjusted": "false", "sort": "asc", "limit": 50000},
        )

    def splits(self, ticker: str):
        return self._collect(f"{BASE}/v3/reference/splits", {"ticker": ticker, "limit": 1000})

    def dividends(self, ticker: str):
        return self._collect(f"{BASE}/v3/reference/dividends", {"ticker": ticker, "limit": 1000})

    def list_expiry(self, ticker: str, expiry: date, as_of: date, *, expired: bool):
        """Probe listing: no strike filter. Expired empties are retried once."""
        params = {
            "underlying_ticker": ticker,
            "expiration_date": expiry.isoformat(),
            "as_of": as_of.isoformat(),
            "limit": 1000,
        }
        if expired:
            params["expired"] = "true"
        result, rows = self._collect(f"{BASE}/v3/reference/options/contracts", params)
        if expired and result.ok and not rows:
            params.pop("expired", None)
            result, rows = self._collect(f"{BASE}/v3/reference/options/contracts", params)
        return result, rows

    def contracts(
        self,
        ticker: str,
        expiry: date,
        as_of: date,
        s_lo: float,
        s_hi: float,
        *,
        expired: bool,
    ):
        params = {
            "underlying_ticker": ticker,
            "expiration_date": expiry.isoformat(),
            "as_of": as_of.isoformat(),
            "strike_price.gte": 0.78 * s_lo,
            "strike_price.lte": 1.22 * s_hi,
            "limit": 1000,
        }
        if expired:
            params["expired"] = "true"
        result, rows = self._collect(f"{BASE}/v3/reference/options/contracts", params)
        if expired and result.ok and not rows:
            params.pop("expired", None)
            result, rows = self._collect(f"{BASE}/v3/reference/options/contracts", params)
        return result, rows

    def option_bars(self, contract: str, start: date, end: date):
        return self._collect(
            f"{BASE}/v2/aggs/ticker/{contract}/range/1/day/{start.isoformat()}/{end.isoformat()}",
            {"adjusted": "false", "sort": "asc", "limit": 50000},
        )
