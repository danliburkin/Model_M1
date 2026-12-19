"""Surface, Panel map and Company pages. Run: streamlit run app/gui.py

The research database is opened read-only. The pages show no returns.
"""

from __future__ import annotations

from datetime import date

import streamlit as st

from app.panel_figures import company_figures, panel_heatmap
from app.panel_query import (
    company_series,
    company_tickers,
    day0_dates,
    map_fields,
    panel_rows,
    panel_span,
)
from app.surface_figures import feature_table, smile_figures, surface_figure
from app.surface_query import contract_points, feature_dates, feature_row, smile_fits, tickers
from v2 import config, db

_PAGES = ("Surface", "Panel map", "Company")


def main() -> None:
    st.set_page_config(page_title="Model M1", layout="wide")
    page = st.sidebar.radio("Page", _PAGES)
    st.title(page)
    if not config.RESEARCH_DB.exists():
        st.error("No research database yet. Run export, then surface.")
        return
    if page == "Surface":
        _surface_page()
    elif page == "Panel map":
        _panel_page()
    else:
        _company_page()


def research_con():
    """The page never writes. The research file is opened read-only."""
    return db.connect("research", read_only=True)


def _surface_page() -> None:
    names = _tickers()
    if not names:
        st.info("No surface features are stored.")
        return
    ticker = st.selectbox("Ticker", names)
    _show_ticker(ticker)


def _show_ticker(ticker: str) -> None:
    dates = _dates(ticker)
    if not dates:
        st.info("This ticker has no session with features.")
        return
    day = st.select_slider("Session", options=dates, value=dates[-1])
    _show_day(ticker, day)


def _show_day(ticker: str, day: date) -> None:
    fits = _fits(ticker, day)
    st.plotly_chart(surface_figure(fits), use_container_width=True)
    for chart in smile_figures(fits, _points(ticker, day)):
        st.plotly_chart(chart, use_container_width=True)
    st.dataframe(feature_table(_feature(ticker, day)), hide_index=True)


def _panel_page() -> None:
    span = _panel_span()
    if span is None:
        st.info("No panel rows are stored. Run export, then surface.")
        return
    field = st.selectbox("Field", map_fields())
    start, end = _date_range(span)
    if start > end:
        st.error("The start date is after the end date.")
        return
    st.plotly_chart(panel_heatmap(_panel_rows(start, end), field), use_container_width=True)


def _date_range(span: tuple[date, date]) -> tuple[date, date]:
    first, last = span
    start = st.date_input("Start", value=first, min_value=first, max_value=last)
    end = st.date_input("End", value=last, min_value=first, max_value=last)
    return start, end


def _company_page() -> None:
    names = _company_tickers()
    if not names:
        st.info("No company rows are stored. Run export, then surface.")
        return
    ticker = st.selectbox("Ticker", names)
    series = _company_series(ticker)
    if not series:
        st.info("This ticker has no session to draw.")
        return
    for chart in company_figures(series, _day0_dates(ticker)):
        st.plotly_chart(chart, use_container_width=True)


@st.cache_data
def _tickers() -> list[str]:
    con = research_con()
    try:
        return tickers(con)
    finally:
        con.close()


@st.cache_data
def _dates(ticker: str) -> list[date]:
    con = research_con()
    try:
        return feature_dates(con, ticker)
    finally:
        con.close()


@st.cache_data
def _fits(ticker: str, day: date) -> list[dict]:
    con = research_con()
    try:
        return smile_fits(con, ticker, day)
    finally:
        con.close()


@st.cache_data
def _points(ticker: str, day: date) -> list[dict]:
    con = research_con()
    try:
        return contract_points(con, ticker, day)
    finally:
        con.close()


@st.cache_data
def _feature(ticker: str, day: date) -> dict | None:
    con = research_con()
    try:
        return feature_row(con, ticker, day)
    finally:
        con.close()


@st.cache_data
def _panel_span() -> tuple[date, date] | None:
    con = research_con()
    try:
        return panel_span(con)
    finally:
        con.close()


@st.cache_data
def _panel_rows(start: date, end: date) -> list[dict]:
    con = research_con()
    try:
        return panel_rows(con, start, end)
    finally:
        con.close()


@st.cache_data
def _company_tickers() -> list[str]:
    con = research_con()
    try:
        return company_tickers(con)
    finally:
        con.close()


@st.cache_data
def _company_series(ticker: str) -> list[dict]:
    con = research_con()
    try:
        return company_series(con, ticker)
    finally:
        con.close()


@st.cache_data
def _day0_dates(ticker: str) -> list[date]:
    con = research_con()
    try:
        return day0_dates(con, ticker)
    finally:
        con.close()


if __name__ == "__main__":
    main()
