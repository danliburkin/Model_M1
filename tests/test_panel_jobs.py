"""Resume, one row per bar, and reuse of an exported chain."""

import json
from datetime import date

from panel.db import connect
from panel.jobs import ensure, mark, runnable
from panel.store import option_bars


def _bar(day=date(2025, 4, 1)):
    return {
        "contract": "O:NVDA250620C00100000",
        "date": day,
        "open": 1,
        "high": 1,
        "low": 1,
        "close": 1,
        "volume": 5,
        "vwap": 1,
        "trades": 2,
        "source": "massive",
    }


def test_runnable_kind_excludes_a_todo_job_of_another_kind(tmp_path):
    con = connect(tmp_path / "panel.duckdb")
    ensure(
        con,
        kind="stock",
        underlying="NVDA",
        expiry=None,
        payload="NVDA",
        span_start=date(2025, 6, 2),
        span_end=date(2025, 6, 20),
        source="massive",
    )
    ensure(
        con,
        kind="bars",
        underlying="NVDA",
        expiry=date(2025, 6, 20),
        payload='["O:NVDA"]',
        span_start=date(2025, 3, 12),
        span_end=date(2025, 6, 19),
        source="massive",
    )
    found = runnable(con, "bars")
    assert [job.kind for job in found] == ["bars"]
    con.close()


def test_a_bar_is_stored_once_and_a_finished_job_is_not_run_again(tmp_path):
    con = connect(tmp_path / "panel.duckdb")
    option_bars(con, [_bar()])
    option_bars(con, [_bar()])
    assert con.execute("SELECT COUNT(*) FROM option_bar").fetchone()[0] == 1
    done = ensure(
        con,
        kind="bars",
        underlying="NVDA",
        expiry=date(2025, 6, 20),
        payload='["O:NVDA250620C00100000"]',
        span_start=date(2025, 3, 12),
        span_end=date(2025, 6, 19),
        source="massive",
    )
    mark(con, done, "ok")
    ensure(
        con,
        kind="bars",
        underlying="NVDA",
        expiry=date(2025, 6, 20),
        payload='["O:NVDA250620C00100000"]',
        span_start=date(2025, 3, 12),
        span_end=date(2025, 6, 19),
        source="massive",
    )
    assert runnable(con) == []
    failed = ensure(
        con,
        kind="bars",
        underlying="NVDA",
        expiry=date(2025, 6, 20),
        payload='["O:OTHER"]',
        span_start=date(2025, 3, 12),
        span_end=date(2025, 6, 19),
        source="massive",
    )
    for _ in range(4):
        mark(con, failed, "error", "403")
    assert runnable(con) == []


def test_exported_bars_fill_only_the_selected_span(tmp_path):
    from panel.collect import import_exported_bars

    exports = tmp_path / "pit"
    exports.mkdir()
    payload = {
        "contracts": [
            {
                "ct": "O:NVDA250620C00100000",
                "status": "ok",
                "span": ["2025-03-01", "2025-06-19"],
                "bars": {
                    "d": ["2025-03-01", "2025-04-01", "2025-07-01"],
                    "c": [1, 2, 3],
                    "v": [4, 5, 6],
                    "vw": [1, 1, 1],
                    "n": [1, 1, 1],
                },
            },
            {
                "ct": "O:NVDA250620C00999990",
                "status": "ok",
                "span": ["2025-03-01", "2025-06-19"],
                "bars": {"d": ["2025-04-01"], "c": [9], "v": [9], "vw": [9], "n": [9]},
            },
        ]
    }
    (exports / "NVDA.json").write_text(json.dumps(payload))
    con = connect(tmp_path / "panel.duckdb")
    ensure(
        con,
        kind="bars",
        underlying="NVDA",
        expiry=date(2025, 6, 20),
        payload='["O:NVDA250620C00100000"]',
        span_start=date(2025, 3, 12),
        span_end=date(2025, 6, 19),
        source="massive",
    )
    import_exported_bars(con, exports)
    rows = con.execute(
        "SELECT contract, date, close, source FROM option_bar ORDER BY date"
    ).fetchall()
    assert rows == [("O:NVDA250620C00100000", date(2025, 4, 1), 2, "massive")]
    assert runnable(con) == []
