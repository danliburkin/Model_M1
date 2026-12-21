"""The key reader returns an environment value and does not print it."""

from v2 import keys


def test_read_returns_the_environment_value(monkeypatch) -> None:
    monkeypatch.setattr(keys.os, "environ", {"TIINGO_API_KEY": "from-reader"})
    assert keys.read("TIINGO_API_KEY") == "from-reader"
    assert keys.read("MISSING_NAME") == ""
