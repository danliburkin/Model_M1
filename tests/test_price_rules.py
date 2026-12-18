"""Verdicts for volume, the NVDA split and CELG. No HTTP."""

from datetime import date, timedelta

from v2 import config, price_rules


def _dates(last: date, count: int) -> list[date]:
    return [last - timedelta(days=count - 1 - i) for i in range(count)]


def test_volume_band_edges() -> None:
    assert price_rules.volume_verdict([1.0] * 10) == ("PASS", 1.0)
    assert price_rules.volume_verdict([0.7] * 10) == ("PASS", 0.7)
    assert price_rules.volume_verdict([1.3] * 10) == ("PASS", 1.3)
    assert price_rules.volume_verdict([0.10] * 10)[0] == "FAIL"
    assert price_rules.volume_verdict([0.149] * 10)[0] == "FAIL"
    # 0.15 is not below the fail line, and it is outside 0.7–1.3.
    assert price_rules.volume_verdict([0.15] * 10)[0] == "EXPLAIN"
    assert price_rules.volume_verdict([2.0] * 10)[0] == "EXPLAIN"
    assert price_rules.volume_verdict([1.31] * 10)[0] == "EXPLAIN"


def test_volume_needs_every_session() -> None:
    status, median = price_rules.volume_verdict([1.0] * 9)
    assert status == "EXPLAIN"
    assert median == 1.0
    assert price_rules.volume_verdict([]) == ("EXPLAIN", None)


def test_even_count_median_averages_the_two_middle_values() -> None:
    status, median = price_rules.volume_verdict([1.0] * 5 + [3.0] * 5)
    assert median == 2.0
    assert status == "EXPLAIN"


def test_split_passes_when_the_jump_is_the_factor_and_the_adjusted_series_is_flat() -> None:
    assert price_rules.split_verdict(10.0, 1.0, 10.0, 1.0, 10.0) == "PASS"
    # Inside the 15% band passes. Just outside it fails.
    assert price_rules.split_verdict(11.4, 1.0, 10.0, 1.0, 10.0) == "PASS"
    assert price_rules.split_verdict(11.6, 1.0, 10.0, 1.0, 10.0) == "FAIL"
    assert price_rules.split_verdict(10.0, 1.14, 10.0, 1.0, 10.0) == "PASS"
    assert price_rules.split_verdict(10.0, 1.16, 10.0, 1.0, 10.0) == "FAIL"


def test_split_fails_when_the_factor_is_not_ten_or_the_raw_series_does_not_jump() -> None:
    assert price_rules.split_verdict(10.0, 1.0, 10.0, 1.0, 1.0) == "FAIL"
    assert price_rules.split_verdict(1.0, 1.0, 10.0, 1.0, 10.0) == "FAIL"
    assert price_rules.split_verdict(10.0, 10.0, 10.0, 1.0, 10.0) == "FAIL"
    assert price_rules.split_verdict(10.0, 1.0, 10.0, 1.0, None) == "FAIL"
    assert price_rules.split_verdict(10.0, 1.0, 10.0, 1.0, 10.001) == "FAIL"
    assert price_rules.split_verdict(10.0, 1.0, 10.0, 1.0, 10 + 1e-7) == "PASS"


def test_celg_passes_only_for_a_history_ending_on_the_last_session() -> None:
    last = date(2019, 11, 20)
    assert price_rules.delisted_verdict(_dates(last, config.DELISTED_MIN_ROWS)) == "PASS"
    assert price_rules.delisted_verdict(_dates(date(2019, 11, 19), 100)) == "PASS"
    assert price_rules.delisted_verdict(_dates(date(2019, 11, 21), 100)) == "PASS"
    assert price_rules.delisted_verdict(_dates(date(2019, 11, 18), 100)) == "FAIL"
    assert price_rules.delisted_verdict(_dates(date(2019, 11, 22), 100)) == "FAIL"
    assert price_rules.delisted_verdict(_dates(last, config.DELISTED_MIN_ROWS - 1)) == "FAIL"
    assert price_rules.delisted_verdict([]) == "FAIL"


def test_check_windows_match_the_decisions() -> None:
    assert config.SPLIT_MOVE_BAND == 0.15
    assert config.DELISTED_MIN_ROWS == 100
    assert config.DELISTED_LAST_EARLIEST == date(2019, 11, 19)
    assert config.DELISTED_LAST_LATEST == date(2019, 11, 21)
    assert config.DELISTED_REQUEST_START == date(2019, 1, 2)
    assert config.DELISTED_REQUEST_END == date(2019, 12, 31)
