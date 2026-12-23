"""Load and count invented CSV files, then read COUNT.md."""

import gzip
import sys
from datetime import date, timedelta
from pathlib import Path

from v2.calendar_job import sessions_covering
from v3 import config, count, load

SESSIONS = sessions_covering(date(2023, 10, 2), date(2024, 4, 30))


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(text)


def _pair_lines(symbol: str, day: date) -> list[str]:
    expiry = day + timedelta(days=30)
    return [
        f"{day},{symbol},{expiry},90,Put,3,3.2,0.40,-0.25",
        f"{day},{symbol},{expiry},100,Call,3,3.2,0.25,0.50",
    ]


def _prices(symbol: str, start: date, end: date) -> list[str]:
    rows = []
    for day in SESSIONS:
        if start <= day <= end:
            rows.append(f"{day},{symbol},10,100")
    return rows


def _full(symbol: str, report: date) -> dict:
    last_close = report
    last = max(day for day in SESSIONS if day < last_close)
    earlier = last - timedelta(days=7)
    return {
        "symbol": symbol,
        "period_end": date(2024, 1, 2),
        "report": report,
        "when": "After market close",
        "option_days": [last, earlier],
        "price_start": earlier - timedelta(days=120),
        "price_end": report + timedelta(days=3),
    }


def test_count_main_writes_each_reason(tmp_path, monkeypatch):
    data = tmp_path / "data"
    reports = []
    options = ["date,act_symbol,expiration,strike,call_put,bid,ask,vol,delta"]
    prices = ["date,act_symbol,close,volume"]
    calendar = ["act_symbol,date,when"]
    history = ["act_symbol,period_end_date,reported,estimate"]
    dividends = ["act_symbol,ex_date,amount"]

    good = _full("OK", date(2024, 3, 13))
    reports.append(good)

    several = _full("SEV", date(2024, 3, 13))
    reports.append(several)

    two_a = _full("TWO", date(2024, 3, 13))
    two_b = dict(two_a)
    two_b["period_end"] = date(2024, 1, 3)
    reports.extend([two_a, two_b])

    reports.append(
        {
            "symbol": "HOLD",
            "period_end": date(2026, 3, 1),
            "report": date(2026, 4, 30),
            "when": "After market close",
            "option_days": [],
            "price_start": date(2026, 4, 30),
            "price_end": date(2026, 4, 29),
        }
    )

    norow = _full("NOROW", date(2024, 3, 13))
    norow["option_days"] = []
    reports.append(norow)

    bad = _full("BADQ", date(2024, 3, 13))
    reports.append(bad)

    noear = _full("NOEAR", date(2024, 3, 13))
    noear["option_days"] = [noear["option_days"][0]]
    reports.append(noear)

    size = _full("SIZE", date(2024, 3, 13))
    size["price_start"] = size["option_days"][1]
    reports.append(size)

    miss = _full("MISS", date(2024, 3, 13))
    reports.append(miss)

    split = _full("SPLIT", date(2024, 3, 13))
    reports.append(split)

    zero = _full("ZERO", date(2024, 3, 13))
    reports.append(zero)

    div = _full("DIV", date(2024, 3, 13))
    reports.append(div)

    seen_prices = set()
    for item in reports:
        symbol = item["symbol"]
        history.append(f"{symbol},{item['period_end']},1,1")
        calendar_row = f"{symbol},{item['report']},{item['when']}"
        if calendar_row not in calendar:
            calendar.append(calendar_row)
        if symbol == "SEV":
            calendar.append(f"{symbol},2024-03-14,After market close")
        for day in item["option_days"]:
            if symbol == "BADQ":
                expiry = day + timedelta(days=30)
                options.append(f"{day},{symbol},{expiry},90,Put,0,1,0.40,-0.25")
                options.append(f"{day},{symbol},{expiry},100,Call,3,3.2,0.25,0.50")
            else:
                options.extend(_pair_lines(symbol, day))
        start = item["price_start"]
        end = item["price_end"]
        for row in _prices(symbol, start, end):
            if symbol == "MISS" and row.startswith(str(item["report"] + timedelta(days=1))):
                continue
            if symbol == "ZERO" and row.startswith(str(item["report"] + timedelta(days=1))):
                row = row.replace(",10,", ",0,")
            prices.append(row)
            seen_prices.add(row)
    for row in _prices("SPY", date(2023, 10, 2), date(2026, 4, 30)):
        prices.append(row)
    dividends.append("DIV,2024-03-14,")

    _write(data / "option_chain_2024-03.csv.gz", "\n".join(options) + "\n")
    _write(data / "ohlcv.csv.gz", "\n".join(prices) + "\n")
    _write(data / "split.csv.gz", "act_symbol,ex_date,to_factor,for_factor\nSPLIT,2024-03-14,20,1\n")
    _write(data / "dividend.csv.gz", "\n".join(dividends) + "\n")
    _write(data / "earnings_calendar.csv.gz", "\n".join(calendar) + "\n")
    _write(data / "eps_history.csv.gz", "\n".join(history) + "\n")
    _write(
        data / "eps_estimate.csv.gz",
        "date,act_symbol,period,period_end_date,consensus\n",
    )
    _write(data / "dolt_commit.csv.gz", "database_name,commit_hash\noptions,abc\n")

    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "v3.duckdb")
    monkeypatch.setattr(config, "COUNT_PATH", tmp_path / "COUNT.md")
    monkeypatch.setattr(sys, "argv", ["v3"])
    load.main()
    count.main()
    text = (tmp_path / "COUNT.md").read_text(encoding="utf-8")
    assert "- have everything: 1" in text
    for reason in (
        "several calendar dates",
        "two period ends on one report date",
        "score window reaches 2026-05-01",
        "no option rows on the two reading days",
        "option rows but no last reading",
        "no earlier reading",
        "under 40 sessions for size",
        "split in a window",
        "missing close or amount",
    ):
        assert f"- {reason}: " in text
        assert f"- {reason}: 0" not in text
    assert "- missing close or amount: 3" in text
