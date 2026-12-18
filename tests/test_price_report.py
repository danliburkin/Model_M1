"""The price-check markdown lists each request beside the verdict."""

from v2.price_report import CheckResult, RequestLine, report


def test_report_puts_the_request_next_to_the_status() -> None:
    result = CheckResult(
        "Feed",
        "FAIL",
        "Bar on that session: no.",
        (RequestLine("https://data.example/v2/stocks/bars?feed=sip", 403, None),),
    )
    text = report([result])
    assert "# Price-source checks" in text
    assert "## Feed\n\nStatus: FAIL\n\nBar on that session: no." in text
    assert "| https://data.example/v2/stocks/bars?feed=sip | 403 |  |" in text
    assert text.endswith("\n")
