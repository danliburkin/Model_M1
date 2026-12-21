"""Option upsert keeps a stored strike when a refetch sends NULL."""

from datetime import date

from v2 import config, db, option_store


def _con():
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    return con


def test_a_refetch_with_a_null_strike_keeps_the_stored_value() -> None:
    con = _con()
    expiry = date(2024, 6, 21)
    start, end = date(2024, 6, 3), date(2024, 6, 4)
    contract = ("AAPL240621C00100000", "AAPL", expiry, "C", 100.0, "AAPL", 100, True, None)
    bar = ("AAPL240621C00100000", date(2024, 6, 3), 1, 1, 1, 1, 1, 1, 1)
    option_store.replace_pair(con, "AAPL", expiry, start, end, [contract], [bar])
    blank = ("AAPL240621C00100000", "AAPL", expiry, "C", None, "AAPL", 100, True, None)
    option_store.replace_pair(con, "AAPL", expiry, start, end, [blank], [bar])
    strike = con.execute("SELECT strike FROM option_contract").fetchone()[0]
    assert strike == 100.0
