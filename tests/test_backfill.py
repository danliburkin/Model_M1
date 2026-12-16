"""Tests for backfill progress and per-response commits."""

from __future__ import annotations

import queue
import threading
from datetime import date, datetime

from scripts.backfill import WriteJob, commit_response, format_progress, writer_loop


def test_probe_stops_when_the_listing_is_rejected(monkeypatch):
    import scripts.backfill as backfill
    from src.pull import ContractList

    def fake(con, ticker, full_start, end, sessions, *, max_pages=None, full_window=False):
        assert ticker == "AAPL"
        assert max_pages == 1
        assert full_window is True
        return ContractList([], True, False, 403, []), []

    monkeypatch.setattr(backfill, "_list_name", fake)
    code = backfill._probe(None, ["AAPL"], date(2024, 11, 13), date(2026, 11, 6), [])
    assert code == 1


def test_probe_accepts_only_when_a_contract_expires_before_the_run(monkeypatch):
    import scripts.backfill as backfill
    from src.pull import ContractList

    def live_only(*args, **kwargs):
        return (
            ContractList(
                [{"ticker": "O:NEW", "expiration_date": "2027-01-15"}],
                True,
                True,
                200,
                [],
            ),
            [],
        )

    monkeypatch.setattr(backfill, "_list_name", live_only)
    assert backfill._probe(None, ["AAPL"], date(2024, 12, 22), date(2026, 12, 15), []) == 1

    def with_expired(*args, **kwargs):
        assert kwargs["full_window"] is True
        return (
            ContractList(
                [
                    {"ticker": "O:OLD", "expiration_date": "2025-06-20"},
                    {"ticker": "O:NEW", "expiration_date": "2027-01-15"},
                ],
                True,
                True,
                200,
                [],
            ),
            [],
        )

    monkeypatch.setattr(backfill, "_list_name", with_expired)
    assert backfill._probe(None, ["AAPL"], date(2024, 12, 22), date(2026, 12, 15), []) == 0


def test_count_only_stops_after_a_rejected_listing(monkeypatch):
    import scripts.backfill as backfill
    from src.pull import ContractList

    seen = []

    def fake(con, ticker, full_start, end, sessions, *, max_pages=None):
        seen.append(ticker)
        if ticker == "MSFT":
            return ContractList([], True, False, 403, []), []
        return ContractList([{"ticker": "O:A"}], True, True, 200, [()]), [{"ticker": "O:A"}]

    monkeypatch.setattr(backfill, "_list_name", fake)
    code = backfill._count_listings(
        None, ["AAPL", "MSFT", "NVDA"], date(2024, 11, 13), date(2026, 11, 6), []
    )
    assert code == 1
    assert seen == ["AAPL", "MSFT"]


def test_parse_args_probe_and_ticker():
    from scripts.backfill import parse_args

    args = parse_args(["--probe", "--ticker", "AAPL"])
    assert args.probe is True
    assert args.count_only is False
    assert args.ticker == ["AAPL"]


def test_format_progress_names_and_calls():
    text = format_progress(12, 100, 40, 2)
    assert text == "names 12/100 (12%), calls ok 40, failed 2"
    lowered = text.lower()
    for word in ("eta", "minute", "hour", "elapsed", "remaining"):
        assert word not in lowered


def test_format_progress_zero_names():
    assert format_progress(0, 0, 0, 0) == "names 0/0 (0%), calls ok 0, failed 0"


def _bar(contract: str, underlying: str = "AAPL") -> dict:
    return {
        "date": date(2024, 9, 16),
        "ticker": contract,
        "underlying": underlying,
        "strike": 100.0,
        "expiry": date(2024, 10, 18),
        "contract_type": "call",
        "open": 1.0,
        "high": 1.1,
        "low": 0.9,
        "close": 1.0,
        "volume": 10.0,
        "vwap": 1.0,
        "transactions": 3,
    }


def _job(contract: str) -> WriteJob:
    return WriteJob(
        logs=[(datetime(2024, 9, 16, 12, 0), f"https://example.test/{contract}", 200, 10.0)],
        store=True,
        underlying="AAPL",
        contract=contract,
        rows=[_bar(contract)],
        range_start=date(2024, 9, 16),
        range_end=date(2024, 9, 17),
        bar_dates={date(2024, 9, 16)},
    )


def test_commit_response_records_a_completed_chain_listing(tmp_path, monkeypatch):
    import settings
    import src.pull as pull

    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "db.duckdb")
    monkeypatch.setattr(pull, "_SCHEMA_APPLIED", False)
    con = pull.get_db()
    commit_response(
        con,
        WriteJob(
            chain_ticker="AAPL",
            listed_from_expiry=date(2025, 1, 5),
            chain_run_end=date(2026, 12, 15),
        ),
    )
    assert pull.chain_listing_for(con, "AAPL") == (date(2025, 1, 5), date(2026, 12, 15))


def test_writer_commits_one_response_before_the_next(tmp_path, monkeypatch):
    import src.pull as pull
    import settings

    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "db.duckdb")
    monkeypatch.setattr(pull, "_SCHEMA_APPLIED", False)
    con = pull.get_db()
    writer_con = con.cursor()
    jobs = queue.Queue()
    order = []
    first_committed = threading.Event()
    release = threading.Event()

    def apply(job: WriteJob) -> None:
        commit_response(writer_con, job)
        order.append(job.contract)
        if job.contract == "O:FIRST":
            first_committed.set()
            assert release.wait(timeout=2)

    jobs.put(_job("O:FIRST"))
    jobs.put(_job("O:SECOND"))
    jobs.put(None)
    thread = threading.Thread(target=writer_loop, args=(jobs, apply))
    thread.start()
    assert first_committed.wait(timeout=2)
    first = con.execute(
        "SELECT COUNT(*) FROM options_daily WHERE ticker = 'O:FIRST'"
    ).fetchone()[0]
    second = con.execute(
        "SELECT COUNT(*) FROM options_daily WHERE ticker = 'O:SECOND'"
    ).fetchone()[0]
    assert first == 1
    assert second == 0
    assert order == ["O:FIRST"]
    release.set()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert order == ["O:FIRST", "O:SECOND"]
    second = con.execute(
        "SELECT COUNT(*) FROM options_daily WHERE ticker = 'O:SECOND'"
    ).fetchone()[0]
    assert second == 1
    progress = con.execute(
        """
        SELECT checked_from, checked_to, first_bar_date
        FROM backfill_progress
        WHERE contract_ticker = 'O:SECOND'
        """
    ).fetchone()
    assert progress == (date(2024, 9, 16), date(2024, 9, 17), date(2024, 9, 16))
    writer_con.close()
    con.close()


def test_commit_response_records_a_checked_range_with_no_bars(tmp_path, monkeypatch):
    import src.pull as pull
    import settings

    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "db.duckdb")
    monkeypatch.setattr(pull, "_SCHEMA_APPLIED", False)
    con = pull.get_db()
    commit_response(
        con,
        WriteJob(
            store=True,
            underlying="AAPL",
            contract="O:NONE",
            rows=[],
            range_start=date(2024, 9, 16),
            range_end=date(2024, 9, 17),
            bar_dates=set(),
        ),
    )
    assert con.execute("SELECT COUNT(*) FROM options_daily").fetchone()[0] == 0
    row = con.execute(
        "SELECT checked_from, checked_to, first_bar_date FROM backfill_progress"
    ).fetchone()
    assert row == (date(2024, 9, 16), date(2024, 9, 17), None)
    con.close()
