"""job_log unit status: ok, empty, and whether a rerun skips the unit."""

from datetime import datetime

from v2 import config, db, job_units


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _log(con, args, rows, status, note=None, finished="2024-02-01 12:00:00"):
    stamp = datetime.fromisoformat(finished)
    job_units.log(con, "pull_stocks", args, stamp, stamp, rows, status, note)


def test_ok_needs_rows_and_empty_is_zero() -> None:
    assert job_units.row_status(3) == "ok"
    assert job_units.row_status(0) == "empty"


def test_only_a_latest_ok_row_with_rows_is_done() -> None:
    con = _con()
    args = "ticker=AAPL query=AAPL adjustment=raw start=2024-01-02 end=2024-01-03"
    assert job_units.done(con, "pull_stocks", args) is False
    _log(con, args, 0, "ok")
    assert job_units.done(con, "pull_stocks", args) is False
    _log(con, args, 0, "empty", finished="2024-02-02 12:00:00")
    assert job_units.done(con, "pull_stocks", args) is False
    _log(con, args, 0, "ok", "404 no data", finished="2024-02-03 12:00:00")
    assert job_units.done(con, "pull_stocks", args) is False
    _log(con, args, 2, "ok", finished="2024-02-04 12:00:00")
    assert job_units.done(con, "pull_stocks", args) is True
    _log(con, args, 0, "error", "HTTP 500", finished="2024-02-05 12:00:00")
    assert job_units.done(con, "pull_stocks", args) is False


def test_finish_raises_when_a_unit_failed() -> None:
    job_units.finish(0, "pull_stocks")
    try:
        job_units.finish(2, "pull_stocks")
    except RuntimeError as error:
        assert "2 pull_stocks units failed" in str(error)
    else:
        raise AssertionError("finish did not raise")
