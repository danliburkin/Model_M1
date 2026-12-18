"""Surface page queries on a tiny research database."""

import pytest

from app import surface_query
from tests.surface_db import DAY, NEXT, research
from v2 import config


@pytest.fixture
def con():
    connection = research()
    try:
        yield connection
    finally:
        connection.close()


def test_tickers_and_dates_follow_the_feature_rows(con) -> None:
    assert surface_query.tickers(con) == ["AAPL", "MSFT"]
    assert surface_query.feature_dates(con, "AAPL") == [DAY, NEXT]
    assert surface_query.feature_dates(con, "MSFT") == [DAY]
    assert surface_query.feature_dates(con, "QQQ") == []


def test_fits_keep_rejected_smiles_and_drop_unsolved_vols(con) -> None:
    fits = surface_query.smile_fits(con, "AAPL", DAY)
    assert [fit["days"] for fit in fits] == [30, 60, 90, 120]
    assert [fit["status"] for fit in fits] == [
        None, None, config.STATUS_TOO_FEW_POINTS, config.STATUS_TOO_FEW_POINTS,
    ]
    assert fits[0]["a"] == pytest.approx(0.30)
    assert fits[3]["a"] is None
    points = surface_query.contract_points(con, "AAPL", DAY)
    assert [(point["expiry"], point["k"], point["iv"]) for point in points] == [
        (fits[0]["expiry"], -0.04, pytest.approx(0.32)),
        (fits[0]["expiry"], 0.04, pytest.approx(0.28)),
        (fits[1]["expiry"], 0.0, pytest.approx(0.31)),
        (fits[2]["expiry"], 0.0, pytest.approx(0.40)),
        (fits[3]["expiry"], -0.02, pytest.approx(0.41)),
    ]
    assert surface_query.smile_fits(con, "AAPL", NEXT) == []


def test_feature_row_returns_nulls_and_the_status(con) -> None:
    kept = surface_query.feature_row(con, "AAPL", DAY)
    assert kept["atm30"] == pytest.approx(0.30)
    assert kept["skew30"] == pytest.approx(0.02)
    assert kept["term"] == pytest.approx(0.01)
    assert kept["atm60"] == pytest.approx(0.31)
    assert kept["status"] is None
    missing = surface_query.feature_row(con, "AAPL", NEXT)
    assert missing["atm30"] is None
    assert missing["status"] == config.STATUS_NO_BRACKET
    assert surface_query.feature_row(con, "QQQ", DAY) is None
