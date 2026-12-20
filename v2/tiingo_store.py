"""One Tiingo request: the daily prices, then the job_log row."""

from __future__ import annotations

from urllib.parse import quote

from v2 import config, http, tiingo_plan, tiingo_rows


def pull_one(con, get, headers: dict, item: tuple, clock, sleep) -> int:
    """Fetch one segment, replace its rows, and log it."""
    started = clock()
    try:
        body = _get(con, get, headers, item, clock, sleep)
        bars = tiingo_rows.rows_from(body, item)
        return _store(con, item, bars, started, clock)
    except Exception as error:
        missing = http.is_not_found(error)
        note = config.TIINGO_404_NOTE if missing else str(error)
        _log(
            con,
            tiingo_plan.segment_args(item),
            started,
            clock(),
            0,
            "error",
            note,
        )
        if missing:
            return 0
        raise


def _get(con, get, headers: dict, item: tuple, clock, sleep):
    return http.get_json(
        _url(item[1]),
        _params(item),
        headers,
        config.TIINGO_SOURCE,
        config.TIINGO_PACE_S,
        con,
        get=get,
        sleep=sleep,
        clock=clock,
    )


def _url(query: str) -> str:
    return config.TIINGO + "/tiingo/daily/" + quote(query, safe="") + "/prices"


def _params(item: tuple) -> dict:
    return {
        "startDate": item[2].isoformat(),
        "endDate": item[3].isoformat(),
    }


def _store(con, item: tuple, bars: list[tuple], started, clock) -> int:
    count = replace_segment(con, item, bars)
    _log(con, tiingo_plan.segment_args(item), started, clock(), count, "ok", None)
    return count


def replace_segment(con, item: tuple, bars: list[tuple]) -> int:
    """Delete this segment, then insert its rows. The two statements commit apart."""
    con.execute(
        """
        DELETE FROM tiingo_daily
        WHERE ticker = ? AND date BETWEEN ? AND ?
        """,
        [item[0], item[2], item[3]],
    )
    own = [row for row in bars if row[0] == item[0] and item[2] <= row[1] <= item[3]]
    if own:
        con.executemany(
            """
            INSERT OR REPLACE INTO tiingo_daily (
                ticker, date,
                open, high, low, close, volume,
                adj_open, adj_high, adj_low, adj_close, adj_volume,
                div_cash, split_factor
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            own,
        )
    return len(own)


def _log(con, args: str, started, finished, rows_written: int, status: str, note) -> None:
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [tiingo_plan.JOB, args, started, finished, rows_written, status, note],
    )
