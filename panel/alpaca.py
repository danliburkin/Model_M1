"""Alpaca historical option bars. Keys in headers. Symbols have no O: prefix."""

from __future__ import annotations

from datetime import date

from panel.const import ALPACA_BATCH, MIN_ALPACA_INTERVAL
from panel.http import PacedGet

BARS_URL = "https://data.alpaca.markets/v1beta1/options/bars"


def alpaca_symbol(contract: str) -> str:
    if contract.startswith("O:"):
        return contract[2:]
    return contract


def with_prefix(symbol: str) -> str:
    if symbol.startswith("O:"):
        return symbol
    return f"O:{symbol}"


class AlpacaClient:
    def __init__(
        self,
        key_id: str,
        secret: str,
        *,
        send=None,
        sleep=None,
        now=None,
        on_call=None,
    ):
        self.http = PacedGet(
            min_interval=MIN_ALPACA_INTERVAL,
            api_key=secret,
            send=send,
            sleep=sleep,
            now=now,
        )
        self.headers = {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret}
        self.on_call = on_call

    def option_bars(self, contracts: list[str], start: date, end: date):
        """Bars for one or more contracts, following next_page_token. <= 100 per request."""
        grouped: dict[str, list] = {}
        pages = 0
        last = None
        symbols = [alpaca_symbol(contract) for contract in contracts]
        for offset in range(0, len(symbols), ALPACA_BATCH):
            batch = symbols[offset : offset + ALPACA_BATCH]
            token = None
            while True:
                params = {
                    "symbols": ",".join(batch),
                    "timeframe": "1Day",
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "limit": 10000,
                }
                if token:
                    params["page_token"] = token
                result = self.http.get(BARS_URL, params, self.headers)
                pages += 1
                last = result
                if self.on_call is not None:
                    self.on_call("alpaca", result)
                if not result.ok:
                    return result, grouped, pages
                payload = result.payload or {}
                for symbol, bars in (payload.get("bars") or {}).items():
                    grouped.setdefault(symbol, []).extend(bars)
                token = payload.get("next_page_token")
                if not token:
                    break
        return last, grouped, pages
