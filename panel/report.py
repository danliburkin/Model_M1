"""Aggregates only. Returns are computed for the research period, and only there."""

from __future__ import annotations

import math
import random
from datetime import date
from pathlib import Path

import duckdb

from panel.const import HOLDOUT_START
from panel.views import bucket_names

HORIZONS = (5, 10, 20)
BOOTSTRAP_DRAWS = 1000
BOOTSTRAP_SEED = 0


def quantile(values: list[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3 or len(xs) != len(ys):
        return None
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return None
    return num / (den_x * den_y)


def _fmt(value) -> str:
    if value is None:
        return "n/a"
    return f"{value:.4f}"


def job_lines(con) -> list[str]:
    lines = ["## Jobs"]
    rows = con.execute(
        "SELECT kind, status, COUNT(*) FROM pull_job GROUP BY 1, 2 ORDER BY 1, 2"
    ).fetchall()
    if not rows:
        lines.append("jobs: 0")
    for kind, status, count in rows:
        lines.append(f"{kind} {status}: {count}")
    calls = con.execute("SELECT COUNT(*) FROM api_call").fetchone()[0]
    lines.append(f"calls: {calls}")
    errors = con.execute(
        """
        SELECT status_code, COUNT(*) FROM api_call
        WHERE status_code IS NULL OR status_code >= 400
        GROUP BY 1 ORDER BY 1
        """
    ).fetchall()
    if not errors:
        lines.append("errors: 0")
    for status, count in errors:
        lines.append(f"error {status}: {count}")
    return lines


def holdout_lines(con, holdout: date) -> list[str]:
    lines = ["## Holdout"]
    for table, column in (
        ("stock_bar", "date"),
        ("option_bar", "date"),
        ("xnys_session", "date"),
        ("corporate_action", "ex_date"),
    ):
        count = con.execute(
            f"SELECT COUNT(*) FROM {table} WHERE {column} >= ?",
            [holdout],
        ).fetchone()[0]
        lines.append(f"{table}: {count}")
    return lines


def coverage_lines(con) -> list[str]:
    lines = ["## Research coverage"]
    counts = con.execute(
        """
        SELECT s.ticker, s.date, COUNT(e.contract) AS n
        FROM company_day s
        LEFT JOIN exposed_bar e ON e.underlying = s.ticker AND e.date = s.date
        GROUP BY 1, 2
        ORDER BY 1, 2
        """
    ).fetchall()
    strikes = {
        (underlying, day): (below, above)
        for underlying, day, below, above in con.execute(
            """
            SELECT underlying, date,
                   COUNT(DISTINCT CASE WHEN k < 1 THEN strike END),
                   COUNT(DISTINCT CASE WHEN k > 1 THEN strike END)
            FROM exposed_bar
            GROUP BY 1, 2
            """
        ).fetchall()
    }
    by_name: dict[str, list] = {}
    for underlying, day, count in counts:
        by_name.setdefault(underlying, []).append((day, count))
    if not by_name:
        lines.append("sessions: 0")
        return lines
    for underlying, sessions in by_name.items():
        present = [count for _day, count in sessions if count > 0]
        belows = []
        aboves = []
        for day, count in sessions:
            if count <= 0:
                continue
            below, above = strikes.get((underlying, day), (0, 0))
            belows.append(below)
            aboves.append(above)
        counts_only = [count for _day, count in sessions]
        lines.append(
            f"{underlying}: sessions {len(sessions)}, "
            f"with_chain {len(present)}, "
            f"rows_median {_fmt(quantile(counts_only, 0.5))}, "
            f"rows_p10 {_fmt(quantile(counts_only, 0.1))}, "
            f"strikes_below_median {_fmt(quantile(belows, 0.5))}, "
            f"strikes_above_median {_fmt(quantile(aboves, 0.5))}"
        )
    return lines


def density_lines(con) -> list[str]:
    lines = ["## Company-day density"]
    names = bucket_names()
    tickers = [
        row[0]
        for row in con.execute("SELECT DISTINCT ticker FROM company_day ORDER BY 1").fetchall()
    ]
    if not tickers:
        lines.append("underlyings: 0")
        return lines
    selects = ", ".join(
        f"AVG(CASE WHEN {name}_n_pairs >= 1 THEN 1.0 ELSE 0.0 END)" for name in names
    )
    for ticker in tickers:
        shares = con.execute(
            f"SELECT {selects} FROM company_day WHERE ticker = ?",
            [ticker],
        ).fetchone()
        parts = [f"{name} {_fmt(share)}" for name, share in zip(names, shares)]
        lines.append(f"{ticker}: " + ", ".join(parts))
    return lines


def _forward_map(con, holdout: date) -> dict[tuple[str, date], dict[int, float]]:
    rows = con.execute(
        """
        SELECT s.ticker, s.date, s.close
        FROM stock_bar s
        JOIN xnys_session x ON x.date = s.date
        WHERE s.date < ? AND s.close IS NOT NULL AND s.close <> 0
        ORDER BY s.ticker, s.date
        """,
        [holdout],
    ).fetchall()
    by_name: dict[str, list[tuple[date, float]]] = {}
    for ticker, day, close in rows:
        by_name.setdefault(ticker, []).append((day, close))
    out: dict[tuple[str, date], dict[int, float]] = {}
    for ticker, series in by_name.items():
        for index, (day, close) in enumerate(series):
            returns = {}
            for horizon in HORIZONS:
                if index + horizon < len(series):
                    future = series[index + horizon][1]
                    returns[horizon] = future / close - 1
            out[(ticker, day)] = returns
    return out


def exposure_counts(con, holdout: date) -> list[tuple]:
    """n and mean ln(k) for contracts already traded and inside that day's window."""
    return con.execute(
        """
        WITH first_bar AS (
            SELECT contract, MIN(date) AS first_date FROM option_bar GROUP BY contract
        ),
        hit AS (
            SELECT s.ticker AS underlying, s.date,
                   COUNT(*) AS n,
                   AVG(LN(c.strike / s.close)) AS m
            FROM stock_bar s
            JOIN contract c ON c.underlying = s.ticker
            JOIN first_bar f ON f.contract = c.contract AND f.first_date <= s.date
            WHERE s.date < ?
              AND s.close > 0
              AND c.strike > 0
              AND c.strike / s.close BETWEEN 0.85 AND 1.15
              AND date_diff('day', s.date, c.expiry) BETWEEN 5 AND 100
            GROUP BY s.ticker, s.date
        )
        SELECT s.ticker, s.date, COALESCE(h.n, 0), h.m
        FROM stock_bar s
        JOIN xnys_session x ON x.date = s.date
        LEFT JOIN hit h ON h.underlying = s.ticker AND h.date = s.date
        WHERE s.date < ? AND s.close > 0
        ORDER BY s.date, s.ticker
        """,
        [holdout, holdout],
    ).fetchall()


def _block_corr(
    dates: list[date],
    by_date: dict[date, list[tuple[float | None, float]]],
    horizon: int,
    rng: random.Random,
) -> float | None:
    length = len(dates)
    if length < horizon:
        return None
    starts = range(0, length - horizon + 1)
    chosen: list[date] = []
    blocks = math.ceil(length / horizon)
    for _ in range(blocks):
        start = rng.choice(list(starts))
        chosen.extend(dates[start : start + horizon])
    chosen = chosen[:length]
    xs: list[float] = []
    ys: list[float] = []
    for day in chosen:
        for value, ret in by_date[day]:
            if value is None:
                continue
            xs.append(value)
            ys.append(ret)
    return pearson(xs, ys)


def leak_stats(con, holdout: date = HOLDOUT_START) -> list[dict]:
    counts = exposure_counts(con, holdout)
    forwards = _forward_map(con, holdout)
    stats = []
    rng = random.Random(BOOTSTRAP_SEED)
    for field, name in ((2, "n"), (3, "m")):
        for horizon in HORIZONS:
            by_date: dict[date, list[tuple[float | None, float]]] = {}
            for underlying, day, n_value, m_value in counts:
                ret = forwards.get((underlying, day), {}).get(horizon)
                if ret is None:
                    continue
                value = n_value if field == 2 else m_value
                by_date.setdefault(day, []).append((value, ret))
            dates = sorted(by_date)
            xs: list[float] = []
            ys: list[float] = []
            for day in dates:
                for value, ret in by_date[day]:
                    if value is None:
                        continue
                    xs.append(float(value))
                    ys.append(ret)
            corr = pearson(xs, ys)
            draws = []
            if corr is not None:
                for _ in range(BOOTSTRAP_DRAWS):
                    sample = _block_corr(dates, by_date, horizon, rng)
                    if sample is not None:
                        draws.append(sample)
            lo = quantile(draws, 0.025) if draws else None
            hi = quantile(draws, 0.975) if draws else None
            stats.append(
                {"name": f"corr_{name}_r{horizon}", "corr": corr, "lo": lo, "hi": hi}
            )
    return stats


def leak_verdict(stats: list[dict]) -> str:
    defined = [item for item in stats if item["corr"] is not None]
    if defined and all(abs(item["corr"]) < 0.05 for item in defined):
        return "PASS"
    for item in defined:
        if item["lo"] is not None and item["hi"] is not None and (item["lo"] > 0 or item["hi"] < 0):
            return "FAIL"
    return "UNCLEAR"


def leak_lines(con, holdout: date) -> list[str]:
    stats = leak_stats(con, holdout)
    lines = ["## Selection leak", f"verdict: {leak_verdict(stats)}"]
    for item in stats:
        lines.append(
            f"{item['name']}: {_fmt(item['corr'])} "
            f"[{_fmt(item['lo'])}, {_fmt(item['hi'])}]"
        )
    return lines


def contrast_lines(path: Path | None, holdout: date) -> list[str]:
    if path is None or not path.exists():
        return ["## Old chain", "skipped"]
    try:
        con = duckdb.connect(str(path), read_only=True)
    except duckdb.Error:
        return ["## Old chain", "skipped"]
    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        if "options_daily" not in tables or "stock_daily" not in tables:
            return ["## Old chain", "skipped"]
        rows = con.execute(
            """
            WITH last_close AS (
                SELECT ticker, arg_max(close, date) AS close_last
                FROM stock_daily
                WHERE date < ? AND close IS NOT NULL AND close <> 0
                GROUP BY ticker
            ),
            med AS (
                SELECT underlying, date, MEDIAN(strike) AS med_strike
                FROM options_daily
                WHERE date < ?
                GROUP BY 1, 2
            )
            SELECT m.med_strike / s.close - 1, l.close_last / s.close - 1
            FROM med m
            JOIN stock_daily s ON s.ticker = m.underlying AND s.date = m.date
            JOIN last_close l ON l.ticker = m.underlying
            WHERE s.date < ? AND s.close IS NOT NULL AND s.close <> 0
            """,
            [holdout, holdout, holdout],
        ).fetchall()
    except duckdb.Error:
        return ["## Old chain", "skipped"]
    finally:
        con.close()
    xs = [row[0] for row in rows if row[0] is not None and row[1] is not None]
    ys = [row[1] for row in rows if row[0] is not None and row[1] is not None]
    return ["## Old chain", f"corr_moneyness_remaining: {_fmt(pearson(xs, ys))}"]


def reconcile_lines(con, fetch, holdout: date, sample_size: int = 50) -> list[str]:
    rows = con.execute(
        """
        SELECT contract, date, volume, close FROM option_bar
        WHERE date < ? AND close IS NOT NULL AND volume IS NOT NULL
        """,
        [holdout],
    ).fetchall()
    if not rows:
        return ["## Reconciliation", "compared: 0"]
    rng = random.Random(0)
    sample = rows if len(rows) <= sample_size else rng.sample(list(rows), sample_size)
    compared = volume_ok = close_ok = 0
    for contract, day, volume, close in sample:
        got = fetch(contract, day)
        if not got:
            continue
        compared += 1
        if got.get("volume") == volume:
            volume_ok += 1
        if got.get("close") == close:
            close_ok += 1
    return [
        "## Reconciliation",
        f"compared: {compared}",
        f"volume_exact: {volume_ok}",
        f"close_exact: {close_ok}",
    ]


def render_report(panel, research_path: Path, fetch, old_db: Path | None, holdout: date) -> str:
    research = duckdb.connect(str(research_path), read_only=True)
    try:
        sections = [
            job_lines(panel),
            coverage_lines(research),
            holdout_lines(panel, holdout),
            leak_lines(research, holdout),
            contrast_lines(old_db, holdout),
            reconcile_lines(panel, fetch, holdout),
            density_lines(research),
        ]
    finally:
        research.close()
    body = ["# Panel report", ""]
    for section in sections:
        body.extend(section)
        body.append("")
    return "\n".join(body).rstrip() + "\n"


def write_report(
    panel,
    research_path: Path,
    docs_path: Path,
    fetch,
    old_db: Path | None = None,
    holdout: date = HOLDOUT_START,
) -> str:
    text = render_report(panel, research_path, fetch, old_db, holdout)
    docs_path.parent.mkdir(parents=True, exist_ok=True)
    docs_path.write_text(text)
    return text
