"""Plotly figures for the Surface page. No Streamlit here, so tests can call them."""

from __future__ import annotations

import math

import pandas as pd
import plotly.graph_objects as go

from v2 import config, surface

_FEATURE_COLUMNS = (
    ("atm30", "ATM30"),
    ("skew30", "SKEW30"),
    ("term", "TERM"),
    ("atm60", "ATM60"),
    ("status", "status"),
)


def z_grid() -> list[float]:
    """z from −1.5 to 1.5, inclusive, in steps of SURFACE_Z_STEP."""
    step = config.SURFACE_Z_STEP
    count = int(round((2 * config.SMILE_ABS_Z) / step))
    return [round(-config.SMILE_ABS_Z + i * step, 10) for i in range(count + 1)]


def surface_grid(fits: list[dict]) -> tuple[list[float], list[int], list[list[float]]]:
    """z values, days of each kept smile, and IV. Missing outside that smile's k range."""
    zs = z_grid()
    kept = [fit for fit in fits if fit["status"] is None]
    days = [fit["days"] for fit in kept]
    grid = []
    for fit in kept:
        row = []
        for z in zs:
            vol = surface.iv_at(fit, z)
            row.append(math.nan if vol is None else vol)
        grid.append(row)
    return zs, days, grid


def surface_figure(fits: list[dict]):
    """3D IV of the kept smiles. One smile is a line; two or more are a surface."""
    zs, days, grid = surface_grid(fits)
    figure = go.Figure(data=[_surface_trace(zs, days, grid)])
    figure.update_layout(title="IV surface", scene=_scene())
    return figure


def smile_curve(fit: dict) -> tuple[list[float], list[float]]:
    """k and fitted IV from k_min to k_max. Empty when this smile was not fitted."""
    if fit["a"] is None or fit["b"] is None or fit["c"] is None:
        return [], []
    if fit["k_min"] is None or fit["k_max"] is None:
        return [], []
    ks = _ks(fit["k_min"], fit["k_max"])
    ivs = [fit["a"] + fit["b"] * k + fit["c"] * k * k for k in ks]
    return ks, ivs


def smile_figure(points: list[dict], fit: dict):
    """Contract vols as dots and the quadratic as a line, on k = ln(K/F)."""
    figure = go.Figure()
    figure.add_trace(go.Scatter(
        x=[point["k"] for point in points],
        y=[point["iv"] for point in points],
        mode="markers",
        name="contract IV",
        text=[f"{point['type']} {point['strike']:g}" for point in points],
        hovertemplate="%{text}<br>k=%{x:.4f}<br>IV=%{y:.4f}<extra></extra>",
    ))
    curve_k, curve_iv = smile_curve(fit)
    if curve_k:
        figure.add_trace(go.Scatter(x=curve_k, y=curve_iv, mode="lines", name="fit"))
    figure.update_layout(
        title=_smile_title(fit),
        xaxis_title="k = ln(K/F)",
        yaxis_title="IV",
    )
    return figure


def smile_figures(fits: list[dict], points: list[dict]) -> list:
    """One chart per stored smile, in the same order as the fits."""
    grouped: dict = {}
    for point in points:
        grouped.setdefault(point["expiry"], []).append(point)
    charts = []
    for fit in fits:
        charts.append(smile_figure(grouped.get(fit["expiry"], []), fit))
    return charts


def feature_table(row: dict | None) -> pd.DataFrame:
    """One row: ATM30, SKEW30, TERM, ATM60 and the status. NULL status is kept."""
    columns = [label for _key, label in _FEATURE_COLUMNS]
    if row is None:
        return pd.DataFrame(columns=columns)
    values = {}
    for key, label in _FEATURE_COLUMNS:
        value = row[key]
        if key == "status" and value is None:
            value = "kept"
        values[label] = value
    return pd.DataFrame([values])


def _surface_trace(zs: list[float], days: list[int], grid: list[list[float]]):
    # A surface needs two expiries. One kept smile is drawn as a line with gaps.
    if len(days) >= 2:
        return go.Surface(x=zs, y=days, z=grid, colorbar={"title": "IV"})
    if len(days) == 1:
        return go.Scatter3d(
            x=zs,
            y=[days[0]] * len(zs),
            z=grid[0],
            mode="lines",
            connectgaps=False,
            name=f"{days[0]} days",
        )
    return go.Scatter3d(x=[], y=[], z=[])


def _scene() -> dict:
    return {
        "xaxis_title": "z",
        "yaxis_title": "days to expiry",
        "zaxis_title": "IV",
    }


def _ks(k_min: float, k_max: float) -> list[float]:
    count = config.SMILE_CURVE_POINTS
    if count < 2 or k_min == k_max:
        return [k_min]
    step = (k_max - k_min) / (count - 1)
    ks = [k_min + i * step for i in range(count)]
    ks[-1] = k_max
    return ks


def _smile_title(fit: dict) -> str:
    status = fit["status"] if fit["status"] else "kept"
    return f"{fit['expiry']}  {fit['days']} days  {status}"
