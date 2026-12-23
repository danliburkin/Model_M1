"""The test's code on invented tables: returns, groups, shuffles, labels, and one full run."""

import json
import sys
from datetime import date, timedelta

import numpy as np
import pytest

from v2 import db
from v2.calendar_job import sessions_covering
from v3 import config, count, gaps, run
from v3.export import read_sql

SESSIONS = sessions_covering(date(2023, 6, 1), date(2024, 7, 31))


def _con(path=":memory:"):
    con = db.connect(path)
    db.run_sql_file(con, config.SQL_DIR / "schema.sql")
    con.execute("CREATE TABLE session (n INTEGER, date DATE)")
    con.executemany("INSERT INTO session VALUES (?, ?)", list(enumerate(SESSIONS)))
    con.execute("CREATE TABLE lean (act_symbol VARCHAR, date DATE, lean DOUBLE)")
    return con


def test_dividend_counts_and_a_split_row_drops_the_report():
    con = _con()
    earlier, last, start, end = (SESSIONS[n] for n in (70, 75, 76, 78))
    for symbol, first_close, last_close in (("AAA", 100, 98.5), ("SPY", 100, 98.8)):
        for day in SESSIONS[:77]:
            con.execute("INSERT INTO ohlcv VALUES (?, ?, ?, 1000)", [day, symbol, first_close])
        con.execute("INSERT INTO ohlcv VALUES (?, ?, ?, 1000)", [end, symbol, last_close])
    con.execute("INSERT INTO dividend VALUES ('AAA', ?, 0.5)", [end])
    con.executemany("INSERT INTO lean VALUES ('AAA', ?, ?)", [(earlier, 0.02), (last, 0.05)])
    con.execute(
        "CREATE TABLE event AS SELECT 'main' AS study, 'AAA' AS act_symbol, ?::DATE AS period_end_date, "
        "?::DATE AS event_date, ?::DATE AS earlier_date, ?::DATE AS last_date, ?::DATE AS start_date, ?::DATE AS end_date",
        [start, end, earlier, last, start, end],
    )
    con.execute(read_sql("measured.sql"))
    # AAA: (98.5 + 0.5) / 100 - 1 = -1.0%. SPY: -1.2%.
    size, move, change, worse = con.execute("SELECT size, move, change, worse FROM measured").fetchone()
    assert (size, move, worse) == (100_000, 0, 0)
    assert change == pytest.approx(0.03)
    con.execute("INSERT INTO split VALUES ('AAA', ?, 2, 1)", [SESSIONS[77]])
    con.execute(read_sql("measured.sql"))
    assert con.execute("SELECT COUNT(*) FROM measured").fetchone()[0] == 0
    con.execute("DELETE FROM split")
    con.execute("UPDATE dividend SET amount = NULL")
    con.execute(read_sql("measured.sql"))
    assert con.execute("SELECT COUNT(*) FROM measured").fetchone()[0] == 0


def _measured(con, reports: int, effect: bool):
    random = np.random.default_rng(1)
    con.execute(
        "CREATE TABLE measured (study VARCHAR, quarter DATE, act_symbol VARCHAR, period_end_date DATE, event_date DATE, "
        "last_date DATE, size DOUBLE, move DOUBLE, change DOUBLE, worse INTEGER)"
    )
    rows = []
    for quarter in (date(2024, 1, 1), date(2024, 4, 1)):
        for number in range(reports):
            size, move, change, noise = random.normal(size=4)
            worse = int(change > 0) if effect else int(noise > 0)
            rows.append(("main", quarter, f"S{number}", quarter, quarter, quarter, size, move, change, worse))
    con.executemany("INSERT INTO measured VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.execute(read_sql("sorted.sql"))
    con.execute(read_sql("gap_row.sql"))


@pytest.mark.parametrize("effect", [True, False])
def test_gap_and_shuffles(monkeypatch, effect):
    monkeypatch.setattr(gaps, "SHUFFLES", 300)
    con = _con()
    _measured(con, 450, effect)
    main = gaps.quarter_gaps(con, "main", gaps.MIN_SIDE)
    assert [(row["flagged"], row["opposite"]) for row in main["quarters"]] == [(90, 90), (90, 90)]
    shuffles = gaps.shuffle_check(con, main)
    if effect:
        assert (main["average"], shuffles["reach"]) == (1, 0)
    else:
        assert shuffles["reach"] > 0.025


def test_cells_under_25_reports_are_left_out():
    con = _con()
    _measured(con, 216, True)
    main = gaps.quarter_gaps(con, "main", gaps.MIN_SIDE)
    assert main["quarters"] == []
    assert [(row["reports"], row["flagged"], row["opposite"]) for row in main["left_out"]] == [(216, 0, 0), (216, 0, 0)]


def test_label_order():
    def main(average, low, high):
        return {"average": average, "low": low, "high": high}

    assert gaps.label(main(-0.03, -0.05, -0.01), 1.0) == "opposite direction, no claim"
    assert gaps.label(main(0.03, 0.01, 0.05), 0.025) == "no effect found"
    assert gaps.label(main(0.03, -0.01, 0.07), 0.001) == "no effect found"
    assert gaps.label(main(0.03, 0.01, 0.05), 0.001) == "real, smaller than published"
    assert gaps.label(main(0.04, 0.02, 0.06), 0.001) == "at least as large as published"


def test_drawn_dates_keep_15_sessions_from_a_report():
    con = _con()
    report = date(2024, 2, 15)
    place = SESSIONS.index(report)
    con.execute("INSERT INTO eps_history VALUES ('AAA', ?, 1, 1)", [report - timedelta(days=30)])
    con.execute("INSERT INTO earnings_calendar VALUES ('AAA', ?, NULL)", [report])
    con.executemany("INSERT INTO lean VALUES ('AAA', ?, 0.02)", [(day,) for day in SESSIONS])
    con.execute(read_sql("reading.sql"))
    con.execute(read_sql("eligible.sql"))
    distances = {SESSIONS.index(row[0]) - place for row in con.execute("SELECT last_date FROM eligible").fetchall()}
    assert {-16, 16} <= distances
    assert not distances & set(range(-15, 16))


def _full_database(path):
    """300 companies with two reports each. A higher lean before a report means a fall after it.

    One report has two calendar dates, so it is dropped.
    """
    con = _con(path)
    symbols = "(SELECT 'S' || lpad(i::VARCHAR, 3, '0') AS act_symbol, i FROM range(300) AS t(i))"
    con.execute(f"INSERT INTO eps_history SELECT act_symbol, q::DATE, i % 3, 1 FROM {symbols}, UNNEST([DATE '2023-12-31', DATE '2024-03-31']) AS p(q)")
    con.execute("INSERT INTO earnings_calendar SELECT act_symbol, period_end_date + 45, 'After market close' FROM eps_history")
    con.execute("INSERT INTO earnings_calendar VALUES ('S000', DATE '2024-05-20', 'After market close')")
    con.execute(
        "INSERT INTO option_chain SELECT date, act_symbol, date + 30, strike, call_put, 3, 3.2, vol, delta "
        "FROM (SELECT act_symbol, date, 0.32 + (hash(act_symbol, date) % 1000) / 20000 AS put_vol FROM " + symbols + ", session), "
        "LATERAL (VALUES (90, 'Put', put_vol, -0.25), (100, 'Call', 0.30, 0.50)) AS q(strike, call_put, vol, delta)"
    )
    con.execute("INSERT INTO ohlcv SELECT date, 'SPY', 100, 1000 FROM session")
    con.execute("INSERT INTO ohlcv SELECT date, act_symbol, 50, 1000 + i FROM session, " + symbols)
    con.execute(
        "INSERT INTO eps_estimate SELECT h.period_end_date + d::INTEGER, h.act_symbol, 'Current Quarter', h.period_end_date, "
        "1 + (hash(h.act_symbol, d) % 3) / 100 FROM eps_history AS h, UNNEST([0, 35]) AS u(d)"
    )
    con.execute("INSERT INTO dolt_commit VALUES ('options', 'abc')")
    count.build(con)
    con.execute(
        "UPDATE ohlcv SET close = 45 FROM report_state AS r, session AS s, lean AS l, lean AS e "
        "WHERE ohlcv.act_symbol = r.act_symbol AND s.n = r.end_n AND ohlcv.date = s.date "
        "AND l.act_symbol = r.act_symbol AND l.date = r.last_date "
        "AND e.act_symbol = r.act_symbol AND e.date = r.earlier_date AND l.lean > e.lean"
    )
    con.execute("UPDATE lean SET lean = 0")  # the run has to read the quotes again
    con.close()


def test_one_full_run_and_no_second_one(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "v3.duckdb")
    monkeypatch.setattr(config, "RESULT_PATH", tmp_path / "RESULT.md")
    monkeypatch.setattr(config, "LEDGER_PATH", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(gaps, "SHUFFLES", 200)
    monkeypatch.setattr(run, "uncommitted", lambda: "")
    monkeypatch.setattr(sys, "argv", ["v3"])
    _full_database(str(tmp_path / "v3.duckdb"))

    with pytest.raises(RuntimeError, match="fewer than 15000"):
        run.main()
    assert not (tmp_path / "RESULT.md").exists()

    monkeypatch.setattr(config, "COUNT_GATE", 599)
    run.main()
    assert "**At least as large as published**" in (tmp_path / "RESULT.md").read_text(encoding="utf-8")
    line = json.loads((tmp_path / "ledger.jsonl").read_text(encoding="utf-8"))
    assert line["stage"] == "v3"
    assert line["drop_counts"]["have everything"] == 599
    assert line["results"]["main"]["average"] == 1

    with pytest.raises(RuntimeError, match="already run"):
        run.main()
