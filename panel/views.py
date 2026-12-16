"""Company-day views. The SQL file is this renderer, applied to the research database."""

from __future__ import annotations

from pathlib import Path

import duckdb

from panel.const import HOLDOUT_START

VIEWS_PATH = Path(__file__).resolve().parent / "views.sql"
CONTRACT_TYPES = ("call", "put")
K_BANDS = ("below", "near", "above")
DTE_BANDS = ("short", "long")
MEASURES = (
    "n_bars",
    "volume",
    "trades",
    "premium",
    "n_pairs",
    "dclose_sum",
    "dvwap_sum",
)
HOLDOUT_SQL = f"DATE '{HOLDOUT_START.isoformat()}'"


def bucket_names() -> list[str]:
    names = []
    for contract_type in CONTRACT_TYPES:
        for k_band in K_BANDS:
            for dte_band in DTE_BANDS:
                names.append(f"{contract_type}_{k_band}_{dte_band}")
    return names


def company_day_columns() -> str:
    lines = []
    for contract_type in CONTRACT_TYPES:
        for k_band in K_BANDS:
            for dte_band in DTE_BANDS:
                for measure in MEASURES:
                    name = f"{contract_type}_{k_band}_{dte_band}_{measure}"
                    lines.append(
                        "    COALESCE(MAX(CASE WHEN b.contract_type = "
                        f"'{contract_type}' AND b.k_band = '{k_band}' "
                        f"AND b.dte_band = '{dte_band}' THEN b.{measure} END), 0) "
                        f"AS {name}"
                    )
    return ",\n".join(lines)


def render_views_sql() -> str:
    columns = company_day_columns()
    return f"""
CREATE OR REPLACE VIEW exposed_bar AS
SELECT
    o.contract,
    c.underlying,
    o.date,
    c.contract_type,
    c.strike,
    c.expiry,
    o.open,
    o.high,
    o.low,
    o.close,
    o.volume,
    o.vwap,
    o.trades,
    o.source,
    s.close AS spot,
    c.strike / s.close AS k,
    date_diff('day', o.date, c.expiry) AS dte
FROM option_bar o
JOIN contract c USING (contract)
JOIN stock_bar s ON s.ticker = c.underlying AND s.date = o.date
WHERE s.close <> 0
  AND c.strike / s.close BETWEEN 0.85 AND 1.15
  AND date_diff('day', o.date, c.expiry) BETWEEN 5 AND 100
  AND o.date < {HOLDOUT_SQL};

CREATE OR REPLACE VIEW option_pair AS
SELECT
    e.*,
    x.prev_date,
    p.close AS close_prev,
    p.vwap AS vwap_prev,
    sp.close AS spot_prev,
    (
        p.close IS NOT NULL
        AND sp.close IS NOT NULL
        AND NOT EXISTS (
            SELECT 1 FROM corporate_action ca
            WHERE ca.ticker = e.underlying
              AND ca.kind = 'split'
              AND ca.ex_date > x.prev_date
              AND ca.ex_date <= e.date
        )
    ) AS is_pair
FROM exposed_bar e
JOIN xnys_session x ON x.date = e.date
LEFT JOIN option_bar p ON p.contract = e.contract AND p.date = x.prev_date
LEFT JOIN stock_bar sp ON sp.ticker = e.underlying AND sp.date = x.prev_date;

CREATE OR REPLACE VIEW chain_bucket_daily AS
SELECT
    underlying,
    date,
    contract_type,
    CASE
        WHEN k < 0.95 THEN 'below'
        WHEN k <= 1.05 THEN 'near'
        ELSE 'above'
    END AS k_band,
    CASE WHEN dte <= 35 THEN 'short' ELSE 'long' END AS dte_band,
    COUNT(*) AS n_bars,
    COALESCE(SUM(volume), 0) AS volume,
    COALESCE(SUM(trades), 0) AS trades,
    COALESCE(SUM(vwap * volume * 100), 0) AS premium,
    COALESCE(SUM(CASE WHEN is_pair THEN 1 ELSE 0 END), 0) AS n_pairs,
    COALESCE(SUM(CASE WHEN is_pair THEN (close - close_prev) / NULLIF(spot_prev, 0) END), 0)
        AS dclose_sum,
    COALESCE(SUM(
        CASE
            WHEN is_pair AND vwap IS NOT NULL AND vwap_prev IS NOT NULL
            THEN (vwap - vwap_prev) / NULLIF(spot_prev, 0)
        END
    ), 0) AS dvwap_sum
FROM option_pair
GROUP BY 1, 2, 3, 4, 5;

CREATE OR REPLACE VIEW company_day AS
SELECT
    s.ticker,
    s.date,
    x.prev_date,
    s.open AS stock_open,
    s.high AS stock_high,
    s.low AS stock_low,
    s.close AS stock_close,
    s.volume AS stock_volume,
    s.vwap AS stock_vwap,
    sp.close AS stock_close_prev,
{columns}
FROM stock_bar s
JOIN xnys_session x ON x.date = s.date
LEFT JOIN stock_bar sp ON sp.ticker = s.ticker AND sp.date = x.prev_date
LEFT JOIN chain_bucket_daily b ON b.underlying = s.ticker AND b.date = s.date
WHERE s.date < {HOLDOUT_SQL}
GROUP BY
    s.ticker, s.date, x.prev_date, s.open, s.high, s.low, s.close, s.volume, s.vwap, sp.close;
""".strip() + "\n"


def apply_views(con: duckdb.DuckDBPyConnection) -> None:
    from panel.db import run_script

    run_script(con, VIEWS_PATH.read_text())
