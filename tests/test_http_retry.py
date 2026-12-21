"""Backoff, Retry-After seconds, and the retry wait budget."""

from v2 import config, http_retry


class Headers:
    def __init__(self, mapping: dict) -> None:
        self.mapping = mapping

    def get(self, name, default=None):
        return self.mapping.get(name, default)

    def items(self):
        return self.mapping.items()


class Response:
    def __init__(self, headers) -> None:
        self.headers = headers


def test_backoff_doubles_until_the_cap() -> None:
    assert http_retry.backoff_s(1) == config.HTTP_BACKOFF_BASE_S
    assert http_retry.backoff_s(2) == config.HTTP_BACKOFF_CAP_S
    assert http_retry.backoff_s(3) == config.HTTP_BACKOFF_CAP_S
    assert http_retry.backoff_s(2) > http_retry.backoff_s(1)


def test_retry_after_seconds_replace_backoff() -> None:
    response = Response({"Retry-After": "7"})
    assert http_retry.wait_s(1, response) == 7
    assert http_retry.retry_after_s(response) == 7


def test_retry_after_header_name_is_case_insensitive() -> None:
    response = Response(Headers({"retry-after": "7"}))
    assert http_retry.wait_s(1, response) == 7


def test_missing_or_dated_retry_after_uses_backoff() -> None:
    assert http_retry.wait_s(1, None) == config.HTTP_BACKOFF_BASE_S
    assert http_retry.wait_s(1, Response({})) == config.HTTP_BACKOFF_BASE_S
    dated = Response({"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"})
    assert http_retry.wait_s(1, dated) == config.HTTP_BACKOFF_BASE_S


def test_wait_fits_the_budget_only_when_the_sum_does() -> None:
    assert http_retry.fits_budget(0, config.HTTP_RETRY_WAIT_S)
    assert not http_retry.fits_budget(0, config.HTTP_RETRY_WAIT_S + 1)
    assert not http_retry.fits_budget(config.HTTP_RETRY_WAIT_S, 1)
