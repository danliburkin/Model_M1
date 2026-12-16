"""Selection rules: expiries, spans, splits, the lattice, and the exposure band."""

from datetime import date, timedelta

from panel.calendar import (
    last_session_before,
    monthly_expiries,
    third_friday,
    window_start_for,
    xnys_sessions,
)
from panel.select import (
    LATTICE,
    close_range,
    cut_span,
    expiry_span,
    exposure_held,
    exposure_inside_band,
    is_standard_contract,
    keep_standard,
    lattice_in_band,
    lattice_points,
    massive_as_ofs,
    plan_underlying,
    select_contracts,
    select_lattice_strikes,
    selection_band,
    universe_names,
)


def test_window_start_and_end():
    run = date(2026, 12, 16)
    assert window_start_for(run) == max(date(2024, 12, 1), run - timedelta(days=720))
    assert window_start_for(date(2025, 1, 1)) == date(2024, 12, 1)
    assert last_session_before(date(2026, 12, 16)) == date(2026, 12, 15)


def test_standard_monthlies_include_the_required_dates():
    window_start = date(2024, 12, 1)
    window_end = date(2026, 11, 6)
    expiries = monthly_expiries(window_start, window_end)
    assert date(2025, 6, 20) in expiries
    assert date(2026, 4, 17) in expiries
    assert date(2026, 6, 18) in expiries
    assert third_friday(2025, 4) == date(2025, 4, 18)
    assert date(2025, 4, 18) not in expiries
    assert date(2025, 4, 17) in expiries
    assert all(window_start < expiry <= window_end + timedelta(days=100) for expiry in expiries)


def test_expiry_span_is_the_hundred_days_before_expiry():
    window_start = date(2024, 12, 1)
    window_end = date(2026, 11, 6)
    expiry = date(2025, 6, 20)
    start, end = expiry_span(expiry, window_start, window_end)
    assert start == date(2025, 3, 12)
    assert end == date(2025, 6, 19)
    clipped = expiry_span(date(2025, 1, 17), window_start, window_end)
    assert clipped[0] == window_start


def test_split_cuts_the_span_and_lists_the_first_part_before_the_ex_date():
    sessions = xnys_sessions(date(2025, 3, 1), date(2025, 6, 30))
    parts = cut_span(date(2025, 3, 12), date(2025, 6, 19), [date(2025, 4, 10)], sessions)
    assert len(parts) == 2
    assert parts[0].span_start == date(2025, 3, 12)
    assert parts[0].span_end == date(2025, 4, 9)
    assert parts[0].as_of_override == date(2025, 4, 9)
    assert parts[0].split_ex == date(2025, 4, 10)
    assert parts[1].span_start == date(2025, 4, 10)
    assert parts[1].span_end == date(2025, 6, 19)
    assert parts[1].as_of_override is None
    assert cut_span(date(2025, 3, 12), date(2025, 6, 19), [], sessions)[0].span_end == date(
        2025, 6, 19
    )


def test_standard_contract_filter_rejects_adjusted_root_b1vda():
    assert is_standard_contract("O:NVDA250620C00140000", "NVDA", 100)
    assert not is_standard_contract("O:B1VDA250620C00140000", "NVDA", 100)
    assert not is_standard_contract("O:NVDA250620C00140000", "NVDA", 10)
    kept, dropped = keep_standard(
        [
            {
                "ticker": "O:NVDA250620C00140000",
                "shares_per_contract": 100,
                "strike_price": 140,
                "contract_type": "call",
            },
            {
                "ticker": "O:B1VDA250620C00140000",
                "shares_per_contract": 100,
                "strike_price": 140,
                "contract_type": "call",
            },
        ],
        "NVDA",
    )
    assert dropped == 1
    assert [row["ticker"] for row in kept] == ["O:NVDA250620C00140000"]


def test_lattice_does_not_depend_on_prices():
    assert lattice_points() == LATTICE
    assert lattice_points() == tuple(1.05**j for j in range(-40, 251))
    low = lattice_in_band(100, 110)
    high = lattice_in_band(200, 220)
    assert low == [point for point in LATTICE if 100 <= point <= 110]
    assert high == [point for point in LATTICE if 200 <= point <= 220]
    assert [2 * point for point in low] != high
    assert all(point in LATTICE for point in low)


def test_lattice_keeps_a_near_strike_and_drops_a_far_one():
    point = next(item for item in LATTICE if 100 <= item <= 110)
    near = point * 1.01
    far = point * 1.04
    assert select_lattice_strikes([near], point * 0.99, point * 1.02) == [near]
    assert select_lattice_strikes([far], point * 0.99, point * 1.02) == []
    rows = [
        {"strike_price": near, "contract_type": "call", "ticker": "C"},
        {"strike_price": near, "contract_type": "put", "ticker": "P"},
    ]
    selected = select_contracts(rows, point * 0.99, point * 1.02, "massive")
    assert {row["contract_type"] for row in selected} == {"call", "put"}
    band_lo, band_hi = selection_band(100, 100)
    wide = [
        {"strike_price": strike, "contract_type": "call"}
        for strike in (80, 90, 100, 110, 120)
    ]
    alpaca = select_contracts(wide, band_lo, band_hi, "alpaca")
    assert [row["strike_price"] for row in alpaca] == [80, 90, 100, 110, 120]


def test_massive_ladder_starts_at_the_oldest_session():
    expiry = date(2025, 6, 20)
    sessions = xnys_sessions(date(2025, 3, 1), date(2025, 6, 19))
    as_ofs = massive_as_ofs(expiry, date(2025, 3, 12), date(2025, 6, 19), sessions)
    assert as_ofs[0] == date(2025, 3, 12)
    assert as_ofs == sorted(as_ofs)
    assert all(date(2025, 3, 12) <= day <= date(2025, 6, 19) for day in as_ofs)


def test_exposure_band_contains_every_session_of_every_span():
    sessions = xnys_sessions(date(2025, 3, 12), date(2025, 6, 19))
    closes = {session: 100.0 + index for index, session in enumerate(sessions)}
    # A split halves the later prices. Each part has its own band.
    ex_date = date(2025, 5, 12)
    for session in list(closes):
        if session >= ex_date:
            closes[session] = closes[session] / 2
    plans = plan_underlying(
        "NVDA",
        date(2024, 12, 1),
        date(2025, 6, 19),
        closes,
        [ex_date],
        xnys_sessions(date(2025, 3, 1), date(2025, 6, 30)),
        expiry_filter=date(2025, 6, 20),
    )
    assert len(plans) == 2
    assert any(plan.split_ex == ex_date for plan in plans)
    for plan in plans:
        assert exposure_held(plan, closes)
        span_closes = close_range(closes, plan.span_start, plan.span_end)
        assert span_closes == (plan.s_lo, plan.s_hi)
        for session in sessions:
            if plan.span_start <= session <= plan.span_end:
                assert exposure_inside_band(closes[session], plan.s_lo, plan.s_hi)


def test_universe_b_names_the_missing_members_file(tmp_path):
    missing = tmp_path / "ndx_members.json"
    try:
        universe_names("b", missing)
    except FileNotFoundError as exc:
        assert "ndx_members.json" in str(exc)
    else:
        raise AssertionError("expected a missing-file error")
