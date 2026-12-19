"""Monthly expiries: a closed Friday moves back, and August 2026 is last."""

from datetime import date

from v2 import config, option_expiry


def test_third_friday_is_the_calendar_friday() -> None:
    assert option_expiry.third_friday(2025, 4) == date(2025, 4, 18)
    assert option_expiry.third_friday(2026, 6) == date(2026, 6, 19)
    assert option_expiry.third_friday(2026, 8) == date(2026, 8, 21)


def test_default_window_moves_closed_fridays_and_ends_in_august_2026() -> None:
    # 2025-04-18 is Good Friday. 2026-06-19 is Juneteenth. Both are closed.
    found = option_expiry.expiries(config.OPTION_START, config.OPTION_END)
    assert found == [
        date(2024, 1, 19),
        date(2024, 2, 16),
        date(2024, 3, 15),
        date(2024, 4, 19),
        date(2024, 5, 17),
        date(2024, 6, 21),
        date(2024, 7, 19),
        date(2024, 8, 16),
        date(2024, 9, 20),
        date(2024, 10, 18),
        date(2024, 11, 15),
        date(2024, 12, 20),
        date(2025, 1, 17),
        date(2025, 2, 21),
        date(2025, 3, 21),
        date(2025, 4, 17),
        date(2025, 5, 16),
        date(2025, 6, 20),
        date(2025, 7, 18),
        date(2025, 8, 15),
        date(2025, 9, 19),
        date(2025, 10, 17),
        date(2025, 11, 21),
        date(2025, 12, 19),
        date(2026, 1, 16),
        date(2026, 2, 20),
        date(2026, 3, 20),
        date(2026, 4, 17),
        date(2026, 5, 15),
        date(2026, 6, 18),
        date(2026, 7, 17),
        date(2026, 8, 21),
    ]
    assert date(2025, 4, 18) not in found
    assert date(2026, 6, 19) not in found


def test_the_command_window_clips_the_first_and_last_expiry() -> None:
    late = option_expiry.expiries(date(2024, 1, 13), date(2026, 4, 30))
    assert date(2024, 1, 19) not in late
    assert late[0] == date(2024, 2, 16)
    early = option_expiry.expiries(date(2024, 1, 2), date(2026, 4, 1))
    assert early[-1] == date(2026, 7, 17)
    assert date(2026, 8, 21) not in early
    assert option_expiry.expiries(date(2023, 6, 1), date(2023, 6, 1)) == []


def test_bar_window_stops_the_day_before_expiry_and_on_the_command_dates() -> None:
    assert option_expiry.bar_window(
        date(2025, 4, 17), date(2025, 4, 1), date(2025, 4, 30)
    ) == (date(2025, 4, 1), date(2025, 4, 16))
    assert option_expiry.bar_window(
        date(2025, 2, 21), date(2025, 2, 3), date(2025, 2, 28)
    ) == (date(2025, 2, 3), date(2025, 2, 20))


def test_pair_args_include_the_command_window() -> None:
    assert option_expiry.pair_args(
        "AAPL", date(2025, 4, 17), date(2025, 2, 3), date(2025, 2, 28)
    ) == "underlying=AAPL expiry=2025-04-17 start=2025-02-03 end=2025-02-28"


def test_a_holdout_date_and_an_inverted_window_are_rejected() -> None:
    try:
        option_expiry.check_window(date(2024, 1, 2), date(2026, 5, 1))
    except RuntimeError as error:
        assert "holdout" in str(error)
    else:
        raise AssertionError("holdout was accepted")
    try:
        option_expiry.check_window(date(2024, 2, 1), date(2024, 1, 2))
    except RuntimeError as error:
        assert "start is after end" in str(error)
    else:
        raise AssertionError("inverted window was accepted")
