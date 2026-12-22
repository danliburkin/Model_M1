"""SEC JSON clocks convert from UTC to New York before the header comparison."""

from v2 import sec_clock


def test_winter_json_clock_is_five_hours_behind_utc() -> None:
    assert sec_clock.json_clock("2019-01-29T21:19:00.000Z") == "20190129161900"
    assert sec_clock.reason("2019-01-29T21:19:00.000Z", "20190129161900") is None


def test_summer_json_clock_is_four_hours_behind_utc() -> None:
    assert sec_clock.json_clock("2019-04-30T20:21:37.000Z") == "20190430162137"
    assert sec_clock.reason("2019-04-30T20:21:37.000Z", "20190430162137") is None


def test_one_second_difference_disagrees() -> None:
    assert sec_clock.reason("2019-01-29T21:19:00.000Z", "20190129161901") == "disagree"


def test_json_after_midnight_utc_is_the_evening_before() -> None:
    assert sec_clock.json_clock("2019-01-30T02:19:00.000Z") == "20190129211900"
    assert sec_clock.reason("2019-01-30T02:19:00.000Z", "20190129211900") is None


def test_unreadable_clocks() -> None:
    assert sec_clock.json_clock("not a time") is None
    assert sec_clock.json_clock("2019-02-30T12:00:00.000Z") is None
    assert sec_clock.header_clock("20190129161900") == "20190129161900"
    assert sec_clock.reason(None, None) == "both unreadable"
    assert sec_clock.reason("not a time", "20190129161900") == "json unreadable"
    assert sec_clock.reason("2019-01-29T21:19:00.000Z", None) == "header unreadable"
