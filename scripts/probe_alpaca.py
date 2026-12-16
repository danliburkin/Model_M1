#!/usr/bin/env python3
"""Compare Alpaca option bars with Massive. Writes docs/probe_alpaca.md and bar_mode."""

from __future__ import annotations

import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from panel.alpaca import AlpacaClient
from panel.bars import alpaca_fields, massive_fields
from panel.db import DOCS_DIR, PANEL_DB, connect, log_call, meta_set
from panel.massive import MassiveClient
from panel.select import keep_standard

PROBE_EXPIRY = date(2025, 6, 20)
PROBE_AS_OF = date(2025, 6, 18)
PROBE_START = date(2025, 3, 12)
PROBE_END = date(2025, 6, 18)
PROBE_UNDERLYING = "NVDA"
EARLY_SYMBOLS = ("AAPL240315C00170000", "AAPL241220C00250000")


def verdict(symbols_with_bars: int, contract_days: int, volume_ok: int, close_ok: int) -> str:
    if contract_days <= 0 or symbols_with_bars < 90:
        return "massive"
    if volume_ok / contract_days >= 0.95 and close_ok / contract_days >= 0.95:
        return "alpaca"
    return "massive"


def occ_expiry(symbol: str) -> date:
    match = re.search(r"(\d{2})(\d{2})(\d{2})[CP]", symbol)
    if match is None:
        raise ValueError(symbol)
    year, month, day = (int(part) for part in match.groups())
    return date(2000 + year, month, day)


def _index(rows: list[dict]) -> dict[date, dict]:
    return {row["date"]: row for row in rows}


def compare(alpaca_bars: dict[str, list[dict]], massive_bars: dict[str, list[dict]]) -> dict:
    days = volume_ok = close_ok = trades_ok = 0
    max_volume = max_close = max_trades = 0.0
    symbols = set(alpaca_bars) | set(massive_bars)
    for symbol in symbols:
        left = _index(alpaca_bars.get(symbol, []))
        right = _index(massive_bars.get(symbol, []))
        for day in set(left) | set(right):
            days += 1
            a_row = left.get(day)
            m_row = right.get(day)
            if a_row is None or m_row is None:
                continue
            if a_row["volume"] == m_row["volume"]:
                volume_ok += 1
            elif a_row["volume"] is not None and m_row["volume"] is not None:
                max_volume = max(max_volume, abs(a_row["volume"] - m_row["volume"]))
            if a_row["close"] is not None and m_row["close"] is not None:
                gap = abs(a_row["close"] - m_row["close"])
                max_close = max(max_close, gap)
                if gap <= 0.01:
                    close_ok += 1
            if a_row["trades"] == m_row["trades"]:
                trades_ok += 1
            elif a_row["trades"] is not None and m_row["trades"] is not None:
                max_trades = max(max_trades, abs(a_row["trades"] - m_row["trades"]))
    return {
        "contract_days": days,
        "volume_ok": volume_ok,
        "close_ok": close_ok,
        "trades_ok": trades_ok,
        "max_volume": max_volume,
        "max_close": max_close,
        "max_trades": max_trades,
    }


def _normalize(fields: dict) -> dict:
    return {
        "date": fields["date"],
        "volume": fields.get("volume"),
        "close": fields.get("close"),
        "trades": fields.get("trades"),
    }


def _bars_from_massive(rows: list[dict]) -> list[dict]:
    return [_normalize(massive_fields(row)) for row in rows if "t" in row]


def _bars_from_alpaca(rows: list[dict]) -> list[dict]:
    return [_normalize(alpaca_fields(row)) for row in rows if "t" in row]


def write_absent(docs_path: Path, con) -> None:
    docs_path.parent.mkdir(parents=True, exist_ok=True)
    docs_path.write_text("# Alpaca probe\n\nbar_mode: massive\n\nno Alpaca keys\n")
    meta_set(con, "bar_mode", "massive")


def run_probe(con, massive: MassiveClient, alpaca: AlpacaClient, docs_path: Path) -> int:
    rate_headers: dict[str, str] = {}
    previous = alpaca.on_call

    def collect(source, result):
        if previous is not None:
            previous(source, result)
        if source == "alpaca":
            for key, value in result.headers.items():
                if key.lower().startswith("x-ratelimit"):
                    rate_headers[key] = value

    alpaca.on_call = collect
    result, listed = massive.list_expiry(
        PROBE_UNDERLYING, PROBE_EXPIRY, PROBE_AS_OF, expired=True
    )
    if not result.ok:
        docs_path.parent.mkdir(parents=True, exist_ok=True)
        docs_path.write_text(
            f"# Alpaca probe\n\nbar_mode: massive\n\nlisting status: {result.status_code}\n"
        )
        meta_set(con, "bar_mode", "massive")
        return 1
    standard, _dropped = keep_standard(listed, PROBE_UNDERLYING)
    standard.sort(key=lambda row: (float(row["strike_price"]), row["ticker"]))
    chosen = [row["ticker"] for row in standard[:100]]
    alpaca_result, grouped, pages = alpaca.option_bars(chosen, PROBE_START, PROBE_END)
    status = None if alpaca_result is None else alpaca_result.status_code
    alpaca_norm = {symbol: _bars_from_alpaca(bars) for symbol, bars in grouped.items()}
    symbols_returned = len(alpaca_norm)
    symbols_with_bars = sum(1 for bars in alpaca_norm.values() if bars)
    sample = chosen[:20]
    massive_norm: dict[str, list[dict]] = {}
    for contract in sample:
        bar_result, bars = massive.option_bars(contract, PROBE_START, PROBE_END)
        if bar_result.ok:
            symbol = contract[2:] if contract.startswith("O:") else contract
            massive_norm[symbol] = _bars_from_massive(bars)
    # Alpaca keys are unprefixed. Compare on that symbol.
    alpaca_sample = {
        symbol: alpaca_norm.get(symbol, [])
        for symbol in (item[2:] if item.startswith("O:") else item for item in sample)
    }
    stats = compare(alpaca_sample, massive_norm)
    days = stats["contract_days"]

    def share(matched: int) -> str:
        if days <= 0:
            return "n/a"
        return f"{matched / days:.4f}"
    earliest = []
    for symbol in EARLY_SYMBOLS:
        expiry = occ_expiry(symbol)
        end = expiry - timedelta(days=1)
        start = expiry - timedelta(days=100)
        early_result, early_bars, _pages = alpaca.option_bars([symbol], start, end)
        parsed = _bars_from_alpaca(early_bars.get(symbol, []))
        if not early_result or not early_result.ok or not parsed:
            earliest.append(f"{symbol}: none")
        else:
            earliest.append(f"{symbol}: {min(row['date'] for row in parsed).isoformat()}")
    mode = "massive"
    if alpaca_result is not None and alpaca_result.ok:
        mode = verdict(
            symbols_with_bars,
            stats["contract_days"],
            stats["volume_ok"],
            stats["close_ok"],
        )
    meta_set(con, "bar_mode", mode)
    header_lines = [f"{key}: {value}" for key, value in sorted(rate_headers.items())] or ["none"]
    docs_path.parent.mkdir(parents=True, exist_ok=True)
    docs_path.write_text(
        "\n".join(
            [
                "# Alpaca probe",
                "",
                f"bar_mode: {mode}",
                "",
                "## Test 1",
                f"status: {status}",
                f"symbols_returned: {symbols_returned}",
                f"symbols_with_bars: {symbols_with_bars}",
                f"bars_returned: {sum(len(bars) for bars in alpaca_norm.values())}",
                f"pages: {pages}",
                "",
                "## Test 2",
                f"contract_days: {days}",
                f"volume_exact: {stats['volume_ok']}",
                f"volume_share: {share(stats['volume_ok'])}",
                f"close_within_1_cent: {stats['close_ok']}",
                f"close_share: {share(stats['close_ok'])}",
                f"trades_exact: {stats['trades_ok']}",
                f"trades_share: {share(stats['trades_ok'])}",
                f"largest_volume_diff: {stats['max_volume']}",
                f"largest_close_diff: {stats['max_close']}",
                f"largest_trades_diff: {stats['max_trades']}",
                "",
                "## Test 3",
                *earliest,
                "",
                "## Rate limit headers",
                *header_lines,
                "",
            ]
        )
    )
    return 0 if mode else 1


def main() -> int:
    load_dotenv(ROOT / ".env")
    con = connect(PANEL_DB)
    docs = DOCS_DIR / "probe_alpaca.md"
    try:
        key_id = os.getenv("ALPACA_API_KEY_ID")
        secret = os.getenv("ALPACA_API_SECRET_KEY")
        if not key_id or not secret:
            write_absent(docs, con)
            return 0
        polygon = os.getenv("POLYGON_API_KEY")
        if not polygon:
            print("POLYGON_API_KEY is missing")
            return 1

        def on_call(source, result):
            log_call(con, source, result.url, result.status_code, result.elapsed_ms)

        massive = MassiveClient(polygon, on_call=on_call)
        alpaca = AlpacaClient(key_id, secret, on_call=on_call)
        return run_probe(con, massive, alpaca, docs)
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
