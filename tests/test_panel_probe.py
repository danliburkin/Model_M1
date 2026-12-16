"""Probe verdict and the no-key path. Responses are fake."""

from datetime import date

from panel.db import connect, meta_get
from scripts.probe_alpaca import run_probe, verdict, write_absent


class FakeResponse:
    def __init__(self, status, payload, headers=None):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = ""
        self.ok = 200 <= status < 300

    def json(self):
        return self._payload


def test_verdict_requires_bars_volume_and_close():
    assert verdict(90, 100, 95, 95) == "alpaca"
    assert verdict(90, 100, 95, 94) == "massive"
    assert verdict(89, 100, 100, 100) == "massive"
    assert verdict(90, 0, 0, 0) == "massive"


def test_missing_alpaca_keys_record_massive(tmp_path):
    con = connect(tmp_path / "panel.duckdb")
    docs = tmp_path / "probe_alpaca.md"
    write_absent(docs, con)
    assert meta_get(con, "bar_mode") == "massive"
    assert "no Alpaca keys" in docs.read_text()
    assert "SECRET" not in docs.read_text()


def test_probe_records_rate_headers_and_keeps_keys_out_of_urls(tmp_path):
    from panel.alpaca import AlpacaClient
    from panel.massive import MassiveClient

    urls = []

    def massive_send(url, params, headers):
        urls.append(url)
        assert "SECRET" not in url
        assert headers["Authorization"] == "Bearer SECRET"
        if "options/contracts" in url:
            return FakeResponse(
                200,
                {
                    "results": [
                        {
                            "ticker": "O:NVDA250620C00100000",
                            "strike_price": 100,
                            "contract_type": "call",
                            "shares_per_contract": 100,
                        }
                    ]
                },
            )
        return FakeResponse(
            200,
            {"results": [{"t": 1741814400000, "c": 1.0, "v": 10, "n": 2, "vw": 1.0}]},
        )

    def alpaca_send(url, params, headers):
        urls.append(url)
        assert "SECRET" not in url
        assert "ID" not in url
        assert headers["APCA-API-SECRET-KEY"] == "SECRET"
        symbol = params["symbols"].split(",")[0]
        return FakeResponse(
            200,
            {
                "bars": {
                    symbol: [{"t": "2025-03-12T20:00:00Z", "c": 1.0, "v": 10, "n": 2, "vw": 1.0}]
                }
            },
            {"X-RateLimit-Limit": "200"},
        )

    con = connect(tmp_path / "panel.duckdb")
    docs = tmp_path / "probe.md"
    massive = MassiveClient("SECRET", send=massive_send, sleep=lambda _s: None, now=lambda: 0)
    alpaca = AlpacaClient("ID", "SECRET", send=alpaca_send, sleep=lambda _s: None, now=lambda: 0)
    assert run_probe(con, massive, alpaca, docs) == 0
    text = docs.read_text()
    assert "bar_mode: massive" in text
    assert "X-RateLimit-Limit: 200" in text
    assert "SECRET" not in text
    assert "AAPL240315C00170000" in text
    assert meta_get(con, "bar_mode") == "massive"
    assert date(2025, 3, 12).isoformat() in text or "none" in text
