#!/usr/bin/env python3
"""Point-in-time options dump from Polygon REST to JSON. No database."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

POLYGON_BASE = "https://api.polygon.io"
MIN_CALL_INTERVAL = 12.5
MAX_TRIES = 4
RETRY_429_SLEEP = 60.0
NY = ZoneInfo("America/New_York")

WINDOW_START = date(2026, 4, 1)
WINDOW_END = date(2026, 11, 6)
STOCK_START = date(2026, 1, 2)
STOCK_END = date(2026, 11, 6)
SPLITS_GTE = date(2025, 10, 1)
DIVIDENDS_GTE = date(2025, 10, 1)

DEFAULT_TICKERS = [
    "NVDA",
    "AMD",
    "AVGO",
    "MU",
    "MRVL",
    "ORCL",
    "CRWV",
    "SMH",
    "QQQ",
    "META",
    "GOOGL",
    "AMZN",
    "MSFT",
    "AAPL",
    "INTC",
]
EXPIRIES = [
    date(2026, 4, 17),
    date(2026, 5, 15),
    date(2026, 6, 18),
    date(2026, 7, 17),
    date(2026, 8, 21),
    date(2026, 9, 18),
    date(2026, 10, 16),
    date(2026, 11, 20),
    date(2026, 12, 18),
    date(2027, 1, 15),
]
GRID_RULE = (
    "standard OCC ticker O:{T}YYMMDD[CP]strike and shares_per_contract=100; "
    "targets 0.80*S_lo*1.05^j up to 1.20*S_hi; nearest listed strike; "
    "calls+puts in [0.90*S_lo, 1.10*S_hi]; puts only below; calls only above"
)

EXPORTS_DIR = ROOT / "exports"
PIT_DIR = EXPORTS_DIR / "pit"
MERGED_PATH = EXPORTS_DIR / "footprint_pit_20261106.json"


def iso(d: date) -> str:
    return d.isoformat()


def bar_date(ms: int) -> str:
    dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone(NY)
    return dt.date().isoformat()


def strip_api_key(url: str) -> str:
    parsed = urlparse(url)
    kept = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k != "apiKey"]
    return urlunparse(parsed._replace(query=urlencode(kept)))


def redact(text: str, api_key: str) -> str:
    if not api_key:
        return text
    return text.replace(api_key, "[REDACTED]")


def format_eta(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m {secs:02d}s"


def git_commit_short() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return out.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def backfill_is_running() -> bool:
    proc = subprocess.run(
        ["pgrep", "-f", "scripts/backfill.py"],
        capture_output=True,
        text=True,
    )
    pids = [p for p in proc.stdout.split() if p.strip()]
    return proc.returncode == 0 and bool(pids)


def xnys_session_count(start: date, end: date) -> int:
    cal = xcals.get_calendar("XNYS")
    sessions = cal.sessions_in_range(start.isoformat(), end.isoformat())
    return int(len(sessions))


class PolygonClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {api_key}"
        self.last_call_mono = 0.0
        self.call_count = 0
        self.errors: list[dict] = []

    def _record_error(self, endpoint: str, status, message: str) -> None:
        self.errors.append(
            {
                "endpoint": redact(strip_api_key(endpoint), self.api_key),
                "status": status,
                "message": redact(str(message), self.api_key)[:300],
            }
        )

    def get(self, url: str, params: dict | None = None) -> dict | None:
        url = strip_api_key(url)
        endpoint = url
        if params:
            endpoint = f"{url}?{urlencode(params)}"
        endpoint = redact(strip_api_key(endpoint), self.api_key)

        for attempt in range(MAX_TRIES):
            elapsed = time.monotonic() - self.last_call_mono
            if self.last_call_mono and elapsed < MIN_CALL_INTERVAL:
                time.sleep(MIN_CALL_INTERVAL - elapsed)
            self.last_call_mono = time.monotonic()
            self.call_count += 1
            try:
                response = self.session.get(url, params=params, timeout=60)
            except requests.RequestException as exc:
                self._record_error(endpoint, None, exc)
                print(f"  request error {endpoint}: {redact(str(exc), self.api_key)}")
                return None
            if response.status_code == 429:
                if attempt < MAX_TRIES - 1:
                    print(f"  429 on {endpoint}; waiting {RETRY_429_SLEEP:.0f}s")
                    time.sleep(RETRY_429_SLEEP)
                    continue
                self._record_error(endpoint, 429, response.text)
                print(f"  429 giving up {endpoint}")
                return None
            if not response.ok:
                self._record_error(endpoint, response.status_code, response.text)
                print(f"  HTTP {response.status_code} {endpoint}")
                return None
            try:
                return response.json()
            except ValueError as exc:
                self._record_error(endpoint, response.status_code, exc)
                return None
        return None

    def get_path(self, path: str, params: dict | None = None) -> dict | None:
        return self.get(f"{POLYGON_BASE}{path}", params)

    def collect_results(self, path: str, params: dict | None = None) -> list:
        payload = self.get_path(path, params)
        if payload is None:
            return []
        rows = list(payload.get("results") or [])
        next_url = payload.get("next_url")
        while next_url:
            payload = self.get(next_url)
            if payload is None:
                break
            rows.extend(payload.get("results") or [])
            next_url = payload.get("next_url")
        return rows


def expiry_span(expiry: date) -> tuple[date, date]:
    start = max(WINDOW_START, expiry - timedelta(days=100))
    end = min(WINDOW_END, expiry - timedelta(days=1))
    return start, end


def stock_close_range(stock: dict, span_start: date, span_end: date) -> tuple[float, float] | None:
    closes = []
    for d_str, close in zip(stock["d"], stock["c"]):
        d = date.fromisoformat(d_str)
        if span_start <= d <= span_end and close is not None:
            closes.append(float(close))
    if not closes:
        return None
    return min(closes), max(closes)


def parse_stock_aggs(results: list) -> dict:
    out = {"d": [], "o": [], "h": [], "l": [], "c": [], "v": [], "vw": []}
    for bar in results:
        out["d"].append(bar_date(bar["t"]))
        out["o"].append(bar.get("o"))
        out["h"].append(bar.get("h"))
        out["l"].append(bar.get("l"))
        out["c"].append(bar.get("c"))
        out["v"].append(bar.get("v"))
        out["vw"].append(bar.get("vw"))
    return out


def parse_contract_aggs(results: list) -> dict:
    out = {"d": [], "c": [], "v": [], "vw": [], "n": []}
    for bar in results:
        out["d"].append(bar_date(bar["t"]))
        out["c"].append(bar.get("c"))
        out["v"].append(bar.get("v"))
        out["vw"].append(bar.get("vw"))
        out["n"].append(bar.get("n"))
    return out


def strike_targets(s_lo: float, s_hi: float) -> list[float]:
    targets = []
    j = 0
    ceiling = 1.20 * s_hi
    while True:
        target = 0.80 * s_lo * (1.05**j)
        if target > ceiling:
            break
        targets.append(target)
        j += 1
        if j > 200:
            break
    return targets


def nearest_strike(target: float, listed: list[float]) -> float:
    return min(listed, key=lambda k: (abs(k - target), k))


def allowed_types(strike: float, s_lo: float, s_hi: float) -> list[str]:
    lo = 0.90 * s_lo
    hi = 1.10 * s_hi
    if lo <= strike <= hi:
        return ["call", "put"]
    if strike < lo:
        return ["put"]
    return ["call"]


def is_standard_contract(ct: str, underlying: str) -> bool:
    return bool(re.fullmatch(rf"O:{re.escape(underlying)}\d{{6}}[CP]\d{{8}}", ct or ""))


def keep_standard_contracts(listed: list[dict], underlying: str) -> tuple[list[dict], int]:
    standard = []
    dropped = 0
    for row in listed:
        shares = row.get("shares_per_contract")
        ct = row.get("ticker") or ""
        if not is_standard_contract(ct, underlying) or shares is None or float(shares) != 100:
            dropped += 1
            continue
        standard.append(row)
    return standard, dropped


def select_contracts(listed: list[dict], s_lo: float, s_hi: float) -> list[dict]:
    strikes = sorted({float(r["strike_price"]) for r in listed})
    if not strikes:
        return []
    chosen_k = []
    seen = set()
    for target in strike_targets(s_lo, s_hi):
        k = nearest_strike(target, strikes)
        if k not in seen:
            seen.add(k)
            chosen_k.append(k)
    by_key = {}
    for row in listed:
        key = (float(row["strike_price"]), row.get("contract_type"))
        by_key.setdefault(key, row)
    selected = []
    for k in chosen_k:
        for ctype in allowed_types(k, s_lo, s_hi):
            row = by_key.get((k, ctype))
            if row is None:
                continue
            selected.append(row)
    return selected


def reuse_index(existing: dict | None) -> dict:
    index = {}
    if not existing:
        return index
    for row in existing.get("contracts") or []:
        if row.get("status") != "ok":
            continue
        span = row.get("span") or []
        if len(span) != 2:
            continue
        index[(row.get("ct"), span[0], span[1])] = row
    return index


def load_existing_ticker(ticker: str) -> dict | None:
    path = PIT_DIR / f"{ticker}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())


def list_expiry_contracts(client: PolygonClient, ticker: str, expiry: date, span_end: date, s_lo: float, s_hi: float) -> list[dict]:
    params = {
        "underlying_ticker": ticker,
        "expiration_date": iso(expiry),
        "as_of": iso(span_end),
        "strike_price.gte": 0.78 * s_lo,
        "strike_price.lte": 1.22 * s_hi,
        "limit": 1000,
    }
    expired = expiry < date.today()
    if expired:
        params["expired"] = "true"
    rows = client.collect_results("/v3/reference/options/contracts", params)
    if expired and not rows:
        retry_params = dict(params)
        retry_params.pop("expired", None)
        rows = client.collect_results("/v3/reference/options/contracts", retry_params)
    return rows


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n")
    tmp.replace(path)


def dump_ticker(client: PolygonClient, ticker: str, is_first_pulled: bool) -> dict | None:
    print(f"\n=== {ticker} ===")
    calls_before = client.call_count
    errors_before = len(client.errors)
    existing = load_existing_ticker(ticker)
    reused_by_key = reuse_index(existing)

    stock_payload = client.get_path(
        f"/v2/aggs/ticker/{ticker}/range/1/day/{iso(STOCK_START)}/{iso(STOCK_END)}",
        {"adjusted": "false", "sort": "asc", "limit": 50000},
    )
    stock = parse_stock_aggs((stock_payload or {}).get("results") or [])
    splits = client.collect_results(
        "/v3/reference/splits",
        {"ticker": ticker, "execution_date.gte": iso(SPLITS_GTE)},
    )
    dividends = client.collect_results(
        "/v3/reference/dividends",
        {"ticker": ticker, "ex_dividend_date.gte": iso(DIVIDENDS_GTE)},
    )

    expiries_meta = []
    selected_rows: list[tuple[dict, date, date, str]] = []
    for expiry in EXPIRIES:
        span_start, span_end = expiry_span(expiry)
        empty_meta = {
            "E": iso(expiry),
            "span": [iso(span_start), iso(span_end)],
            "S_lo": None,
            "S_hi": None,
            "listed": 0,
            "selected": 0,
            "dropped_nonstandard": 0,
        }
        if span_start > span_end:
            expiries_meta.append(empty_meta)
            continue
        closes = stock_close_range(stock, span_start, span_end)
        if closes is None:
            client._record_error(
                f"stock-span {ticker} {iso(expiry)}",
                None,
                "no stock closes in expiry span",
            )
            print(f"  {iso(expiry)}: no stock closes in span {iso(span_start)}..{iso(span_end)}")
            expiries_meta.append(empty_meta)
            continue
        s_lo, s_hi = closes
        listed = list_expiry_contracts(client, ticker, expiry, span_end, s_lo, s_hi)
        standard, dropped = keep_standard_contracts(listed, ticker)
        selected = select_contracts(standard, s_lo, s_hi)
        expiries_meta.append(
            {
                "E": iso(expiry),
                "span": [iso(span_start), iso(span_end)],
                "S_lo": s_lo,
                "S_hi": s_hi,
                "listed": len(listed),
                "selected": len(selected),
                "dropped_nonstandard": dropped,
            }
        )
        for row in selected:
            selected_rows.append((row, span_start, span_end, iso(expiry)))

    to_pull = []
    contracts_out = []
    reused_n = 0
    for row, span_start, span_end, expiry_s in selected_rows:
        key = (row["ticker"], iso(span_start), iso(span_end))
        cached = reused_by_key.get(key)
        if cached is not None:
            contracts_out.append(cached)
            reused_n += 1
        else:
            to_pull.append((row, span_start, span_end, expiry_s, len(contracts_out)))
            contracts_out.append(None)

    if existing is not None and not to_pull:
        print(f"skip {ticker}: nothing left to pull ({reused_n} reusable)")
        return existing

    eta = format_eta(len(to_pull) * MIN_CALL_INTERVAL)
    print(
        f"  {ticker}: {len(selected_rows)} contracts selected, "
        f"{reused_n} reused, {len(to_pull)} agg calls needed, ETA {eta}"
    )

    for row, span_start, span_end, expiry_s, idx in to_pull:
        ct = row["ticker"]
        path = f"/v2/aggs/ticker/{ct}/range/1/day/{iso(span_start)}/{iso(span_end)}"
        payload = client.get_path(path, {"adjusted": "false", "sort": "asc", "limit": 50000})
        if payload is None:
            status = "error"
            bars = {"d": [], "c": [], "v": [], "vw": [], "n": []}
        else:
            results = payload.get("results") or []
            if not results:
                status = "empty"
                bars = {"d": [], "c": [], "v": [], "vw": [], "n": []}
            else:
                status = "ok"
                bars = parse_contract_aggs(results)
        contracts_out[idx] = {
            "ct": ct,
            "type": row.get("contract_type"),
            "K": float(row["strike_price"]),
            "E": expiry_s,
            "span": [iso(span_start), iso(span_end)],
            "status": status,
            "bars": bars,
        }

    if is_first_pulled:
        today = date.today()
        for meta in expiries_meta:
            expiry = date.fromisoformat(meta["E"])
            if expiry >= today or meta["selected"] == 0:
                continue
            ok_any = any(
                c["E"] == meta["E"] and c["status"] == "ok" for c in contracts_out
            )
            if not ok_any:
                print(
                    f"First ticker {ticker}: no bars for any contract of expired expiry "
                    f"{meta['E']} (plan limitation). Stopping."
                )
                return None

    ok_n = sum(1 for c in contracts_out if c["status"] == "ok")
    empty_n = sum(1 for c in contracts_out if c["status"] == "empty")
    ticker_errors = client.errors[errors_before:]
    payload = {
        "ticker": ticker,
        "stock": stock,
        "splits": splits,
        "dividends": dividends,
        "expiries": expiries_meta,
        "contracts": contracts_out,
        "summary": {
            "calls": client.call_count - calls_before,
            "contracts_ok": ok_n,
            "empty": empty_n,
            "reused": reused_n,
            "errors": ticker_errors,
            "stock_sessions": len(stock["d"]),
            "xnys_sessions": xnys_session_count(STOCK_START, STOCK_END),
        },
    }
    write_json(PIT_DIR / f"{ticker}.json", payload)
    print(
        f"  wrote {PIT_DIR / f'{ticker}.json'}  "
        f"ok={ok_n} empty={empty_n} errors={len(ticker_errors)} "
        f"stock_sessions={payload['summary']['stock_sessions']}"
    )
    print(json.dumps(payload["summary"], indent=2, default=str))
    return payload


def endpoint_templates() -> list[dict]:
    return [
        {
            "path": "/v2/aggs/ticker/{T}/range/1/day/2026-01-02/2026-11-06",
            "params": {"adjusted": "false", "sort": "asc", "limit": 50000},
        },
        {
            "path": "/v3/reference/splits",
            "params": {"ticker": "{T}", "execution_date.gte": "2025-10-01"},
        },
        {
            "path": "/v3/reference/dividends",
            "params": {"ticker": "{T}", "ex_dividend_date.gte": "2025-10-01"},
        },
        {
            "path": "/v3/reference/options/contracts",
            "params": {
                "underlying_ticker": "{T}",
                "expiration_date": "{E}",
                "as_of": "{span_end}",
                "strike_price.gte": "0.78*S_lo",
                "strike_price.lte": "1.22*S_hi",
                "limit": 1000,
                "expired": "true if E < today",
            },
        },
        {
            "path": "/v2/aggs/ticker/{contract}/range/1/day/{span_start}/{span_end}",
            "params": {"adjusted": "false", "sort": "asc", "limit": 50000},
        },
    ]


def merge_ticker_files(tickers: list[str], total_calls: int, errors: list[dict]) -> None:
    done = []
    missing = []
    payloads = []
    for ticker in tickers:
        path = PIT_DIR / f"{ticker}.json"
        if path.exists():
            payloads.append(json.loads(path.read_text()))
            done.append(ticker)
        else:
            missing.append(ticker)
    merged = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "git_commit": git_commit_short(),
            "window": [iso(WINDOW_START), iso(WINDOW_END)],
            "stock_range": [iso(STOCK_START), iso(STOCK_END)],
            "expiries": [iso(e) for e in EXPIRIES],
            "grid_rule": GRID_RULE,
            "endpoints": endpoint_templates(),
            "tickers_done": done,
            "tickers_missing": missing,
            "total_calls": total_calls,
            "errors": errors,
        },
        "tickers": payloads,
    }
    write_json(MERGED_PATH, merged)
    print(f"\nMerged {len(done)} tickers -> {MERGED_PATH}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Point-in-time Polygon options dump to JSON")
    parser.add_argument(
        "--tickers",
        nargs="+",
        default=DEFAULT_TICKERS,
        help="Tickers to dump (default: full 15-name list)",
    )
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    if backfill_is_running():
        print("backfill is running on the same API key — stop it or wait")
        return 1

    api_key = os.getenv("POLYGON_API_KEY")
    if not api_key:
        print("POLYGON_API_KEY missing from .env")
        return 1

    args = parse_args()
    tickers = [t.strip().upper() for t in args.tickers]
    client = PolygonClient(api_key)
    first_pulled = True

    for ticker in tickers:
        payload = dump_ticker(client, ticker, is_first_pulled=first_pulled)
        first_pulled = False
        if payload is None:
            return 2

    if tickers == DEFAULT_TICKERS:
        merge_ticker_files(tickers, client.call_count, client.errors)
    return 0


if __name__ == "__main__":
    sys.exit(main())
