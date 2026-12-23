"""Move readiness does not compute the score return."""

from datetime import date

from v3.returns import move_ready


def test_missing_amount_is_not_ready():
    closes = {("AAA", date(2024, 6, 3)): 10, ("AAA", date(2024, 6, 10)): 11, ("SPY", date(2024, 6, 3)): 20, ("SPY", date(2024, 6, 10)): 21}
    assert move_ready("AAA", date(2024, 6, 3), date(2024, 6, 10), closes, [], [(date(2024, 6, 5), None)]) is False
    assert move_ready("AAA", date(2024, 6, 3), date(2024, 6, 10), closes, [], []) is True
