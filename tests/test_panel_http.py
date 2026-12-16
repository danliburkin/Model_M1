"""Massive and Alpaca clients against fake responses. No network."""

from datetime import date


class FakeResponse:
    def __init__(self, status, payload, headers=None, text=""):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = text
        self.ok = 200 <= status < 300

    def json(self):
        return self._payload


def test_massive_keeps_the_key_in_the_header_and_waits_on_429():
    from panel.massive import MassiveClient

    calls = []
    statuses = iter([429, 200])

    def send(url, params, headers):
        calls.append((url, params, dict(headers)))
        return FakeResponse(next(statuses), {"results": []})

    clock = {"t": 0.0}
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        clock["t"] += seconds

    client = MassiveClient("SECRET", send=send, sleep=sleep, now=lambda: clock["t"])
    result, _rows = client.stock_bars("AAPL", date(2025, 1, 2), date(2025, 1, 3))
    assert result.ok
    assert sleeps == [60.0]
    assert calls[0][2]["Authorization"] == "Bearer SECRET"
    assert calls[0][1]["adjusted"] == "false"
    for url, params, _headers in calls:
        assert "SECRET" not in url
        assert "apiKey" not in (params or {})
        assert "SECRET" not in str(params)


def test_massive_spaces_calls_and_retries_an_empty_expired_list():
    from panel.massive import MassiveClient

    calls = []

    def send(url, params, headers):
        calls.append(dict(params) if params else params)
        if params and params.get("expired") == "true":
            return FakeResponse(200, {"results": []})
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

    clock = {"t": 0.0}
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        clock["t"] += seconds

    client = MassiveClient("SECRET", send=send, sleep=sleep, now=lambda: clock["t"])
    client.stock_bars("AAPL", date(2025, 1, 2), date(2025, 1, 2))
    client.stock_bars("AAPL", date(2025, 1, 3), date(2025, 1, 3))
    assert sleeps[0] == 12.5
    _result, rows = client.contracts(
        "NVDA",
        date(2025, 6, 20),
        date(2025, 6, 18),
        80,
        120,
        expired=True,
    )
    listing = [params for params in calls if params and "expiration_date" in params]
    assert listing[0]["expired"] == "true"
    assert listing[0]["as_of"] == "2025-06-18"
    assert listing[0]["strike_price.gte"] == 0.78 * 80
    assert listing[0]["strike_price.lte"] == 1.22 * 120
    assert "expired" not in listing[1]
    assert rows[0]["ticker"] == "O:NVDA250620C00100000"


def test_alpaca_follows_next_page_token_and_strips_the_prefix():
    from panel.alpaca import AlpacaClient

    seen = []

    def send(url, params, headers):
        seen.append((url, dict(params), dict(headers)))
        if params.get("page_token"):
            return FakeResponse(
                200,
                {
                    "bars": {"NVDA250620C00100000": [{"t": "2025-03-13T20:00:00Z"}]},
                    "next_page_token": None,
                },
                {"X-RateLimit-Remaining": "198"},
            )
        return FakeResponse(
            200,
            {
                "bars": {"NVDA250620C00100000": [{"t": "2025-03-12T20:00:00Z"}]},
                "next_page_token": "NEXT",
            },
            {"X-RateLimit-Limit": "200"},
        )

    client = AlpacaClient("ID", "SECRET", send=send, sleep=lambda _s: None, now=lambda: 0)
    result, grouped, pages = client.option_bars(
        ["O:NVDA250620C00100000"], date(2025, 3, 12), date(2025, 6, 18)
    )
    assert result.ok
    assert pages == 2
    assert seen[0][1]["symbols"] == "NVDA250620C00100000"
    assert seen[0][1]["timeframe"] == "1Day"
    assert seen[0][1]["limit"] == 10000
    assert seen[1][1]["page_token"] == "NEXT"
    assert seen[0][2]["APCA-API-KEY-ID"] == "ID"
    assert seen[0][2]["APCA-API-SECRET-KEY"] == "SECRET"
    assert "SECRET" not in seen[0][0]
    assert len(grouped["NVDA250620C00100000"]) == 2


def test_next_url_is_requested_without_the_api_key():
    from panel.massive import MassiveClient

    seen = []

    def send(url, params, headers):
        seen.append(url)
        if "cursor" in url:
            return FakeResponse(200, {"results": []})
        return FakeResponse(
            200,
            {
                "results": [{"ticker": "AAPL"}],
                "next_url": (
                    "https://api.polygon.io/v3/reference/splits?cursor=abc&apiKey=SECRET"
                ),
            },
        )

    client = MassiveClient("SECRET", send=send, sleep=lambda _s: None, now=lambda: 0)
    result, rows = client.splits("AAPL")
    assert result.ok
    assert len(rows) == 1
    assert "SECRET" not in seen[1]
    assert "apiKey" not in seen[1]
    assert "cursor=abc" in seen[1]
