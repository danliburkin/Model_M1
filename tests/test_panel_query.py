"""Panel map and Company queries on a tiny research database."""

import pytest

from app import panel_query
from tests.panel_db import DAY, NEXT, PREV, research
from v2 import config


@pytest.fixture
def con():
    connection = research()
    try:
        yield connection
    finally:
        connection.close()


def test_panel_span_and_rows_follow_member_sessions(con) -> None:
    assert panel_query.panel_span(con) == (PREV, NEXT)
    rows = panel_query.panel_rows(con, PREV, NEXT)
    assert [(row["ticker"], row["date"]) for row in rows] == [
        ("AAPL", PREV),
        ("AAPL", DAY),
        ("AAPL", NEXT),
        ("MSFT", DAY),
        ("MSFT", NEXT),
    ]
    assert "QQQ" not in {row["ticker"] for row in rows}
    kept = rows[1]
    assert kept["atm30"] == pytest.approx(0.30)
    assert kept["skew30"] == pytest.approx(0.02)
    assert kept["term"] == pytest.approx(0.01)
    assert kept["usable"] is True
    assert kept["eligible"] is True
    missing = rows[2]
    assert missing["atm30"] is None
    assert missing["usable"] is False
    empty = panel_query.panel_rows(con, NEXT, PREV)
    assert empty == []


def test_the_date_range_keeps_only_those_sessions(con) -> None:
    rows = panel_query.panel_rows(con, DAY, DAY)
    assert [(row["ticker"], row["date"]) for row in rows] == [
        ("AAPL", DAY),
        ("MSFT", DAY),
    ]


def test_company_tickers_include_qqq_and_the_series_keeps_nulls(con) -> None:
    assert panel_query.company_tickers(con) == ["AAPL", "MSFT", "QQQ"]
    series = panel_query.company_series(con, "AAPL")
    assert [row["date"] for row in series] == [PREV, DAY, NEXT]
    assert series[1]["atm30"] == pytest.approx(0.30)
    assert series[2]["atm30"] is None
    qqq = panel_query.company_series(con, "QQQ")
    assert [row["date"] for row in qqq] == [DAY]
    assert qqq[0]["atm30"] == pytest.approx(0.18)
    assert panel_query.company_series(con, "NVDA") == []


def test_day0_dates_are_kept_events_only(con) -> None:
    assert panel_query.day0_dates(con, "AAPL") == [DAY]
    assert panel_query.day0_dates(con, "MSFT") == []
    assert panel_query.day0_dates(con, "QQQ") == [DAY]


def test_map_fields_are_the_build_features_and_flags() -> None:
    assert panel_query.map_fields() == config.PANEL_MAP_FIELDS
    assert panel_query.map_fields() == ("atm30", "skew30", "term", "usable", "eligible")


def test_queries_do_not_read_returns_or_labels(con) -> None:
    text = " ".join(
        [
            panel_query._PANEL_ROWS,
            panel_query._COMPANY_SERIES,
            panel_query._DAY0,
        ]
    ).lower()
    for word in ("log_return", "sue", "surge", "realized", "car"):
        assert word not in text
    columns = panel_query.panel_rows(con, DAY, DAY)[0].keys()
    assert "log_return" not in columns
