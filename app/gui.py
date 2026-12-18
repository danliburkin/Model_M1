"""Surface page. Run: streamlit run app/gui.py

The research database is opened read-only. The page shows no returns.
"""

from __future__ import annotations

from datetime import date

import streamlit as st

from app.surface_figures import feature_table, smile_figures, surface_figure
from app.surface_query import contract_points, feature_dates, feature_row, smile_fits, tickers
from v2 import config, db


def main() -> None:
    st.set_page_config(page_title="Surface", layout="wide")
    st.title("Surface")
    if not config.RESEARCH_DB.exists():
        st.error("No research database yet. Run export, then surface.")
        return
    names = _tickers()
    if not names:
        st.info("No surface features are stored.")
        return
    ticker = st.selectbox("Ticker", names)
    _show_ticker(ticker)


def research_con():
    """The page never writes. The research file is opened read-only."""
    return db.connect("research", read_only=True)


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


if __name__ == "__main__":
    main()
