"""One cycle, then the same cycle again, keeps a single row per contract-day."""

from datetime import date, datetime, timezone

from panel.alpaca import AlpacaClient
from panel.collect import run_cycle
from panel.db import connect, meta_set
from panel.massive import MassiveClient
from panel.select import lattice_in_band


class FakeResponse:
    def __init__(self, status, payload, headers=None):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = ""
        self.ok = 200 <= status < 300

    def json(self):
        return self._payload


def _ms(day):
    return int(datetime(day.year, day.month, day.day, 20, tzinfo=timezone.utc).timestamp() * 1000)


def _stock(day):
    return {"t": _ms(day), "o": 100, "h": 100, "l": 100, "c": 100, "v": 10, "vw": 100}


def _option(day):
    return {"t": _ms(day), "o": 1, "h": 1, "l": 1, "c": 1, "v": 4, "vw": 1, "n": 1}


def test_collect_stops_when_bar_mode_is_unset(tmp_path, capsys):
    con = connect(tmp_path / "panel.duckdb")
    massive = MassiveClient("SECRET", send=lambda *args: None, sleep=lambda _s: None, now=lambda: 0)
    code = run_cycle(
        con,
        universe="a",
        ticker="NVDA",
        expiry=date(2025, 6, 20),
        massive=massive,
        alpaca=None,
        exports_pit=tmp_path / "pit",
        research_path=tmp_path / "research.duckdb",
        docs_path=tmp_path / "panel_report.md",
        old_db=tmp_path / "missing.duckdb",
        today=date(2025, 6, 21),
        members_path=tmp_path / "ndx_members.json",
    )
    assert code == 1
    assert "bar_mode is unset" in capsys.readouterr().out


def test_a_second_cycle_does_not_duplicate_rows(tmp_path):
    point = min(lattice_in_band(80, 120), key=lambda value: abs(value - 100))
    contract = "O:NVDA250620C00100000"
    span_calls = []

    def send(url, params, headers):
        assert "SECRET" not in url
        assert "apiKey" not in (params or {})
        if "/v3/reference/splits" in url or "/v3/reference/dividends" in url:
            return FakeResponse(200, {"results": []})
        if "/options/contracts" in url:
            return FakeResponse(
                200,
                {
                    "results": [
                        {
                            "ticker": contract,
                            "strike_price": point,
                            "contract_type": "call",
                            "shares_per_contract": 100,
                        }
                    ]
                },
            )
        if "/v2/aggs/ticker/NVDA/" in url:
            return FakeResponse(
                200,
                {
                    "results": [
                        _stock(date(2025, 3, 12)),
                        _stock(date(2025, 6, 20)),
                    ]
                },
            )
        span_calls.append(url)
        return FakeResponse(
            200,
            {"results": [_option(date(2025, 3, 12))]},
        )

    con = connect(tmp_path / "panel.duckdb")
    meta_set(con, "bar_mode", "massive")
    massive = MassiveClient("SECRET", send=send, sleep=lambda _s: None, now=lambda: 0)
    alpaca = AlpacaClient("ID", "SECRET", send=send, sleep=lambda _s: None, now=lambda: 0)
    common = dict(
        universe="a",
        ticker="NVDA",
        expiry=date(2025, 6, 20),
        massive=massive,
        alpaca=alpaca,
        exports_pit=tmp_path / "pit",
        research_path=tmp_path / "research.duckdb",
        docs_path=tmp_path / "panel_report.md",
        old_db=tmp_path / "missing.duckdb",
        today=date(2025, 6, 21),
        members_path=tmp_path / "ndx_members.json",
    )
    assert run_cycle(con, **common) == 0
    first_span_calls = [url for url in span_calls if "2025-03-12/2025-06-19" in url]
    assert len(first_span_calls) == 1
    rows_after_first = con.execute("SELECT COUNT(*) FROM option_bar").fetchone()[0]
    assert rows_after_first == 1
    assert run_cycle(con, **common) == 0
    assert con.execute("SELECT COUNT(*) FROM option_bar").fetchone()[0] == rows_after_first
    assert [url for url in span_calls if "2025-03-12/2025-06-19" in url] == first_span_calls
    report = (tmp_path / "panel_report.md").read_text()
    assert "verdict:" in report
    assert "SECRET" not in report


def test_alpaca_mode_requests_the_planned_span(tmp_path):
    point = min(lattice_in_band(80, 120), key=lambda value: abs(value - 100))
    contract = "O:NVDA250620C00100000"
    alpaca_calls = []

    def massive_send(url, params, headers):
        assert "SECRET" not in url
        if "/v3/reference/splits" in url or "/v3/reference/dividends" in url:
            return FakeResponse(200, {"results": []})
        if "/options/contracts" in url:
            return FakeResponse(
                200,
                {
                    "results": [
                        {
                            "ticker": contract,
                            "strike_price": point,
                            "contract_type": "call",
                            "shares_per_contract": 100,
                        }
                    ]
                },
            )
        return FakeResponse(
            200,
            {"results": [_stock(date(2025, 3, 12)), _stock(date(2025, 6, 20))]},
        )

    def alpaca_send(url, params, headers):
        assert "SECRET" not in url
        alpaca_calls.append(dict(params))
        return FakeResponse(200, {"bars": {"NVDA250620C00100000": [_option(date(2025, 3, 12))]}})

    con = connect(tmp_path / "panel.duckdb")
    meta_set(con, "bar_mode", "alpaca")
    massive = MassiveClient("SECRET", send=massive_send, sleep=lambda _s: None, now=lambda: 0)
    alpaca = AlpacaClient("ID", "SECRET", send=alpaca_send, sleep=lambda _s: None, now=lambda: 0)
    code = run_cycle(
        con,
        universe="a",
        ticker="NVDA",
        expiry=date(2025, 6, 20),
        massive=massive,
        alpaca=alpaca,
        exports_pit=tmp_path / "pit",
        research_path=tmp_path / "research.duckdb",
        docs_path=tmp_path / "panel_report.md",
        old_db=tmp_path / "missing.duckdb",
        today=date(2025, 6, 21),
        members_path=tmp_path / "ndx_members.json",
    )
    assert code == 0
    assert alpaca_calls
    assert alpaca_calls[0]["start"] == "2025-03-12"
    assert alpaca_calls[0]["end"] == "2025-06-19"
    assert con.execute("SELECT COUNT(*) FROM option_bar").fetchone()[0] == 1
