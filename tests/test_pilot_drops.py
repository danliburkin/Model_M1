"""Filter drops and contract drops for the pilot window."""

from datetime import date

from tests.pilot_db import research

from v2 import config, pilot_drops, pilot_rank


def test_listed_expiries_match_the_option_pull() -> None:
    first, last = pilot_drops.listed_expiries()
    assert first == date(2025, 2, 10)
    assert last == date(2025, 6, 28)


def test_each_filter_is_counted_once() -> None:
    con = research()
    names = pilot_rank.pilot_names(con)
    found = {
        (row.ticker, row.expiry.isoformat()): row.counts
        for row in pilot_drops.drop_rows(con, names)
    }
    assert found[("CCC", "2025-02-06")] == {config.FILTER_DAYS: 1}
    march = found[("CCC", "2025-03-21")]
    assert march[config.FILTER_TRADES] == 1
    assert march[config.FILTER_VWAP] == 1
    assert march[config.FILTER_STRIKE] == 1
    assert march[config.FILTER_OTM] == 1
    assert march[config.FILTER_MARKET] == 1
    assert config.FILTER_DAYS not in march
    con.close()


def test_contract_drops_stay_inside_the_pilot_list() -> None:
    con = research()
    names = pilot_rank.pilot_names(con)
    rows = [
        (row.ticker, row.expiry.isoformat(), row.reason, row.contracts)
        for row in pilot_drops.contract_drops(con, names)
    ]
    assert rows == [
        ("CCC", "2025-02-10", "root_symbol", 1),
        ("CCC", "2025-03-21", "size", 1),
        ("CCC", "2025-06-28", "symbol", 1),
    ]
    con.close()
