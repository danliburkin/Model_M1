"""Surface figures built from a tiny research database. Streamlit is not started."""

import math

import pandas as pd
import pytest

from app import surface_figures, surface_query
from tests.surface_db import DAY, NEXT, research
from v2 import config


@pytest.fixture
def con():
    connection = research()
    try:
        yield connection
    finally:
        connection.close()


def test_z_grid_runs_from_minus_one_and_a_half_to_plus() -> None:
    zs = surface_figures.z_grid()
    assert zs[0] == -config.SMILE_ABS_Z
    assert zs[-1] == config.SMILE_ABS_Z
    assert zs[1] - zs[0] == pytest.approx(config.SURFACE_Z_STEP)
    assert 0.0 in zs


def test_surface_leaves_nan_outside_each_kept_fit(con) -> None:
    fits = surface_query.smile_fits(con, "AAPL", DAY)
    zs, days, grid = surface_figures.surface_grid(fits)
    assert days == [30, 60]
    fit = fits[0]
    # k = z · a · √T. 0.5 is inside this smile's k range; 0.6 is past k_max.
    inside = 0.5 * fit["a"] * math.sqrt(fit["t_years"])
    outside = 0.6 * fit["a"] * math.sqrt(fit["t_years"])
    assert inside <= fit["k_max"]
    assert outside > fit["k_max"]
    expected = fit["a"] + fit["b"] * inside + fit["c"] * inside * inside
    assert grid[0][zs.index(0.0)] == pytest.approx(fit["a"])
    assert grid[0][zs.index(0.5)] == pytest.approx(expected)
    assert math.isnan(grid[0][zs.index(0.6)])
    assert math.isnan(grid[0][0])
    assert math.isnan(grid[0][-1])
    # The 60-day smile is flat and its k range covers z = 1.5.
    assert grid[1][zs.index(0.0)] == pytest.approx(0.31)
    assert grid[1][-1] == pytest.approx(0.31)
    figure = surface_figures.surface_figure(fits)
    assert figure.data[0].type == "surface"
    assert list(figure.data[0].y) == [30, 60]
    assert math.isnan(figure.data[0].z[0][0])
    assert figure.data[0].z[0][zs.index(0.0)] == pytest.approx(0.30)


def test_one_kept_smile_is_a_line_that_breaks_outside_the_fit(con) -> None:
    fits = [fit for fit in surface_query.smile_fits(con, "AAPL", DAY) if fit["days"] == 30]
    figure = surface_figures.surface_figure(fits)
    assert figure.data[0].type == "scatter3d"
    assert figure.data[0].connectgaps is False
    assert figure.data[0].y[0] == 30
    assert math.isnan(figure.data[0].z[0])
    center = surface_figures.z_grid().index(0.0)
    assert figure.data[0].z[center] == pytest.approx(0.30)


def test_a_session_with_no_smile_draws_an_empty_surface(con) -> None:
    fits = surface_query.smile_fits(con, "AAPL", NEXT)
    figure = surface_figures.surface_figure(fits)
    assert figure.data[0].type == "scatter3d"
    assert figure.data[0].x == ()


def test_each_expiry_has_dots_and_the_quadratic_stops_at_the_data(con) -> None:
    fits = surface_query.smile_fits(con, "AAPL", DAY)
    points = surface_query.contract_points(con, "AAPL", DAY)
    charts = surface_figures.smile_figures(fits, points)
    assert len(charts) == 4
    near = charts[0]
    assert near.data[0].name == "contract IV"
    assert list(near.data[0].x) == pytest.approx([-0.04, 0.04])
    assert list(near.data[0].y) == pytest.approx([0.32, 0.28])
    assert near.data[1].name == "fit"
    ks = list(near.data[1].x)
    ivs = list(near.data[1].y)
    assert ks[0] == pytest.approx(-0.05)
    assert ks[-1] == pytest.approx(0.05)
    for k, iv in zip(ks, ivs):
        assert iv == pytest.approx(0.30 - 0.10 * k + 0.30 * k * k)
    assert "kept" in near.layout.title.text
    # Coefficients were stored, so the rejected 90-day smile still has a line.
    assert charts[2].data[1].name == "fit"
    assert config.STATUS_TOO_FEW_POINTS in charts[2].layout.title.text
    # No coefficients: dots only.
    assert len(charts[3].data) == 1
    assert list(charts[3].data[0].y) == pytest.approx([0.41])
    assert config.STATUS_TOO_FEW_POINTS in charts[3].layout.title.text


def test_feature_table_names_the_columns_and_a_null_status(con) -> None:
    kept = surface_figures.feature_table(surface_query.feature_row(con, "AAPL", DAY))
    assert list(kept.columns) == ["ATM30", "SKEW30", "TERM", "ATM60", "status"]
    assert kept.iloc[0]["ATM30"] == pytest.approx(0.30)
    assert kept.iloc[0]["status"] == "kept"
    blocked = surface_figures.feature_table(surface_query.feature_row(con, "AAPL", NEXT))
    assert blocked.iloc[0]["status"] == config.STATUS_NO_BRACKET
    assert pd.isna(blocked.iloc[0]["ATM30"])
    empty = surface_figures.feature_table(None)
    assert list(empty.columns) == list(kept.columns)
    assert empty.empty
