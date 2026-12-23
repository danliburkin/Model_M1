"""Load stops on a holdout row or an all-zero strike table."""

import gzip
from pathlib import Path

import pytest

from v3.load import load

HEADER = "date,act_symbol,expiration,strike,call_put,bid,ask,vol,delta\n"


def _write(path: Path, text: str) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(text)


def _base(folder: Path) -> None:
    _write(folder / "ohlcv.csv.gz", "date,act_symbol,close,volume\n2024-06-03,AAA,10,100\n")
    _write(folder / "split.csv.gz", "act_symbol,ex_date,to_factor,for_factor\n")
    _write(folder / "dividend.csv.gz", "act_symbol,ex_date,amount\n")
    _write(folder / "earnings_calendar.csv.gz", "act_symbol,date,when\n")
    _write(folder / "eps_history.csv.gz", "act_symbol,period_end_date,reported,estimate\n")
    _write(
        folder / "eps_estimate.csv.gz",
        "date,act_symbol,period,period_end_date,consensus\n",
    )
    _write(folder / "dolt_commit.csv.gz", "database_name,commit_hash\noptions,abc\n")


def test_holdout_row_stops_load(tmp_path):
    _base(tmp_path)
    _write(
        tmp_path / "option_chain_2024-06.csv.gz",
        HEADER + "2026-05-01,AAA,2026-06-01,10,Put,1,1.1,0.2,-0.25\n",
    )
    with pytest.raises(RuntimeError, match="2026-05-01"):
        load(tmp_path / "v3.duckdb", tmp_path)


def test_zero_strikes_stop_load(tmp_path):
    _base(tmp_path)
    _write(
        tmp_path / "option_chain_2024-06.csv.gz",
        HEADER + "2024-06-03,AAA,2024-07-03,0,Put,1,1.1,0.2,-0.25\n",
    )
    with pytest.raises(RuntimeError, match="zero"):
        load(tmp_path / "v3.duckdb", tmp_path)
