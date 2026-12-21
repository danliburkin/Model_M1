"""Logged URLs drop keys and tokens."""

from v2 import config, http
from v2.http_url import url_without_key


def test_query_key_and_header_secret_are_removed() -> None:
    url = "https://api.example.com/ALPACAKEY9999/prices?token=TOKENVALUE99"
    params = {"api_key": "KEYVALUE9999", "startDate": "2011-01-01"}
    headers = {
        "Authorization": "Token TOKENVALUE99",
        "APCA-API-KEY-ID": "ALPACAKEY9999",
    }
    safe = url_without_key(url, params, headers)
    assert safe == http.url_without_key(url, params, headers)
    assert "TOKENVALUE99" not in safe
    assert "KEYVALUE9999" not in safe
    assert "ALPACAKEY9999" not in safe
    assert "startDate=2011-01-01" in safe
    assert config.HTTP_REDACTED in safe
