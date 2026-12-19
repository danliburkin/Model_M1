"""Plotly figures for the Panel map and Company pages. No Streamlit here."""

from __future__ import annotations

import math

import plotly.graph_objects as go

from v2 import config

_FEATURE_LABELS = {
    "atm30": "ATM30",
    "skew30": "SKEW30",
    "term": "TERM",
    "usable": "usable",
    "eligible": "eligible",
}


def heatmap_grid(rows: list[dict], field: str) -> tuple[list[str], list, list[list[float]]]:
    """Tickers, dates, and the chosen field. A missing cell is NaN. Flags are 0 or 1."""
    _check_field(field)
    tickers = sorted({row["ticker"] for row in rows})
    dates = sorted({row["date"] for row in rows})
    lookup = {(row["ticker"], row["date"]): row[field] for row in rows}
    grid = []
    for ticker in tickers:
        line = []
        for day in dates:
            line.append(_cell(lookup.get((ticker, day)), field))
        grid.append(line)
    return tickers, dates, grid


def panel_heatmap(rows: list[dict], field: str):
    """Tickers on y, dates on x, the chosen feature or flag as the colour."""
    tickers, dates, grid = heatmap_grid(rows, field)
    figure = go.Figure(data=[go.Heatmap(
        x=dates,
        y=tickers,
        z=grid,
        colorbar={"title": _FEATURE_LABELS[field]},
        hoverongaps=False,
    )])
    figure.update_layout(
        title=_FEATURE_LABELS[field],
        xaxis_title="date",
        yaxis_title="ticker",
        yaxis={"autorange": "reversed"},
    )
    return figure


def company_figures(series: list[dict], day0s: list) -> list:
    """One chart each for ATM30, SKEW30 and TERM, with a line on each day-0 date."""
    charts = []
    for field in config.COMPANY_FEATURES:
        charts.append(company_figure(series, field, day0s))
    return charts


def company_figure(series: list[dict], field: str, day0s: list):
    """The feature over time. A null day breaks the line. Day-0 dates are vertical lines."""
    if field not in config.COMPANY_FEATURES:
        raise ValueError(field)
    dates = [row["date"] for row in series]
    values = [_cell(row[field], field) for row in series]
    figure = go.Figure()
    figure.add_trace(go.Scatter(
        x=dates,
        y=values,
        mode="lines+markers",
        connectgaps=False,
        name=_FEATURE_LABELS[field],
    ))
    for day in day0s:
        figure.add_vline(x=day, line_dash="dot", line_color="#888888")
    figure.update_layout(
        title=_FEATURE_LABELS[field],
        xaxis_title="date",
        yaxis_title=_FEATURE_LABELS[field],
    )
    return figure


def _check_field(field: str) -> None:
    if field not in config.PANEL_MAP_FIELDS:
        raise ValueError(field)


def _cell(value, field: str) -> float:
    if value is None:
        return math.nan
    if field in config.PANEL_MAP_FLAGS:
        return 1.0 if value else 0.0
    return float(value)
