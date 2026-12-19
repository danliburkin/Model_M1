"""Panel map and Company figures from a tiny research database. Streamlit is not started."""

import math

import pytest

from app import panel_figures, panel_query
from tests.panel_db import DAY, NEXT, PREV, research


@pytest.fixture
def con():
    connection = research()
    try:
        yield connection
    finally:
        connection.close()


def test_heatmap_is_tickers_by_dates_and_leaves_a_gap(con) -> None:
    rows = panel_query.panel_rows(con, PREV, NEXT)
    tickers, dates, grid = panel_figures.heatmap_grid(rows, "atm30")
    assert tickers == ["AAPL", "MSFT"]
    assert dates == [PREV, DAY, NEXT]
    assert grid[0][0] == pytest.approx(0.28)
    assert grid[0][1] == pytest.approx(0.30)
    assert math.isnan(grid[0][2])
    assert math.isnan(grid[1][0])
    assert grid[1][1] == pytest.approx(0.25)
    figure = panel_figures.panel_heatmap(rows, "atm30")
    assert figure.data[0].type == "heatmap"
    assert list(figure.data[0].y) == ["AAPL", "MSFT"]
    assert list(figure.data[0].x) == [PREV, DAY, NEXT]
    assert figure.layout.yaxis.autorange == "reversed"


def test_flag_heatmap_draws_usable_as_zero_or_one(con) -> None:
    rows = panel_query.panel_rows(con, DAY, NEXT)
    _tickers, _dates, grid = panel_figures.heatmap_grid(rows, "usable")
    assert grid[0] == [1.0, 0.0]
    assert grid[1][0] == 1.0
    assert math.isnan(grid[1][1])
    eligible = panel_figures.heatmap_grid(rows, "eligible")[2]
    assert eligible[0] == [1.0, 1.0]
    assert eligible[1][0] == 0.0


def test_an_unknown_map_field_is_rejected(con) -> None:
    rows = panel_query.panel_rows(con, DAY, DAY)
    with pytest.raises(ValueError):
        panel_figures.heatmap_grid(rows, "atm60")
    with pytest.raises(ValueError):
        panel_figures.panel_heatmap(rows, "log_return")


def test_company_charts_break_on_a_null_and_mark_day0(con) -> None:
    series = panel_query.company_series(con, "AAPL")
    day0s = panel_query.day0_dates(con, "AAPL")
    charts = panel_figures.company_figures(series, day0s)
    assert [chart.layout.title.text for chart in charts] == ["ATM30", "SKEW30", "TERM"]
    atm = charts[0]
    assert list(atm.data[0].x) == [PREV, DAY, NEXT]
    assert atm.data[0].y[0] == pytest.approx(0.28)
    assert atm.data[0].y[1] == pytest.approx(0.30)
    assert math.isnan(atm.data[0].y[2])
    assert atm.data[0].connectgaps is False
    assert len(atm.layout.shapes) == 1
    assert atm.layout.shapes[0].x0 == DAY
    skew = charts[1]
    assert skew.data[0].y[1] == pytest.approx(0.02)
    term = charts[2]
    assert term.data[0].y[1] == pytest.approx(0.01)


def test_a_dropped_event_draws_no_day0_line(con) -> None:
    series = panel_query.company_series(con, "MSFT")
    charts = panel_figures.company_figures(series, panel_query.day0_dates(con, "MSFT"))
    assert charts[0].layout.shapes == ()
    assert list(charts[0].data[0].x) == [DAY, NEXT]
    assert math.isnan(charts[0].data[0].y[1])


def test_an_unknown_company_field_is_rejected(con) -> None:
    series = panel_query.company_series(con, "AAPL")
    with pytest.raises(ValueError):
        panel_figures.company_figure(series, "atm60", [])
