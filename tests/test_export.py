"""Export copies rows before the holdout and builds the research views."""

import math
from datetime import date

import duckdb
import pytest

from v2 import config, db, export

HOLD = date(2026, 5, 1)
LAST = date(2026, 4, 30)
# An expiry is a contract attribute. Bars on this contract are before the holdout.
EXPIRY_COLUMNS = {
    ("option_contract", "expiry"),
    ("option_iv", "expiry"),
    ("smile_fit", "expiry"),
}
COPIED = (
    "session",
    "member_day",
    "ticker_alias",
    "cik_map",
    "alpaca_stock_bar",
    "tiingo_daily",
    "option_contract",
    "option_bar",
    "treasury_curve",
    "sec_filing",
    "sec_document",
    "sec_fact",
)


@pytest.fixture
def research(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_DB", tmp_path / "raw.duckdb")
    monkeypatch.setattr(config, "RESEARCH_DB", tmp_path / "research.duckdb")
    _fill(config.RAW_DB)
    export.run()
    con = duckdb.connect(str(config.RESEARCH_DB))
    try:
        yield con
    finally:
        con.close()


def test_no_observation_date_is_on_or_after_the_holdout(research) -> None:
    rows = research.execute(
        """
        SELECT table_name, column_name, data_type
        FROM duckdb_columns()
        WHERE schema_name = 'main'
          AND (data_type = 'DATE' OR data_type LIKE 'TIMESTAMP%')
        ORDER BY table_name, column_index
        """
    ).fetchall()
    late = []
    for table, column, _data_type in rows:
        if (table, column) in EXPIRY_COLUMNS:
            continue
        found = research.execute(
            f'SELECT MAX("{column}") FROM "{table}" WHERE "{column}" >= ?',
            [HOLD],
        ).fetchone()[0]
        if found is not None:
            late.append((table, column, found))
    assert late == []
    names = {
        row[0]
        for row in research.execute(
            """
            SELECT table_name FROM duckdb_tables()
            WHERE schema_name = 'main'
            """
        ).fetchall()
    }
    assert "http_log" not in names
    assert "job_log" not in names
    assert research.execute(
        "SELECT date FROM session WHERE date = ?",
        [LAST],
    ).fetchone() == (LAST,)
    assert research.execute(
        "SELECT next_date FROM session WHERE date = ?",
        [LAST],
    ).fetchone() == (None,)
    assert research.execute(
        "SELECT COUNT(*) FROM session WHERE date >= ?",
        [HOLD],
    ).fetchone() == (0,)


def test_contracts_without_a_copied_bar_are_absent(research) -> None:
    contracts = research.execute(
        "SELECT contract, expiry, kept FROM option_contract ORDER BY contract"
    ).fetchall()
    assert contracts == [("kept-bar", date(2026, 8, 21), True)]
    # Every bar before the holdout is copied. The contract row is not,
    # unless the contract was kept and one of those bars is its own.
    bars = research.execute(
        "SELECT contract, date FROM option_bar ORDER BY contract, date"
    ).fetchall()
    assert bars == [("dropped-bar", LAST), ("kept-bar", LAST)]


def test_ranges_stop_at_the_last_included_date(research) -> None:
    alias = research.execute(
        """
        SELECT member_symbol, valid_from, valid_to
        FROM ticker_alias
        ORDER BY member_symbol
        """
    ).fetchall()
    assert alias == [
        ("CLIP", date(2024, 1, 1), LAST),
        ("EXACT", date(2024, 6, 1), LAST),
        ("OPEN", date(2020, 1, 1), None),
        ("SHORT", date(2024, 1, 1), date(2024, 6, 1)),
    ]
    cik = research.execute(
        "SELECT ticker, valid_to FROM cik_map ORDER BY ticker"
    ).fetchall()
    assert cik == [("CLIP", LAST), ("OPEN", None)]


def test_acceptance_and_filed_dates_before_the_holdout(research) -> None:
    filings = research.execute(
        "SELECT accession FROM sec_filing ORDER BY accession"
    ).fetchall()
    assert filings == [("F-ok",)]
    documents = research.execute(
        "SELECT accession FROM sec_document ORDER BY accession"
    ).fetchall()
    assert documents == [("D-ok",)]
    facts = research.execute(
        "SELECT accession, filed, end_date FROM sec_fact"
    ).fetchall()
    assert facts == [("A1", LAST, date(2026, 3, 31))]
    assert research.execute("SELECT bill_3m FROM treasury_curve").fetchall() == [(4.5,)]


def test_stock_day_uses_raw_prices_and_the_previous_session(research) -> None:
    names = [item[0] for item in research.execute("SELECT * FROM stock_day LIMIT 0").description]
    assert names == [
        "ticker",
        "date",
        "close_raw",
        "vwap",
        "adj_close",
        "volume",
        "dollar_volume",
        "log_return",
    ]
    rows = {
        (row[0], row[1]): row
        for row in research.execute(
            """
            SELECT ticker, date, close_raw, vwap, adj_close, volume,
                   dollar_volume, log_return
            FROM stock_day
            ORDER BY ticker, date
            """
        ).fetchall()
    }
    assert date(2024, 6, 8) not in [day for ticker, day in rows if ticker == "AAA"]
    assert research.execute(
        "SELECT COUNT(*) FROM alpaca_stock_bar WHERE date = ?",
        [date(2024, 6, 8)],
    ).fetchone() == (1,)
    june_7 = rows[("AAA", date(2024, 6, 7))]
    june_10 = rows[("AAA", date(2024, 6, 10))]
    assert june_7[2:] == (10.0, 50.0, 100.0, 2.0, 100.0, None)
    assert june_10[:6] == ("AAA", date(2024, 6, 10), 12.0, 100.0, 200.0, 3.0)
    assert june_10[6] == 300.0
    assert june_10[7] == pytest.approx(math.log(2))
    # BBB has a bar on the 6th and the 10th, and none on the previous session.
    assert rows[("BBB", date(2024, 6, 10))][7] is None
    assert ("CCC", date(2024, 6, 10)) in rows
    assert rows[("CCC", date(2024, 6, 10))][3] is None


def test_dividend_yield_on_a_tiny_database(research) -> None:
    names = [
        item[0]
        for item in research.execute("SELECT * FROM dividend_yield LIMIT 0").description
    ]
    assert names == ["ticker", "date", "q"]
    rows = {
        (ticker, day): value
        for ticker, day, value in research.execute(
            "SELECT ticker, date, q FROM dividend_yield"
        ).fetchall()
    }
    # 2024-06-10: dividends 8/8 and 1, VWAP 100. The ex-date 365 days earlier is out.
    assert rows[("AAA", date(2024, 6, 10))] == pytest.approx(0.02)
    # 2024-06-07: 1/2 + 8/2, VWAP 50. The split on 2024-06-10 is not yet included.
    assert rows[("AAA", date(2024, 6, 7))] == pytest.approx(0.09)
    # BBB has Tiingo rows and no dividend, so q is 0. DDD has no Tiingo row.
    assert rows[("BBB", date(2024, 6, 10))] == 0.0
    assert rows[("DDD", date(2024, 6, 10))] is None
    assert ("CCC", date(2024, 6, 10)) not in rows
    assert ("AAA", date(2024, 6, 8)) not in rows


def test_panel_day_is_member_sessions_in_the_option_window(research) -> None:
    names = [item[0] for item in research.execute("SELECT * FROM panel_day LIMIT 0").description]
    assert names == [
        "ticker",
        "date",
        "atm30",
        "skew30",
        "term",
        "atm60",
        "status",
        "usable",
        "usable_count_60",
        "eligible",
        "member",
        "is_day0",
    ]
    assert research.execute(
        "SELECT ticker, date FROM panel_day ORDER BY ticker, date"
    ).fetchall() == [
        ("AAA", date(2024, 6, 10)),
        ("BBB", LAST),
    ]
    research.execute(
        """
        INSERT INTO surface_feature (
            underlying, date, atm30, skew30, term, atm60, status
        ) VALUES ('AAA', ?, 0.20, 0.01, 0.015, 0.215, 'ok'),
                 ('QQQ', ?, 0.10, 0.0, 0.0, 0.10, 'ok')
        """,
        [date(2024, 6, 10), date(2024, 6, 10)],
    )
    research.execute(
        """
        INSERT INTO coverage (underlying, date, usable, usable_count_60, eligible)
        VALUES ('AAA', ?, TRUE, 40, TRUE)
        """,
        [date(2024, 6, 10)],
    )
    research.execute(
        """
        INSERT INTO event (accession, ticker, day0, keep)
        VALUES ('E-keep', 'AAA', ?, TRUE), ('E-drop', 'BBB', ?, FALSE)
        """,
        [date(2024, 6, 10), LAST],
    )
    panel = {
        ticker: tuple(row)
        for ticker, *row in research.execute(
            """
            SELECT ticker, atm30, status, usable, usable_count_60, eligible,
                   member, is_day0
            FROM panel_day
            ORDER BY ticker
            """
        ).fetchall()
    }
    assert set(panel) == {"AAA", "BBB"}
    assert panel["AAA"] == (0.20, "ok", True, 40, True, True, True)
    assert panel["BBB"][6] is False


def test_copied_columns_match_the_raw_tables(research) -> None:
    raw = duckdb.connect(str(config.RAW_DB), read_only=True)
    try:
        for name in COPIED:
            assert _columns(research, name) == _columns(raw, name)
    finally:
        raw.close()


def test_export_rebuilds_from_scratch_and_prints(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(config, "RAW_DB", tmp_path / "raw.duckdb")
    monkeypatch.setattr(config, "RESEARCH_DB", tmp_path / "research.duckdb")
    _fill(config.RAW_DB)
    export.run()
    capsys.readouterr()
    research = duckdb.connect(str(config.RESEARCH_DB))
    research.execute(
        "INSERT INTO session (date, prev_date, next_date) VALUES (?, NULL, NULL)",
        [date(2024, 1, 2)],
    )
    research.close()
    raw = duckdb.connect(str(config.RAW_DB))
    raw.execute(
        "INSERT INTO session (date, prev_date, next_date) VALUES (?, NULL, NULL)",
        [date(2024, 1, 3)],
    )
    raw.close()
    counts = export.run()
    out = capsys.readouterr().out
    research = duckdb.connect(str(config.RESEARCH_DB), read_only=True)
    dates = research.execute("SELECT date FROM session ORDER BY date").fetchall()
    research.close()
    assert (date(2024, 1, 2),) not in dates
    assert (date(2024, 1, 3),) in dates
    assert counts["option_contract"]["rows"] == 1
    assert counts["option_contract"]["last_date"] == "2026-08-21"
    assert counts["session"]["last_date"] == "2026-04-30"
    for name, info in counts.items():
        last = info["last_date"] if info["last_date"] is not None else "none"
        assert f"{name} rows={info['rows']} last_date={last}" in out


def test_missing_raw_database_raises(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "RAW_DB", tmp_path / "missing.duckdb")
    monkeypatch.setattr(config, "RESEARCH_DB", tmp_path / "research.duckdb")
    with pytest.raises(RuntimeError, match="raw database is missing"):
        export.run()
    assert not (tmp_path / "research.duckdb").exists()


def test_export_migrates_old_sec_document_without_exhibit_head(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(config, "RAW_DB", tmp_path / "raw.duckdb")
    monkeypatch.setattr(config, "RESEARCH_DB", tmp_path / "research.duckdb")
    _fill(config.RAW_DB)
    _old_sec_document(config.RAW_DB)
    raw = duckdb.connect(str(config.RAW_DB), read_only=True)
    try:
        assert "exhibit_head" not in [name for name, _type in _columns(raw, "sec_document")]
    finally:
        raw.close()
    export.run()
    raw = duckdb.connect(str(config.RAW_DB), read_only=True)
    research = duckdb.connect(str(config.RESEARCH_DB), read_only=True)
    try:
        assert "exhibit_head" in [name for name, _type in _columns(raw, "sec_document")]
        assert raw.execute(
            "SELECT accession, exhibit_head FROM sec_document WHERE accession = 'D-ok'"
        ).fetchone() == ("D-ok", None)
        assert research.execute(
            """
            SELECT accession, exhibit_head, release_date
            FROM sec_document
            ORDER BY accession
            """
        ).fetchall() == [("D-ok", None, LAST)]
        assert research.execute(
            "SELECT accession FROM sec_filing ORDER BY accession"
        ).fetchall() == [("F-ok",)]
    finally:
        raw.close()
        research.close()


def _old_sec_document(path) -> None:
    """Replace sec_document with the table used before exhibit_head existed."""
    con = duckdb.connect(str(path))
    con.execute(
        """
        CREATE TABLE sec_document_old AS
        SELECT accession, acceptance_header, exhibit_type, release_date, parse_status
        FROM sec_document
        """
    )
    con.execute("DROP TABLE sec_document")
    con.execute(
        """
        CREATE TABLE sec_document (
            accession VARCHAR PRIMARY KEY,
            acceptance_header VARCHAR,
            exhibit_type VARCHAR,
            release_date DATE,
            parse_status VARCHAR
        )
        """
    )
    con.execute("INSERT INTO sec_document SELECT * FROM sec_document_old")
    con.execute("DROP TABLE sec_document_old")
    con.close()


def _fill(path) -> None:
    con = duckdb.connect(str(path))
    db.run_sql_file(con, config.RAW_SCHEMA)
    _calendar(con)
    _prices(con)
    _options(con)
    _reference(con)
    con.execute("INSERT INTO job_log (job, status) VALUES ('pull_rates', 'ok')")
    con.execute(
        "INSERT INTO http_log (source, url_without_key) VALUES ('treasury', 'https://example.test')"
    )
    con.close()


def _calendar(con) -> None:
    con.executemany(
        "INSERT INTO session (date, prev_date, next_date) VALUES (?, ?, ?)",
        [
            (date(2023, 6, 1), None, None),
            (date(2024, 6, 6), None, date(2024, 6, 7)),
            (date(2024, 6, 7), date(2024, 6, 6), date(2024, 6, 10)),
            (date(2024, 6, 10), date(2024, 6, 7), None),
            (LAST, None, HOLD),
            (HOLD, LAST, None),
        ],
    )
    con.executemany(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [
            (date(2023, 6, 1), "AAA"),
            (date(2024, 6, 10), "AAA"),
            (LAST, "BBB"),
            (HOLD, "AAA"),
        ],
    )


def _prices(con) -> None:
    con.executemany(
        """
        INSERT INTO alpaca_stock_bar (ticker, date, adjustment, close, volume, vwap)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            ("AAA", date(2024, 6, 7), "raw", 10.0, 2.0, 50.0),
            ("AAA", date(2024, 6, 7), "all", 100.0, 999.0, 7.0),
            ("AAA", date(2024, 6, 10), "raw", 12.0, 3.0, 100.0),
            ("AAA", date(2024, 6, 10), "all", 200.0, 999.0, 7.0),
            ("AAA", date(2024, 6, 8), "raw", 1.0, 1.0, 40.0),
            ("AAA", HOLD, "raw", 9.0, 9.0, 9.0),
            ("AAA", HOLD, "all", 9.0, 9.0, 9.0),
            ("BBB", date(2024, 6, 6), "raw", 5.0, 1.0, 10.0),
            ("BBB", date(2024, 6, 6), "all", 5.0, 1.0, 1.0),
            ("BBB", date(2024, 6, 10), "raw", 9.0, 1.0, 10.0),
            ("BBB", date(2024, 6, 10), "all", 9.0, 1.0, 1.0),
            ("CCC", date(2024, 6, 10), "raw", 1.0, 1.0, None),
            ("DDD", date(2024, 6, 10), "raw", 8.0, 1.0, 20.0),
        ],
    )
    con.executemany(
        """
        INSERT INTO tiingo_daily (ticker, date, div_cash, split_factor)
        VALUES (?, ?, ?, ?)
        """,
        [
            ("AAA", date(2023, 6, 11), 1.0, 1.0),
            ("AAA", date(2024, 1, 2), 8.0, 1.0),
            ("AAA", date(2024, 3, 1), 0.0, 2.0),
            ("AAA", date(2024, 6, 7), 0.0, 1.0),
            ("AAA", date(2024, 6, 10), 1.0, 4.0),
            ("AAA", HOLD, 99.0, 1.0),
            ("BBB", date(2024, 6, 6), 0.0, 1.0),
            ("BBB", date(2024, 6, 10), 0.0, 1.0),
        ],
    )


def _options(con) -> None:
    con.executemany(
        """
        INSERT INTO option_contract (
            contract, underlying, expiry, type, strike, root_symbol, size, kept, drop_reason
        ) VALUES (?, ?, ?, 'C', 100, 'AAA', 100, ?, ?)
        """,
        [
            ("kept-bar", "AAA", date(2026, 8, 21), True, None),
            ("kept-holdout-only", "AAA", date(2026, 4, 17), True, None),
            ("kept-no-bar", "AAA", date(2026, 4, 17), True, None),
            ("dropped-bar", "AAA", date(2026, 4, 17), False, "size"),
        ],
    )
    con.executemany(
        """
        INSERT INTO option_bar (contract, date, close, volume, vwap, trades)
        VALUES (?, ?, 1, 1, 1, 10)
        """,
        [
            ("kept-bar", LAST),
            ("kept-bar", HOLD),
            ("kept-holdout-only", HOLD),
            ("dropped-bar", LAST),
        ],
    )


def _reference(con) -> None:
    con.executemany(
        """
        INSERT INTO ticker_alias (
            member_symbol, source, valid_from, query_symbol, valid_to, note
        ) VALUES (?, 'alpaca', ?, 'X', ?, NULL)
        """,
        [
            ("OPEN", date(2020, 1, 1), None),
            ("FUTURE", HOLD, None),
            ("CLIP", date(2024, 1, 1), date(2026, 6, 1)),
            ("EXACT", date(2024, 6, 1), HOLD),
            ("SHORT", date(2024, 1, 1), date(2024, 6, 1)),
        ],
    )
    con.executemany(
        """
        INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
        VALUES (?, ?, ?, 1, 'Co', 'sec_tickers')
        """,
        [
            ("OPEN", date(2020, 1, 1), None),
            ("FUTURE", HOLD, None),
            ("CLIP", date(2024, 1, 1), date(2026, 6, 1)),
        ],
    )
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES (?, 4.5), (?, 9.9)",
        [LAST, HOLD],
    )
    _filings(con)


def _filings(con) -> None:
    con.executemany(
        """
        INSERT INTO sec_filing (
            accession, cik, form, filing_date, report_date, acceptance_json
        ) VALUES (?, 1, '8-K', ?, ?, ?)
        """,
        [
            ("F-ok", LAST, date(2026, 3, 31), "2026-04-30T21:00:00.000Z"),
            ("F-hold", HOLD, HOLD, "2026-05-01T00:00:00.000Z"),
            ("F-bad", date(2026, 4, 1), None, "later"),
            ("F-filedate", HOLD, date(2026, 4, 29), "2026-04-29T12:00:00.000Z"),
            ("F-report", date(2026, 4, 28), HOLD, "2026-04-28T12:00:00.000Z"),
        ],
    )
    con.executemany(
        """
        INSERT INTO sec_document (accession, acceptance_header, release_date)
        VALUES (?, ?, ?)
        """,
        [
            ("D-ok", "20260430210000", LAST),
            ("D-hold", "20260501000000", HOLD),
            ("D-release", "20260430120000", HOLD),
            ("D-bad", "nope", None),
        ],
    )
    con.executemany(
        """
        INSERT INTO sec_fact (
            cik, tag, unit, start_date, end_date, accession, value, filed
        ) VALUES (1, 'EarningsPerShareDiluted', 'USD/shares', ?, ?, ?, 1.5, ?)
        """,
        [
            (date(2026, 1, 1), date(2026, 3, 31), "A1", LAST),
            (date(2026, 1, 1), date(2026, 3, 31), "A2", HOLD),
            (date(2026, 1, 1), HOLD, "A3", date(2026, 4, 15)),
        ],
    )


def _columns(con, table: str) -> list[tuple[str, str]]:
    return con.execute(
        """
        SELECT column_name, data_type
        FROM duckdb_columns()
        WHERE schema_name = 'main' AND table_name = ?
        ORDER BY column_index
        """,
        [table],
    ).fetchall()
