"""Median Nasdaq-100 member by January 2025 dollar volume.

BUILD §5.15. Members on the rank date, lowest raw VWAP times volume first.
Position floor(n/2), counting from 0. A member with no bar counts as zero.
Ties break by ticker.
"""

from __future__ import annotations

from v2 import config

# Session dates only. Raw bars only. An adjusted bar is a different share count.
_RANK = """
SELECT
    member_day.ticker,
    COALESCE(SUM(bars.vwap * bars.volume), 0) AS dollar_volume
FROM member_day
LEFT JOIN session
    ON session.date BETWEEN ? AND ?
LEFT JOIN alpaca_stock_bar AS bars
    ON bars.ticker = member_day.ticker
   AND bars.date = session.date
   AND bars.adjustment = 'raw'
   AND bars.vwap IS NOT NULL
   AND bars.volume IS NOT NULL
WHERE member_day.date = ?
GROUP BY member_day.ticker
ORDER BY dollar_volume, member_day.ticker
"""


def ranked_members(con) -> list[tuple[str, float]]:
    """(ticker, January dollar volume), lowest first."""
    rows = con.execute(
        _RANK,
        [config.PILOT_VOLUME_START, config.PILOT_RANK_DATE, config.PILOT_RANK_DATE],
    ).fetchall()
    return [(ticker, float(volume)) for ticker, volume in rows]


def median_of(ranked: list[tuple[str, float]]) -> str:
    """The ticker at index floor(n/2)."""
    if not ranked:
        raise RuntimeError(f"no members on {config.PILOT_RANK_DATE.isoformat()}")
    return ranked[len(ranked) // 2][0]


def median_member(con) -> str:
    """The median member. pilot-pick prints this ticker."""
    return median_of(ranked_members(con))


def names_with(median: str) -> tuple[str, ...]:
    """AAPL, MSFT, NVDA, QQQ, SPY, then the median member when it is new."""
    names = list(config.PILOT_TICKERS)
    if median not in names:
        names.append(median)
    return tuple(names)


def pilot_names(con) -> tuple[str, ...]:
    """The five named tickers plus the median member."""
    return names_with(median_member(con))
