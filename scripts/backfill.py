#!/usr/bin/env python3
"""
Pull options OHLCV history from Polygon.

Per-contract gap fill for the days a contract was 14–60 DTE. The chain list
includes expired contracts, then each session keeps the strikes nearest that
day's traded close. A name is listed from the start of the window until one
run has stored a chain_listing row, and only after every selected contract
returned 200. Later runs list from the earlier of the oldest expiry that still
has a gap and 14 days after that run. A successful response records one
checked range. The last two sessions stay open until a bar is stored. 403
leaves the gap. Same-day 403 retries once through the previous NYSE session.

``--probe`` lists the full window and accepts the call only when a returned
contract expires before the run date. ``--count-only`` lists every name and
logs how many contracts would be fetched, without requesting price bars.

Five API workers share the 5-calls-per-minute cap. One database thread commits
each response before it takes the next one.

Stock, VIX, and FRED refresh before the options workers. Stock history is
re-pulled when a recent adjusted close no longer matches. FRED is re-read for
a late print in the last few sessions.
"""

from __future__ import annotations

import argparse
import logging
import queue
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

import settings
from src.pull import (
    backfill_window_start,
    chain_listing_for,
    close_band,
    combine_market_quotes,
    contract_coverage,
    contracts_for_history,
    coverage_has_gap,
    fetch_fred_series,
    fetch_market_indices,
    fetch_ndx_members,
    fred_pull_start,
    get_db,
    last_trading_day,
    list_contracts_for_backfill,
    listing_expiry_floor,
    option_gap_from_dates,
    polygon_get,
    record_chain_listing,
    record_checked_range,
    refresh_stock_history,
    same_day_agg_retry_end,
    store_market_quotes,
    store_options,
    underlying_needs_fetch,
    vix_pull_start,
    window_closes,
    xnys_sessions,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("backfill")

API_WORKERS = 5


def format_progress(names_checked: int, names_total: int, ok: int, failed: int) -> str:
    """Names checked, plus Polygon calls that succeeded or failed."""
    pct = 0 if names_total == 0 else (100 * names_checked) // names_total
    return f"names {names_checked}/{names_total} ({pct}%), calls ok {ok}, failed {failed}"


@dataclass
class WriteJob:
    logs: list[tuple] = field(default_factory=list)
    store: bool = False
    underlying: str = ""
    contract: str = ""
    rows: list[dict] = field(default_factory=list)
    range_start: date | None = None
    range_end: date | None = None
    bar_dates: set[date] = field(default_factory=set)
    as_of: date | None = None
    chain_ticker: str = ""
    listed_from_expiry: date | None = None
    chain_run_end: date | None = None


@dataclass
class FetchResult:
    ok: bool
    contract: str
    status: int | None
    rows: list[dict]
    fetched_end: date | None
    job: WriteJob | None
    error: str | None = None


def writer_loop(jobs: queue.Queue, apply) -> None:
    """Apply each queued response fully before taking the next one."""
    while True:
        job = jobs.get()
        try:
            if job is None:
                return
            apply(job)
        finally:
            jobs.task_done()


def commit_response(con, job: WriteJob) -> None:
    """Commit one API response: bars, the checked range, and the call log."""
    con.execute("BEGIN TRANSACTION")
    try:
        if job.store:
            if job.rows:
                store_options(con, job.rows)
            if job.range_start is not None and job.range_end is not None:
                record_checked_range(
                    con,
                    job.underlying,
                    job.contract,
                    job.range_start,
                    job.range_end,
                    job.bar_dates,
                    as_of=job.as_of,
                )
        if (
            job.chain_ticker
            and job.listed_from_expiry is not None
            and job.chain_run_end is not None
        ):
            record_chain_listing(
                con, job.chain_ticker, job.listed_from_expiry, job.chain_run_end
            )
        for pulled_at, url, status_code, elapsed_ms in job.logs:
            con.execute(
                "INSERT INTO pull_log VALUES (?, ?, ?, ?)",
                [pulled_at, url, status_code, elapsed_ms],
            )
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception:
            log.debug("rollback failed", exc_info=True)
        raise


def _agg_url(contract_ticker: str, start, end) -> str:
    return (
        f"{settings.POLYGON_BASE}/v2/aggs/ticker/{contract_ticker}/range/1/day/"
        f"{start.isoformat()}/{end.isoformat()}"
    )


def _fetch_contract_aggs(ct: str, start, end, log_rows: list):
    """GET daily aggs; on same-day 403, retry once through the prior session."""
    params = {"adjusted": "true", "sort": "asc", "limit": 50000}
    r = polygon_get(_agg_url(ct, start, end), params, log_rows=log_rows)
    if r.status_code != 403:
        return r, end
    retry_end = same_day_agg_retry_end(end)
    if retry_end is None or retry_end < start:
        return r, end
    log.warning("%s 403 through %s; retrying through %s", ct, end, retry_end)
    r = polygon_get(_agg_url(ct, start, retry_end), params, log_rows=log_rows)
    return r, retry_end


def _bars_from_response(
    response, contract_ticker: str, underlying: str, contract: dict
) -> list[dict]:
    rows = []
    for bar in response.json().get("results", []) or []:
        ts = datetime.fromtimestamp(bar["t"] / 1000, tz=timezone.utc).date()
        rows.append(
            {
                "date": ts,
                "ticker": contract_ticker,
                "underlying": underlying,
                "strike": float(contract["strike_price"]),
                "expiry": contract["expiration_date"],
                "contract_type": contract["contract_type"],
                "open": bar.get("o"),
                "high": bar.get("h"),
                "low": bar.get("l"),
                "close": bar.get("c"),
                "volume": bar.get("v"),
                "vwap": bar.get("vw"),
                "transactions": int(bar.get("n", 0)),
            }
        )
    return rows


def _load_contract(
    underlying: str, contract: dict, start: date, gap_end: date, as_of: date
) -> FetchResult:
    """HTTP only. The caller queues the database write."""
    ct = contract["ticker"]
    logs: list[tuple] = []
    try:
        response, fetched_end = _fetch_contract_aggs(ct, start, gap_end, logs)
    except Exception as exc:
        job = WriteJob(logs=list(logs)) if logs else None
        return FetchResult(False, ct, None, [], None, job, error=str(exc))
    if not response.ok:
        return FetchResult(
            False,
            ct,
            response.status_code,
            [],
            fetched_end,
            WriteJob(logs=list(logs)),
        )
    try:
        rows = _bars_from_response(response, ct, underlying, contract)
    except Exception as exc:
        return FetchResult(
            False,
            ct,
            response.status_code,
            [],
            fetched_end,
            WriteJob(logs=list(logs)),
            error=str(exc),
        )
    bar_dates = {row["date"] for row in rows}
    return FetchResult(
        True,
        ct,
        response.status_code,
        rows,
        fetched_end,
        WriteJob(
            logs=list(logs),
            store=True,
            underlying=underlying,
            contract=ct,
            rows=rows,
            range_start=start,
            range_end=fetched_end,
            bar_dates=bar_dates,
            as_of=as_of,
        ),
    )


def _serve_writes(jobs: queue.Queue, writer_con) -> None:
    def apply(job: WriteJob) -> None:
        try:
            commit_response(writer_con, job)
        except Exception:
            log.exception("DB write failed for %s", job.contract or "call log")

    try:
        writer_loop(jobs, apply)
    finally:
        writer_con.close()


def _pull_underlying_and_market(con, tickers, full_start, end, sessions) -> None:
    names = list(dict.fromkeys([*tickers, settings.UNIVERSE_TICKER]))
    refresh_stock_history(con, names, full_start, end)
    vix_start = vix_pull_start(con, end, full_start)
    fred_start = fred_pull_start(con, end, full_start, sessions)
    if vix_start is None and fred_start is None:
        log.info("Market series caught up through %s", end)
        return
    if vix_start is not None:
        log.info("Pulling VIX %s to %s", vix_start, end)
        mkt = fetch_market_indices(vix_start.isoformat(), end.isoformat())
    else:
        mkt = None
    if fred_start is not None:
        log.info("Pulling FRED %s to %s", fred_start, end)
        fred = fetch_fred_series(fred_start.isoformat(), end.isoformat())
    else:
        fred = None
    store_market_quotes(con, combine_market_quotes(mkt, fred))


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backfill option history from Polygon.")
    parser.add_argument(
        "--probe",
        action="store_true",
        help=(
            "One full-window listing page. Accepted only if a returned contract "
            "expires before the run date."
        ),
    )
    parser.add_argument(
        "--count-only",
        action="store_true",
        help="List each chain and log how many contracts would be fetched. No price bars.",
    )
    parser.add_argument(
        "--ticker",
        action="append",
        default=None,
        help="Limit the run to this underlying. Repeat to add names.",
    )
    return parser.parse_args(argv)


def _chain_request(
    con,
    ticker: str,
    full_start: date,
    end: date,
    sessions: list[date],
    *,
    full_window: bool = False,
):
    """Closes, coverage, expiry floor, and strike band for one listing call."""
    closes = window_closes(con, ticker, full_start, end)
    band = close_band(closes)
    if band is None:
        return None
    coverage = contract_coverage(con, ticker)
    if full_window:
        floor = full_start + timedelta(days=settings.MIN_DTE)
    else:
        completed = chain_listing_for(con, ticker)
        listed_run_end = completed[1] if completed else None
        floor = listing_expiry_floor(
            coverage,
            end,
            full_start=full_start,
            sessions=sessions,
            listed_run_end=listed_run_end,
        )
    low, high = band
    log.info("%s: list expiries from %s, raw closes %.2f..%.2f", ticker, floor, low, high)
    return closes, coverage, floor, low, high


def _store_logs(con, logs: list[tuple]) -> None:
    for pulled_at, url, status_code, elapsed_ms in logs:
        con.execute(
            "INSERT INTO pull_log VALUES (?, ?, ?, ?)",
            [pulled_at, url, status_code, elapsed_ms],
        )


def _list_name(
    con,
    ticker,
    full_start,
    end,
    sessions,
    *,
    max_pages: int | None = None,
    full_window: bool = False,
):
    prepared = _chain_request(
        con, ticker, full_start, end, sessions, full_window=full_window
    )
    if prepared is None:
        return None
    closes, _coverage, floor, low, high = prepared
    listed = list_contracts_for_backfill(
        ticker,
        full_start,
        end,
        low,
        high,
        expiry_gte=floor,
        max_pages=max_pages,
    )
    _store_logs(con, listed.logs)
    selected = (
        contracts_for_history(listed.contracts, closes, full_start, end) if listed.ok else []
    )
    return listed, selected


def _expires_before(contract: dict, end: date) -> bool:
    raw = contract.get("expiration_date")
    if not raw:
        return False
    try:
        expiry = datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()
    except ValueError:
        return False
    return expiry < end


def _probe(con, tickers, full_start, end, sessions) -> int:
    ticker = tickers[0]
    floor = full_start + timedelta(days=settings.MIN_DTE)
    log.info(
        "Probe listing for %s with expired=true, expiries from %s, first page only",
        ticker,
        floor,
    )
    result = _list_name(
        con, ticker, full_start, end, sessions, max_pages=1, full_window=True
    )
    if result is None:
        log.error("No raw closes for %s; the listing was not called", ticker)
        return 1
    listed, selected = result
    expired = [row for row in listed.contracts if _expires_before(row, end)]
    log.info(
        "Probe %s: status %s, %d contracts on the first page, %d expire before %s",
        ticker,
        listed.status_code,
        len(listed.contracts),
        len(expired),
        end,
    )
    if not listed.ok:
        log.error(
            "Listing was rejected (%s). expired=true may be blocked on this tier.",
            listed.status_code,
        )
        return 1
    if not expired:
        log.error(
            "No returned contract expires before %s. expired=true was not confirmed.",
            end,
        )
        return 1
    log.info("expired=true was accepted for %s", ticker)
    return 0


def _count_listings(con, tickers, full_start, end, sessions) -> int:
    listed_total = 0
    fetch_total = 0
    calls = 0
    for index, ticker in enumerate(tickers, start=1):
        log.info("Ticker %d/%d: %s", index, len(tickers), ticker)
        result = _list_name(con, ticker, full_start, end, sessions)
        if result is None:
            log.warning("No raw closes for %s", ticker)
            continue
        listed, selected = result
        calls += len(listed.logs)
        if not listed.ok:
            log.error("%s: listing failed with %s. Stopping.", ticker, listed.status_code)
            return 1
        listed_total += len(listed.contracts)
        fetch_total += len(selected)
        log.info(
            "%s: listed %d contracts in %d calls, would fetch %d",
            ticker,
            len(listed.contracts),
            len(listed.logs),
            len(selected),
        )
    log.info(
        "count-only: %d names, %d listing calls, %d contracts listed, %d contracts to fetch",
        len(tickers),
        calls,
        listed_total,
        fetch_total,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    end = last_trading_day()
    full_start = backfill_window_start(end)
    sessions = xnys_sessions(full_start, end)
    tickers = args.ticker or fetch_ndx_members()
    con = get_db()
    if args.probe or args.count_only:
        try:
            refresh_stock_history(con, list(dict.fromkeys(tickers)), full_start, end)
            if args.probe:
                return _probe(con, tickers, full_start, end, sessions)
            return _count_listings(con, tickers, full_start, end, sessions)
        finally:
            con.close()
    names_total = len(tickers)
    names_checked = 0
    calls_ok = 0
    calls_failed = 0

    def report() -> None:
        log.info("%s", format_progress(names_checked, names_total, calls_ok, calls_failed))

    log.info("Backfill %s to %s for %d tickers", full_start, end, names_total)
    report()
    _pull_underlying_and_market(con, tickers, full_start, end, sessions)

    jobs: queue.Queue = queue.Queue()
    writer_con = con.cursor()
    writer = threading.Thread(
        target=_serve_writes,
        args=(jobs, writer_con),
        name="backfill-db",
        daemon=False,
    )
    writer.start()
    try:
        with ThreadPoolExecutor(max_workers=API_WORKERS) as executor:
            pending: dict[int, object] = {}
            pending_closes: dict[int, dict[date, float]] = {}
            pending_floors: dict[int, date] = {}

            def submit_list(index: int) -> None:
                if index in pending:
                    return
                prepared = _chain_request(con, tickers[index], full_start, end, sessions)
                if prepared is None:
                    return
                closes, _coverage, floor, low, high = prepared
                pending_closes[index] = closes
                pending_floors[index] = floor
                pending[index] = executor.submit(
                    list_contracts_for_backfill,
                    tickers[index],
                    full_start,
                    end,
                    low,
                    high,
                    expiry_gte=floor,
                )

            for i, ticker in enumerate(tickers):
                log.info("Ticker %d/%d: %s", i + 1, names_total, ticker)
                coverage = contract_coverage(con, ticker)
                if (
                    i not in pending
                    and chain_listing_for(con, ticker) is not None
                    and not coverage_has_gap(
                        coverage, end, full_start=full_start, sessions=sessions
                    )
                ):
                    log.info("ticker %s: skip (no missing sessions)", ticker)
                    names_checked += 1
                    report()
                    continue

                for j in range(i + 1, names_total):
                    if j in pending:
                        break
                    if chain_listing_for(con, tickers[j]) is None or underlying_needs_fetch(
                        con, tickers[j], end, full_start=full_start, sessions=sessions
                    ):
                        submit_list(j)
                        break

                fut = pending.pop(i, None)
                closes = pending_closes.pop(i, None)
                floor = pending_floors.pop(i, None)
                if fut is None:
                    prepared = _chain_request(con, ticker, full_start, end, sessions)
                    if prepared is None:
                        log.warning("No raw closes for %s; skipping the chain", ticker)
                        names_checked += 1
                        report()
                        continue
                    closes, _coverage, floor, low, high = prepared
                    fut = executor.submit(
                        list_contracts_for_backfill,
                        ticker,
                        full_start,
                        end,
                        low,
                        high,
                        expiry_gte=floor,
                    )
                try:
                    listed = fut.result()
                except Exception as exc:
                    log.error("Contract list failed for %s: %s", ticker, exc)
                    calls_failed += 1
                    names_checked += 1
                    report()
                    continue

                if listed.logs:
                    jobs.put(WriteJob(logs=list(listed.logs)))
                if listed.called:
                    if listed.ok:
                        calls_ok += 1
                    else:
                        log.error(
                            "Contract list failed for %s: %s", ticker, listed.status_code
                        )
                        calls_failed += 1
                    report()
                if listed.called and not listed.ok:
                    names_checked += 1
                    report()
                    continue

                fetch_futs = []
                all_fetched_ok = True
                for contract in contracts_for_history(
                    listed.contracts, closes or {}, full_start, end
                ):
                    ct = contract["ticker"]
                    known = coverage.get(ct)
                    gap = option_gap_from_dates(
                        known.stored if known else set(),
                        end,
                        full_start=full_start,
                        expiry=contract.get("expiration_date"),
                        sessions=sessions,
                        checked_from=known.checked_from if known else None,
                        checked_to=known.checked_to if known else None,
                        empty=known.empty if known else set(),
                    )
                    if gap is None:
                        log.info("  %s: skip", ct)
                        continue
                    start, gap_end = gap
                    log.info("  %s: %s..%s", ct, start, gap_end)
                    fetch_futs.append(
                        executor.submit(_load_contract, ticker, contract, start, gap_end, end)
                    )

                for done in as_completed(fetch_futs):
                    result = done.result()
                    if result.job is not None:
                        jobs.put(result.job)
                    if result.ok:
                        calls_ok += 1
                        if result.rows:
                            log.info("  %s: %d bars", result.contract, len(result.rows))
                        else:
                            log.info(
                                "  %s: 0 bars, checked %s..%s",
                                result.contract,
                                result.job.range_start if result.job else "",
                                result.fetched_end,
                            )
                    else:
                        all_fetched_ok = False
                        calls_failed += 1
                        if result.error:
                            log.warning("Failed %s: %s", result.contract, result.error)
                        else:
                            log.warning("Failed %s: %s", result.contract, result.status)
                    report()

                if listed.ok and all_fetched_ok and floor is not None:
                    jobs.put(
                        WriteJob(
                            chain_ticker=ticker,
                            listed_from_expiry=floor,
                            chain_run_end=end,
                        )
                    )
                names_checked += 1
                report()

        jobs.join()
    finally:
        jobs.put(None)
        writer.join()
        con.close()
    log.info("Backfill complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
