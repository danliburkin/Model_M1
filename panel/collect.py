"""Pull the point-in-time panel, then export and report. One cycle or a refresh loop."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from datetime import date, datetime, timedelta
from datetime import time as clock_time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from panel.alpaca import AlpacaClient
from panel.bars import alpaca_fields, in_span, massive_fields
from panel.calendar import (
    NY,
    last_session_before,
    session_table_rows,
    sessions_after,
    today_ny,
    window_start_for,
    xnys_sessions,
)
from panel.const import (
    ALPACA_BATCH,
    HOLDOUT_START,
    MIN_ALPACA_INTERVAL,
    MIN_MASSIVE_INTERVAL,
    UNIVERSE_AS_OF,
)
from panel.db import (
    DOCS_DIR,
    EXPORTS_PIT,
    MEMBERS_PATH,
    PANEL_DB,
    RESEARCH_DB,
    connect,
    log_call,
    meta_get,
    meta_set,
    meta_set_once,
)
from panel.export import export_research
from panel.jobs import ensure, mark, payload_of, runnable
from panel.massive import MassiveClient
from panel.pit import covered_bars, load_ticker
from panel.report import write_report
from panel.select import (
    close_range,
    keep_standard,
    oldest_first,
    plan_underlying,
    select_contracts,
    selection_band,
    universe_names,
)
from panel.store import action_record, actions, expiry_plan, option_bars, sessions, stock_bars
from panel.store import contracts as store_contracts


def format_eta(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m {secs:02d}s"


def job_call(job) -> tuple[int, float]:
    if job.kind == "actions":
        return 2, 2 * MIN_MASSIVE_INTERVAL
    if job.source == "alpaca":
        return 1, MIN_ALPACA_INTERVAL
    return 1, MIN_MASSIVE_INTERVAL


def announce(underlyings: list[str], plan_count: int, jobs: list) -> None:
    calls = sum(job_call(job)[0] for job in jobs)
    seconds = sum(job_call(job)[1] for job in jobs)
    print(f"underlyings: {len(underlyings)} {' '.join(underlyings)}")
    print(f"expiry plans: {plan_count}")
    print(f"jobs todo: {len(jobs)}")
    print(f"calls needed: {calls}")
    print(f"ETA: {format_eta(seconds)}")


def seconds_until_next(mode: str, window_end: date, now: datetime) -> float:
    step = 1 if mode == "alpaca" else 5
    upcoming = sessions_after(window_end, step)
    if len(upcoming) < step:
        return float(step * 24 * 3600)
    target = upcoming[step - 1]
    wake = datetime.combine(target + timedelta(days=1), clock_time(0, 5), tzinfo=NY)
    if now.tzinfo is None:
        now = now.replace(tzinfo=NY)
    else:
        now = now.astimezone(NY)
    return max(0.0, (wake - now).total_seconds())


def _closes(con, ticker: str) -> dict[date, float]:
    rows = con.execute(
        """
        SELECT date, close FROM stock_bar
        WHERE ticker = ? AND close IS NOT NULL
        """,
        [ticker],
    ).fetchall()
    return {row[0]: row[1] for row in rows}


def _splits(con, ticker: str) -> list[date]:
    rows = con.execute(
        """
        SELECT ex_date FROM corporate_action
        WHERE ticker = ? AND kind = 'split'
        """,
        [ticker],
    ).fetchall()
    return [row[0] for row in rows]


def _last_stock(con, ticker: str) -> date | None:
    return con.execute("SELECT MAX(date) FROM stock_bar WHERE ticker = ?", [ticker]).fetchone()[0]


def _last_bar(con, contract: str) -> date | None:
    return con.execute(
        "SELECT MAX(date) FROM option_bar WHERE contract = ?",
        [contract],
    ).fetchone()[0]


def _queue_bars(
    con, underlying, expiry, span_start, span_end, symbols: list[str], mode: str
) -> None:
    if not symbols:
        return
    batches = [symbols] if mode == "massive" else [
        symbols[offset : offset + ALPACA_BATCH]
        for offset in range(0, len(symbols), ALPACA_BATCH)
    ]
    if mode == "massive":
        batches = [[symbol] for symbol in symbols]
    for batch in batches:
        ensure(
            con,
            kind="bars",
            underlying=underlying,
            expiry=expiry,
            payload=json.dumps(batch),
            span_start=span_start,
            span_end=span_end,
            source=mode,
        )


def execute_stock(con, job, massive) -> None:
    result, bars = massive.stock_bars(job.underlying, job.span_start, job.span_end)
    if not result.ok:
        mark(con, job.job_id, "error", result.error or str(result.status_code))
        return
    rows = []
    for bar in bars:
        fields = massive_fields(bar)
        if in_span(fields["date"], job.span_start, job.span_end):
            fields["ticker"] = job.underlying
            rows.append(fields)
    if rows:
        stock_bars(con, rows)
    mark(con, job.job_id, "ok" if rows else "empty")


def execute_actions(con, job, massive) -> None:
    split_result, split_rows = massive.splits(job.underlying)
    dividend_result, dividend_rows = massive.dividends(job.underlying)
    saved = []
    for raw in split_rows:
        record = action_record(job.underlying, "split", raw)
        if record:
            saved.append(record)
    for raw in dividend_rows:
        record = action_record(job.underlying, "dividend", raw)
        if record:
            saved.append(record)
    if saved:
        actions(con, saved)
    if not split_result.ok or not dividend_result.ok:
        error = (split_result.error or dividend_result.error or "actions failed")
        mark(con, job.job_id, "error", error)
        return
    mark(con, job.job_id, "ok" if saved else "empty")


def execute_listing(con, job, massive, sessions, today: date, closes: dict[date, float]) -> None:
    body = payload_of(job.contracts_json) or {}
    mode = body.get("mode") or "massive"
    as_ofs = [date.fromisoformat(value) for value in body.get("as_ofs") or []]
    s_lo = body.get("s_lo")
    s_hi = body.get("s_hi")
    span_start = job.span_start
    span_end = job.span_end
    listed = dropped = 0
    selected_rows: list[dict] = []
    chosen_as_of = as_ofs[-1] if as_ofs else None
    for as_of in as_ofs:
        result, rows = massive.contracts(
            job.underlying,
            job.expiry,
            as_of,
            s_lo,
            s_hi,
            expired=job.expiry < today,
        )
        if not result.ok:
            mark(con, job.job_id, "error", result.error or str(result.status_code))
            return
        standard, dropped = keep_standard(rows, job.underlying)
        listed = len(rows)
        chosen_as_of = as_of
        if not standard:
            continue
        if body.get("span_starts_at_listing") and as_of > span_start:
            span_start = as_of
            rng = close_range(closes, span_start, span_end)
            if rng is not None:
                s_lo, s_hi = rng
        band_lo, band_hi = selection_band(s_lo, s_hi)
        selected_rows = select_contracts(standard, band_lo, band_hi, mode)
        break
    else:
        selected_rows = []
    expiry_plan(
        con,
        {
            "underlying": job.underlying,
            "expiry": job.expiry,
            "span_start": span_start,
            "span_end": span_end,
            "s_lo": s_lo,
            "s_hi": s_hi,
            "listed_as_of": chosen_as_of,
            "n_listed": listed,
            "n_dropped_nonstandard": dropped,
            "n_selected": len(selected_rows),
        },
    )
    stored = []
    for row in selected_rows:
        stored.append(
            {
                "contract": row["ticker"],
                "underlying": job.underlying,
                "expiry": job.expiry,
                "contract_type": (row.get("contract_type") or "").lower(),
                "strike": float(row["strike_price"]),
            }
        )
    if stored:
        store_contracts(con, stored)
    _queue_bars(
        con,
        job.underlying,
        job.expiry,
        span_start,
        span_end,
        [row["contract"] for row in stored],
        mode,
    )
    mark(con, job.job_id, "ok" if selected_rows else "empty")


def execute_bars(con, job, massive, alpaca) -> None:
    symbols = payload_of(job.contracts_json) or []
    rows = []
    if job.source == "alpaca":
        result, grouped, _pages = alpaca.option_bars(symbols, job.span_start, job.span_end)
        if result is None or not result.ok:
            error = None if result is None else result.error
            mark(con, job.job_id, "error", error or "alpaca bars failed")
            return
        for symbol, bars in grouped.items():
            contract = symbol if str(symbol).startswith("O:") else f"O:{symbol}"
            for bar in bars:
                fields = alpaca_fields(bar)
                if in_span(fields["date"], job.span_start, job.span_end):
                    fields["contract"] = contract
                    fields["source"] = "alpaca"
                    rows.append(fields)
    else:
        for contract in symbols:
            result, bars = massive.option_bars(contract, job.span_start, job.span_end)
            if not result.ok:
                mark(con, job.job_id, "error", result.error or str(result.status_code))
                return
            for bar in bars:
                fields = massive_fields(bar)
                if in_span(fields["date"], job.span_start, job.span_end):
                    fields["contract"] = contract
                    fields["source"] = "massive"
                    rows.append(fields)
    if rows:
        option_bars(con, rows)
    mark(con, job.job_id, "ok" if rows else "empty")


def import_exported_bars(con, exports_pit: Path) -> None:
    if not exports_pit.is_dir():
        print(f"exports/pit absent: {exports_pit}")
        return
    cache: dict[str, dict | None] = {}
    for job in list(runnable(con)):
        if job.kind != "bars" or job.source != "massive":
            continue
        symbols = payload_of(job.contracts_json) or []
        if len(symbols) != 1:
            continue
        contract = symbols[0]
        if job.underlying not in cache:
            cache[job.underlying] = load_ticker(exports_pit, job.underlying)
        payload = cache[job.underlying] or {}
        record = next(
            (item for item in payload.get("contracts") or [] if item.get("ct") == contract),
            None,
        )
        if record is None:
            continue
        reused = covered_bars(record, job.span_start, job.span_end)
        if reused is None:
            continue
        rows = []
        for bar in reused:
            bar["contract"] = contract
            bar["source"] = "massive"
            rows.append(bar)
        if rows:
            option_bars(con, rows)
        mark(con, job.job_id, "ok" if rows else "empty")


def queue_incremental(con, plans, mode: str) -> None:
    for plan in plans:
        symbols = [
            row[0]
            for row in con.execute(
                "SELECT contract FROM contract WHERE underlying = ? AND expiry = ?",
                [plan.underlying, plan.expiry],
            ).fetchall()
        ]
        needed: dict[tuple[date, date], list[str]] = {}
        for contract in symbols:
            last = _last_bar(con, contract)
            if last is None or not (plan.span_start <= last <= plan.span_end):
                continue
            start = last + timedelta(days=1)
            if start > plan.span_end:
                continue
            needed.setdefault((start, plan.span_end), []).append(contract)
        for (start, end), batch in needed.items():
            _queue_bars(con, plan.underlying, plan.expiry, start, end, batch, mode)


def _reconcile_fetch(massive, contract: str, day: date):
    result, bars = massive.option_bars(contract, day, day)
    if not result.ok:
        return None
    for bar in bars:
        fields = massive_fields(bar)
        if fields["date"] == day:
            return fields
    return None


def _clock() -> float:
    return time.monotonic()


class Halt:
    def __init__(self) -> None:
        self.signal = False
        self.stop_reason = "done"
        self.jobs_done = 0
        self.jobs_left = 0
        self.calls = 0


def refresh_due(con, mode: str, window_end: date, universe: str) -> bool:
    """True when this universe's last unfiltered cycle is old enough to re-plan.

    The key is per universe. The old ``last_refresh_session`` key is ignored, so a
    database that only has that key is due. A filtered cycle never writes the key.
    """
    raw = meta_get(con, f"last_refresh_session:{universe}")
    if not raw:
        return True
    last = date.fromisoformat(raw)
    step = 1 if mode == "alpaca" else 5
    upcoming = sessions_after(last, step)
    return len(upcoming) >= step and upcoming[-1] <= window_end


def _finish(con, halt: Halt, reason: str, code: int) -> int:
    halt.stop_reason = reason
    halt.jobs_left = len(runnable(con))
    return code


def _run_kind(con, kind: str, execute, halt: Halt, deadline, clock) -> str | None:
    # Filter in Python. runnable(kind) parses as "todo OR (error AND kind)",
    # so a todo job of another kind would be included.
    jobs = [job for job in runnable(con) if job.kind == kind]
    for job in jobs:
        if halt.signal:
            return "signal"
        if deadline is not None and clock() >= deadline:
            return "time_budget"
        execute(job)
        halt.jobs_done += 1
        if halt.signal:
            return "signal"
    return None


def run_cycle(
    con,
    *,
    universe: str,
    ticker: str | None,
    expiry: date | None,
    massive,
    alpaca,
    exports_pit: Path,
    research_path: Path,
    docs_path: Path,
    old_db: Path | None,
    today: date,
    members_path: Path,
    halt: Halt | None = None,
    deadline: float | None = None,
    clock=None,
    pull_only: bool = False,
) -> int:
    if halt is None:
        halt = Halt()
    if clock is None:
        clock = _clock
    window_end = last_session_before(today)
    meta_set_once(con, "window_start", window_start_for(today).isoformat())
    meta_set_once(con, "holdout_start", HOLDOUT_START.isoformat())
    meta_set_once(con, "universe_as_of", UNIVERSE_AS_OF)
    window_start = date.fromisoformat(meta_get(con, "window_start"))
    mode = meta_get(con, "bar_mode")
    if mode not in ("massive", "alpaca"):
        print("bar_mode is unset; run scripts/probe_alpaca.py")
        return _finish(con, halt, "error", 1)
    if mode == "alpaca" and alpaca is None:
        print("bar_mode=alpaca and the Alpaca keys are missing")
        return _finish(con, halt, "error", 1)
    sessions(
        con,
        session_table_rows(window_start, window_end),
    )
    wide = xnys_sessions(window_start - timedelta(days=10), window_end + timedelta(days=110))
    try:
        names = universe_names(universe, members_path)
    except FileNotFoundError as exc:
        print(exc)
        return _finish(con, halt, "error", 1)
    if ticker:
        ticker = ticker.upper()
        if ticker not in names:
            print(f"{ticker} is not in universe {universe}")
            return _finish(con, halt, "error", 1)
        names = [ticker]
    due = refresh_due(con, mode, window_end, universe)
    if due:
        for name in names:
            last = _last_stock(con, name)
            start = window_start if last is None else last + timedelta(days=1)
            if start <= window_end:
                ensure(
                    con,
                    kind="stock",
                    underlying=name,
                    expiry=None,
                    payload=name,
                    span_start=start,
                    span_end=window_end,
                    source="massive",
                )
            ensure(
                con,
                kind="actions",
                underlying=name,
                expiry=None,
                payload=f"{name}|{window_end.isoformat()}",
                span_start=window_end,
                span_end=window_end,
                source="massive",
            )
        opening = [job for job in runnable(con) if job.kind in ("stock", "actions")]
        opening_calls = sum(job_call(job)[0] for job in opening)
        opening_seconds = sum(job_call(job)[1] for job in opening)
        print(f"underlyings: {len(names)} {' '.join(names)}")
        print(f"stock and action jobs: {len(opening)}")
        print(f"calls needed: {opening_calls}")
        print(f"ETA: {format_eta(opening_seconds)}")

    def run_stock(job):
        execute_stock(con, job, massive)

    def run_actions(job):
        execute_actions(con, job, massive)

    reason = _run_kind(con, "stock", run_stock, halt, deadline, clock)
    if reason:
        return _finish(con, halt, reason, 0)
    reason = _run_kind(con, "actions", run_actions, halt, deadline, clock)
    if reason:
        return _finish(con, halt, reason, 0)
    plans = []
    if due:
        for name in names:
            made = plan_underlying(
                name,
                window_start,
                window_end,
                _closes(con, name),
                _splits(con, name),
                wide,
                expiry_filter=expiry,
            )
            for plan in made:
                if plan.split_ex is not None:
                    print(
                        f"split {plan.underlying} ex {plan.split_ex.isoformat()}: "
                        f"{plan.span_start.isoformat()}..{plan.span_end.isoformat()}"
                    )
            plans.extend(made)
        plans = oldest_first(plans)
        for plan in plans:
            as_ofs = plan.as_ofs(wide, mode)
            ensure(
                con,
                kind="listing",
                underlying=plan.underlying,
                expiry=plan.expiry,
                payload=json.dumps(
                    {
                        "as_ofs": [day.isoformat() for day in as_ofs],
                        "s_lo": plan.s_lo,
                        "s_hi": plan.s_hi,
                        "mode": mode,
                        # Massive ladder: the span starts on the date that first lists the chain.
                        # Alpaca, and a part listed the session before a split, keep the planned span.
                        "span_starts_at_listing": plan.as_of_override is None and mode == "massive",
                    },
                    sort_keys=True,
                ),
                span_start=plan.span_start,
                span_end=plan.span_end,
                source="massive",
            )
        announce(names, len(plans), runnable(con))

    def run_listing(job):
        execute_listing(con, job, massive, wide, today, _closes(con, job.underlying))

    reason = _run_kind(con, "listing", run_listing, halt, deadline, clock)
    if reason:
        return _finish(con, halt, reason, 0)
    import_exported_bars(con, exports_pit)
    if due:
        queue_incremental(con, plans, mode)
        if ticker is None and expiry is None:
            meta_set(con, f"last_refresh_session:{universe}", window_end.isoformat())
        announce(names, len(plans), [job for job in runnable(con) if job.kind == "bars"])

    def run_bars(job):
        execute_bars(con, job, massive, alpaca)

    reason = _run_kind(con, "bars", run_bars, halt, deadline, clock)
    if reason:
        return _finish(con, halt, reason, 0)
    if not pull_only:
        export_research(con, research_path)
        write_report(
            con,
            research_path,
            docs_path,
            fetch=lambda contract, day: _reconcile_fetch(massive, contract, day),
            old_db=old_db,
        )
    return _finish(con, halt, "done", 0)


def _env(name: str) -> str | None:
    value = os.getenv(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def _write_status(path: Path, halt: Halt) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "stop_reason": halt.stop_reason,
                "jobs_done": halt.jobs_done,
                "jobs_left": halt.jobs_left,
                "calls": halt.calls,
            }
        )
    )


def _on_signal(halt: Halt):
    def handler(_signum, _frame):
        halt.signal = True

    return handler


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect the company × chain panel.")
    parser.add_argument("--universe", choices=("a", "b"), required=True)
    parser.add_argument("--ticker", default=None)
    parser.add_argument("--expiry", default=None)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--max-minutes", type=float, default=None)
    parser.add_argument("--status-file", default=None)
    parser.add_argument("--pull-only", action="store_true")
    parser.add_argument("--report-only", action="store_true")
    return parser.parse_args(argv)


def _report_only(halt: Halt) -> int:
    con = connect(PANEL_DB)
    try:
        export_research(con, RESEARCH_DB)
        write_report(
            con,
            RESEARCH_DB,
            DOCS_DIR / "panel_report.md",
            fetch=lambda _contract, _day: None,
            old_db=ROOT / "data" / "db.duckdb",
        )
        halt.jobs_left = len(runnable(con))
        halt.stop_reason = "done"
        return 0
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    halt = Halt()
    previous_int = signal.getsignal(signal.SIGINT)
    previous_term = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGINT, _on_signal(halt))
    signal.signal(signal.SIGTERM, _on_signal(halt))
    con = None
    try:
        if args.report_only:
            return _report_only(halt)
        load_dotenv(ROOT / ".env")
        key = _env("POLYGON_API_KEY")
        if not key:
            print("POLYGON_API_KEY is missing")
            halt.stop_reason = "error"
            return 1
        expiry = date.fromisoformat(args.expiry) if args.expiry else None
        con = connect(PANEL_DB)

        def on_call(_source, result):
            halt.calls += 1
            log_call(con, _source, result.url, result.status_code, result.elapsed_ms)

        massive = MassiveClient(key, on_call=on_call)
        key_id = _env("ALPACA_API_KEY_ID")
        secret = _env("ALPACA_API_SECRET_KEY")
        alpaca = AlpacaClient(key_id, secret, on_call=on_call) if key_id and secret else None
        started = _clock()
        deadline = None if args.max_minutes is None else started + args.max_minutes * 60
        while True:
            code = run_cycle(
                con,
                universe=args.universe,
                ticker=args.ticker,
                expiry=expiry,
                massive=massive,
                alpaca=alpaca,
                exports_pit=EXPORTS_PIT,
                research_path=RESEARCH_DB,
                docs_path=DOCS_DIR / "panel_report.md",
                old_db=ROOT / "data" / "db.duckdb",
                today=today_ny(),
                members_path=MEMBERS_PATH,
                halt=halt,
                deadline=deadline,
                clock=_clock,
                pull_only=args.pull_only,
            )
            if code != 0 or args.once or halt.stop_reason != "done":
                return code
            mode = meta_get(con, "bar_mode") or "massive"
            window_end = last_session_before(today_ny())
            delay = seconds_until_next(mode, window_end, datetime.now(NY))
            print(f"sleeping {int(delay)}s")
            time.sleep(delay)
    except Exception:
        if halt.stop_reason == "done":
            halt.stop_reason = "error"
        raise
    finally:
        if con is not None:
            con.close()
        signal.signal(signal.SIGINT, previous_int)
        signal.signal(signal.SIGTERM, previous_term)
        if args.status_file:
            _write_status(Path(args.status_file), halt)


if __name__ == "__main__":
    sys.exit(main())
