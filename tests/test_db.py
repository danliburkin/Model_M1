"""The raw schema applies twice, and the tables match BUILD §1.1."""

from datetime import date

import duckdb
import pytest

from v2 import config, db

# column name -> DuckDB type. Key order is the column order.
TABLES = {
    "session": {
        "pk": ["date"],
        "columns": {"date": "DATE", "prev_date": "DATE", "next_date": "DATE"},
    },
    "member_day": {
        "pk": ["date", "ticker"],
        "columns": {"date": "DATE", "ticker": "VARCHAR"},
    },
    "ticker_alias": {
        "pk": ["member_symbol", "source", "valid_from"],
        "columns": {
            "member_symbol": "VARCHAR",
            "source": "VARCHAR",
            "valid_from": "DATE",
            "query_symbol": "VARCHAR",
            "valid_to": "DATE",
            "note": "VARCHAR",
        },
    },
    "cik_map": {
        "pk": ["ticker", "valid_from"],
        "columns": {
            "ticker": "VARCHAR",
            "valid_from": "DATE",
            "valid_to": "DATE",
            "cik": "BIGINT",
            "company": "VARCHAR",
            "origin": "VARCHAR",
        },
    },
    "alpaca_stock_bar": {
        "pk": ["ticker", "date", "adjustment"],
        "columns": {
            "ticker": "VARCHAR",
            "date": "DATE",
            "adjustment": "VARCHAR",
            "open": "DOUBLE",
            "high": "DOUBLE",
            "low": "DOUBLE",
            "close": "DOUBLE",
            "volume": "DOUBLE",
            "vwap": "DOUBLE",
            "trades": "BIGINT",
        },
    },
    "tiingo_daily": {
        "pk": ["ticker", "date"],
        "columns": {
            "ticker": "VARCHAR",
            "date": "DATE",
            "open": "DOUBLE",
            "high": "DOUBLE",
            "low": "DOUBLE",
            "close": "DOUBLE",
            "volume": "DOUBLE",
            "adj_open": "DOUBLE",
            "adj_high": "DOUBLE",
            "adj_low": "DOUBLE",
            "adj_close": "DOUBLE",
            "adj_volume": "DOUBLE",
            "div_cash": "DOUBLE",
            "split_factor": "DOUBLE",
        },
    },
    "option_contract": {
        "pk": ["contract"],
        "columns": {
            "contract": "VARCHAR",
            "underlying": "VARCHAR",
            "expiry": "DATE",
            "type": "VARCHAR",
            "strike": "DOUBLE",
            "root_symbol": "VARCHAR",
            "size": "INTEGER",
            "kept": "BOOLEAN",
            "drop_reason": "VARCHAR",
        },
    },
    "option_bar": {
        "pk": ["contract", "date"],
        "columns": {
            "contract": "VARCHAR",
            "date": "DATE",
            "open": "DOUBLE",
            "high": "DOUBLE",
            "low": "DOUBLE",
            "close": "DOUBLE",
            "volume": "DOUBLE",
            "vwap": "DOUBLE",
            "trades": "BIGINT",
        },
    },
    "treasury_curve": {
        "pk": ["date"],
        "columns": {"date": "DATE", "bill_3m": "DOUBLE"},
    },
    "sec_filing": {
        "pk": ["accession"],
        "columns": {
            "accession": "VARCHAR",
            "cik": "BIGINT",
            "form": "VARCHAR",
            "items": "VARCHAR",
            "filing_date": "DATE",
            "report_date": "DATE",
            "acceptance_json": "VARCHAR",
            "primary_document": "VARCHAR",
        },
    },
    "sec_document": {
        "pk": ["accession"],
        "columns": {
            "accession": "VARCHAR",
            "acceptance_header": "VARCHAR",
            "exhibit_type": "VARCHAR",
            "release_date": "DATE",
            "exhibit_head": "VARCHAR",
            "parse_status": "VARCHAR",
        },
    },
    "sec_fact": {
        "pk": ["cik", "tag", "unit", "start_date", "end_date", "accession"],
        "columns": {
            "cik": "BIGINT",
            "tag": "VARCHAR",
            "unit": "VARCHAR",
            "start_date": "DATE",
            "end_date": "DATE",
            "accession": "VARCHAR",
            "value": "DOUBLE",
            "fy": "INTEGER",
            "fp": "VARCHAR",
            "form": "VARCHAR",
            "filed": "DATE",
        },
    },
    "sec_periodic": {
        "pk": ["cik", "accession"],
        "columns": {
            "cik": "BIGINT",
            "accession": "VARCHAR",
            "form": "VARCHAR",
            "filing_date": "DATE",
        },
    },
    "http_log": {
        "pk": [],
        "columns": {
            "called_at": "TIMESTAMP",
            "source": "VARCHAR",
            "url_without_key": "VARCHAR",
            "status": "INTEGER",
            "n_items": "BIGINT",
        },
    },
    "job_log": {
        "pk": [],
        "columns": {
            "job": "VARCHAR",
            "args": "VARCHAR",
            "started_at": "TIMESTAMP",
            "finished_at": "TIMESTAMP",
            "rows_written": "BIGINT",
            "status": "VARCHAR",
            "note": "VARCHAR",
        },
    },
}


def _schema() -> duckdb.DuckDBPyConnection:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def _columns(con: duckdb.DuckDBPyConnection, table: str) -> list[tuple[str, str]]:
    rows = con.execute(
        """
        SELECT column_name, data_type
        FROM duckdb_columns()
        WHERE schema_name = 'main' AND table_name = ?
        ORDER BY column_index
        """,
        [table],
    ).fetchall()
    return [(name, data_type) for name, data_type in rows]


def _primary_key(con: duckdb.DuckDBPyConnection, table: str) -> list[str]:
    rows = con.execute(
        """
        SELECT constraint_column_names
        FROM duckdb_constraints()
        WHERE schema_name = 'main'
          AND table_name = ?
          AND constraint_type = 'PRIMARY KEY'
        """,
        [table],
    ).fetchall()
    if not rows:
        return []
    return list(rows[0][0])


def test_old_sec_document_table_gains_exhibit_head() -> None:
    con = db.connect(":memory:")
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
    con.execute(
        """
        INSERT INTO sec_document (
            accession, acceptance_header, exhibit_type, release_date, parse_status
        )
        VALUES ('A-1', '20240201163055', 'EX-99.1', '2024-02-01', NULL)
        """
    )
    db.run_sql_file(con, config.RAW_SCHEMA)
    names = [name for name, _type in _columns(con, "sec_document")]
    row = con.execute(
        "SELECT accession, exhibit_head FROM sec_document"
    ).fetchone()
    assert "exhibit_head" in names
    assert row == ("A-1", None)


def test_raw_schema_applies_twice() -> None:
    con = _schema()
    db.run_sql_file(con, config.RAW_SCHEMA)
    names = {
        row[0]
        for row in con.execute(
            """
            SELECT table_name
            FROM duckdb_tables()
            WHERE schema_name = 'main'
            """
        ).fetchall()
    }
    assert names == set(TABLES)


def test_raw_tables_have_the_specified_columns_and_keys() -> None:
    con = _schema()
    for name, spec in TABLES.items():
        assert _columns(con, name) == list(spec["columns"].items()), name
        assert _primary_key(con, name) == spec["pk"], name


def test_replace_rows_keeps_null_text_and_one_row_per_key() -> None:
    con = duckdb.connect(":memory:")
    con.execute(
        """
        CREATE TABLE option_iv (
            contract VARCHAR, date DATE, iv DOUBLE, status VARCHAR,
            PRIMARY KEY (contract, date)
        )
        """
    )
    columns = ("contract", "date", "iv", "status")
    first = [
        ("ok", date(2024, 6, 10), 0.25, None),
        ("nosol", date(2024, 6, 10), None, "no_solution"),
    ]
    db.replace_rows(
        con, "option_iv", columns, first,
        dates=("date",), texts=("contract", "status"),
    )
    db.replace_rows(
        con, "option_iv", columns,
        [("ok", date(2024, 6, 10), 0.30, None)],
        dates=("date",), texts=("contract", "status"),
    )
    rows = con.execute(
        "SELECT contract, iv, status FROM option_iv ORDER BY contract"
    ).fetchall()
    assert rows == [("nosol", None, "no_solution"), ("ok", 0.30, None)]
    db.replace_rows(con, "option_iv", columns, [], dates=("date",), texts=("contract",))
    assert con.execute("SELECT COUNT(*) FROM option_iv").fetchone() == (2,)
    con.close()


STOCK_COLUMNS = (
    "ticker",
    "date",
    "adjustment",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "vwap",
    "trades",
)
STOCK_KEYS = ("ticker", "date", "adjustment")
OPTION_BAR_COLUMNS = (
    "contract",
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "vwap",
    "trades",
)
TIINGO_COLUMNS = (
    "ticker",
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "adj_open",
    "adj_high",
    "adj_low",
    "adj_close",
    "adj_volume",
    "div_cash",
    "split_factor",
)
CONTRACT_COLUMNS = (
    "contract",
    "underlying",
    "expiry",
    "type",
    "strike",
    "root_symbol",
    "size",
    "kept",
    "drop_reason",
)


def _old_upsert(con, table, columns, keys, rows, replace=()) -> None:
    """The S3.Fm executemany path, kept here so the bulk path can be compared."""
    if not rows:
        return
    names = ", ".join(columns)
    marks = ", ".join(["?"] * len(columns))
    conflict = ", ".join(keys)
    updates = db._keep_updates(table, columns, keys, replace)
    sql = (
        f"INSERT INTO {table} ({names}) VALUES ({marks}) "
        f"ON CONFLICT ({conflict}) DO UPDATE SET {updates}"
    )
    con.executemany(sql, rows)


def _table_rows(con, table: str) -> list:
    return con.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()


def test_bulk_upsert_stores_the_same_rows_as_the_old_path() -> None:
    stock_first = [
        ("AAPL", date(2024, 6, 3), "raw", 1.0, 1.0, 1.0, 10.0, 1.0, 1.0, 1),
        ("AAPL", date(2024, 6, 4), "raw", None, 2.0, 2.0, 11.0, None, 2.0, None),
    ]
    stock_blank = [
        ("AAPL", date(2024, 6, 3), "raw", None, None, None, None, None, None, None),
        ("AAPL", date(2024, 6, 4), "raw", 3.0, None, None, 12.0, 3.0, None, 3),
    ]
    option_first = [
        ("AAPL240621C00100000", date(2024, 6, 3), 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1),
        ("AAPL240621C00100000", date(2024, 6, 4), None, None, None, 2.0, None, None, None),
    ]
    option_blank = [
        ("AAPL240621C00100000", date(2024, 6, 3), None, None, None, None, None, None, None),
    ]
    tiingo_first = [
        (
            "NVDA",
            date(2024, 6, 10),
            1.0,
            1.0,
            1.0,
            10.0,
            1.0,
            1.0,
            1.0,
            1.0,
            1.0,
            1.0,
            0.0,
            1.0,
        ),
        (
            "NVDA",
            date(2024, 6, 11),
            None,
            None,
            None,
            11.0,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
        ),
    ]
    tiingo_blank = [
        (
            "NVDA",
            date(2024, 6, 10),
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
        ),
    ]
    contract_first = [
        ("AAPL240621C00100000", "AAPL", date(2024, 6, 21), "C", 100.0, "AAPL", 100, False, "size"),
    ]
    contract_blank = [
        ("AAPL240621C00100000", "AAPL", date(2024, 6, 21), "C", None, "AAPL", 100, True, None),
    ]
    old = _schema()
    new = _schema()
    steps = (
        ("alpaca_stock_bar", STOCK_COLUMNS, STOCK_KEYS, stock_first, ()),
        ("alpaca_stock_bar", STOCK_COLUMNS, STOCK_KEYS, stock_blank, ()),
        ("option_bar", OPTION_BAR_COLUMNS, ("contract", "date"), option_first, ()),
        ("option_bar", OPTION_BAR_COLUMNS, ("contract", "date"), option_blank, ()),
        ("tiingo_daily", TIINGO_COLUMNS, ("ticker", "date"), tiingo_first, ()),
        ("tiingo_daily", TIINGO_COLUMNS, ("ticker", "date"), tiingo_blank, ()),
        (
            "option_contract",
            CONTRACT_COLUMNS,
            ("contract",),
            contract_first,
            ("kept", "drop_reason"),
        ),
        (
            "option_contract",
            CONTRACT_COLUMNS,
            ("contract",),
            contract_blank,
            ("kept", "drop_reason"),
        ),
    )
    for table, columns, keys, rows, replace in steps:
        _old_upsert(old, table, columns, keys, rows, replace)
        db.upsert_keep(new, table, columns, keys, rows, replace)
        assert _table_rows(new, table) == _table_rows(old, table), table
    old.close()
    new.close()


def test_upsert_keep_keeps_the_last_duplicate_key() -> None:
    con = _schema()
    rows = [
        ("AAPL", date(2024, 6, 3), "raw", 1.0, 1.0, 1.0, 10.0, 1.0, 1.0, 1),
        ("AAPL", date(2024, 6, 3), "raw", 2.0, 2.0, 2.0, 11.0, 2.0, 2.0, 2),
    ]
    db.upsert_keep(con, "alpaca_stock_bar", STOCK_COLUMNS, STOCK_KEYS, rows)
    found = con.execute(
        "SELECT close, trades FROM alpaca_stock_bar"
    ).fetchall()
    assert found == [(11.0, 2)]
    con.close()


def test_delete_count_returns_the_rows_removed() -> None:
    con = _schema()
    con.execute(
        "INSERT INTO treasury_curve (date, bill_3m) VALUES ('2024-01-02', 5.0), ('2024-01-03', 5.1)"
    )
    removed = db.delete_count(
        con, "DELETE FROM treasury_curve WHERE date = ?", [date(2024, 1, 2)]
    )
    assert removed == 1
    left = con.execute("SELECT COUNT(*) FROM treasury_curve").fetchone()[0]
    assert left == 1
    con.close()


def test_run_unit_rolls_back_when_the_write_fails() -> None:
    con = _schema()

    def boom() -> None:
        con.execute("INSERT INTO treasury_curve (date, bill_3m) VALUES ('2024-01-02', 5.0)")
        raise RuntimeError("stop")

    with pytest.raises(RuntimeError, match="stop"):
        db.run_unit(con, boom)
    count = con.execute("SELECT COUNT(*) FROM treasury_curve").fetchone()[0]
    assert count == 0
    con.close()


def test_upsert_keep_does_not_replace_a_stored_value_with_null() -> None:
    con = _schema()
    columns = (
        "ticker",
        "date",
        "adjustment",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "vwap",
        "trades",
    )
    keys = ("ticker", "date", "adjustment")
    first = ("AAPL", date(2024, 6, 3), "raw", 1.0, 1.0, 1.0, 10.0, 1.0, 1.0, 1)
    db.upsert_keep(con, "alpaca_stock_bar", columns, keys, [first])
    blank = ("AAPL", date(2024, 6, 3), "raw", None, None, None, None, None, None, None)
    db.upsert_keep(con, "alpaca_stock_bar", columns, keys, [blank])
    row = con.execute(
        "SELECT close, volume FROM alpaca_stock_bar WHERE ticker = 'AAPL'"
    ).fetchone()
    assert row == (10.0, 1.0)
    newer = ("AAPL", date(2024, 6, 3), "raw", 2.0, 2.0, 2.0, 11.0, 2.0, 2.0, 2)
    db.upsert_keep(con, "alpaca_stock_bar", columns, keys, [newer])
    close = con.execute("SELECT close FROM alpaca_stock_bar").fetchone()[0]
    assert close == 11.0
    con.close()


def test_insert_or_replace_keeps_one_row_per_key() -> None:
    con = _schema()
    first = date(2024, 1, 2)
    con.execute(
        "INSERT OR REPLACE INTO session (date, prev_date, next_date) VALUES (?, NULL, NULL)",
        [first],
    )
    con.execute(
        "INSERT OR REPLACE INTO session (date, prev_date, next_date) VALUES (?, ?, ?)",
        [first, date(2023, 12, 29), date(2024, 1, 3)],
    )
    rows = con.execute("SELECT prev_date, next_date FROM session").fetchall()
    assert rows == [(date(2023, 12, 29), date(2024, 1, 3))]


def test_enumerated_values_match_the_spec() -> None:
    con = _schema()
    for form in config.FILING_FORMS:
        con.execute(
            "INSERT INTO sec_filing (accession, form) VALUES (?, ?)",
            [form, form],
        )
    for option_type in config.OPTION_TYPES:
        con.execute(
            "INSERT INTO option_contract (contract, type) VALUES (?, ?)",
            ["C" + option_type, option_type],
        )
    for adjustment in config.ADJUSTMENTS:
        con.execute(
            """
            INSERT INTO alpaca_stock_bar (ticker, date, adjustment)
            VALUES ('AAPL', '2024-01-02', ?)
            """,
            [adjustment],
        )
    for origin in config.CIK_ORIGINS:
        con.execute(
            "INSERT INTO cik_map (ticker, valid_from, origin) VALUES (?, '2024-01-02', ?)",
            [origin, origin],
        )
    for form in config.PERIODIC_FORMS:
        con.execute(
            "INSERT INTO sec_periodic (cik, accession, form) VALUES (1, ?, ?)",
            [form, form],
        )
    with pytest.raises(duckdb.ConstraintException):
        con.execute("INSERT INTO sec_filing (accession, form) VALUES ('x', '10-K')")
    with pytest.raises(duckdb.ConstraintException):
        con.execute(
            "INSERT INTO sec_periodic (cik, accession, form) VALUES (1, 'x', '8-K')"
        )
    with pytest.raises(duckdb.ConstraintException):
        con.execute("INSERT INTO option_contract (contract, type) VALUES ('x', 'call')")
    with pytest.raises(duckdb.ConstraintException):
        con.execute(
            """
            INSERT INTO alpaca_stock_bar (ticker, date, adjustment)
            VALUES ('AAPL', '2024-01-03', 'split')
            """
        )
    with pytest.raises(duckdb.ConstraintException):
        con.execute(
            """
            INSERT INTO cik_map (ticker, valid_from, origin)
            VALUES ('ZZ', '2024-01-02', 'wiki')
            """
        )


def test_connect_opens_named_databases(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "RAW_DB", tmp_path / "raw.duckdb")
    monkeypatch.setattr(config, "RESEARCH_DB", tmp_path / "research.duckdb")
    raw = db.connect("raw")
    db.run_sql_file(raw, config.RAW_SCHEMA)
    raw.close()
    again = db.connect("raw", read_only=True)
    count = again.execute("SELECT COUNT(*) FROM session").fetchone()[0]
    again.close()
    assert count == 0
    research = db.connect("research")
    research.close()
    assert (tmp_path / "research.duckdb").exists()
    missing = tmp_path / "missing.duckdb"
    with pytest.raises(duckdb.IOException):
        db.connect(str(missing), read_only=True)
