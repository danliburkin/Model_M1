"""European prices: put–call parity, a price round trip, and no root."""

import math

import pytest

from v2 import bs, config


# S=42, K=40, r=0.10, q=0, σ=0.20, T=0.5. The call is the usual 4.76 case.
_CALL = 4.759422392871532
_PUT = 0.8085993729000922


def test_textbook_call_and_put() -> None:
    args = (42.0, 40.0, 0.5, 0.10, 0.0, 0.20)
    assert bs.bs_price(*args, "C") == pytest.approx(_CALL, abs=1e-12)
    assert bs.bs_price(*args, "P") == pytest.approx(_PUT, abs=1e-12)


def test_put_call_parity() -> None:
    cases = (
        (42.0, 40.0, 0.5, 0.10, 0.0, 0.20),
        (100.0, 100.0, 0.25, 0.03, 0.01, 0.25),
        (80.0, 100.0, 1.0, 0.05, 0.04, 0.40),
        (120.0, 90.0, 30 / config.YEAR_DAYS, 0.0, 0.0, 0.20),
        (50.0, 60.0, 120 / config.YEAR_DAYS, 0.02, 0.03, 0.80),
    )
    for spot, strike, t_years, r, q, sigma in cases:
        call = bs.bs_price(spot, strike, t_years, r, q, sigma, "C")
        put = bs.bs_price(spot, strike, t_years, r, q, sigma, "P")
        grown = bs.forward(spot, t_years, r, q)
        discount = math.exp(-r * t_years)
        assert call - put == pytest.approx(discount * (grown - strike), abs=1e-10)
        assert grown == pytest.approx(spot * math.exp((r - q) * t_years), abs=1e-12)


def test_price_round_trips_through_iv_on_a_grid() -> None:
    spots = (50.0, 100.0, 200.0)
    ratios = (0.80, 0.90, 1.00, 1.10, 1.20)
    days = (7, 30, 60, 120)
    rates = (0.0, 0.03, 0.05)
    dividends = (0.0, 0.01, 0.03)
    sigmas = (0.15, 0.30, 0.50, 0.80)
    checked = 0
    for spot in spots:
        for ratio in ratios:
            strike = spot * ratio
            for day_count in days:
                t_years = day_count / config.YEAR_DAYS
                for r in rates:
                    for q in dividends:
                        for sigma in sigmas:
                            for kind in config.OPTION_TYPES:
                                price = bs.bs_price(
                                    spot, strike, t_years, r, q, sigma, kind
                                )
                                # Below the $0.10 filter a 7-day wing is a zero
                                # in float, so the root is not identified.
                                if price < config.MIN_VWAP:
                                    continue
                                found = bs.implied_vol(
                                    price, spot, strike, t_years, r, q, kind
                                )
                                assert found is not None
                                again = bs.bs_price(
                                    spot, strike, t_years, r, q, found, kind
                                )
                                assert again == pytest.approx(price, abs=1e-6)
                                checked += 1
    assert checked == 3738


def test_no_root_returns_none() -> None:
    spot, strike = 100.0, 100.0
    t_years = 30 / config.YEAR_DAYS
    r, q = 0.03, 0.01
    for kind in config.OPTION_TYPES:
        low = bs.bs_price(spot, strike, t_years, r, q, config.IV_MIN, kind)
        high = bs.bs_price(spot, strike, t_years, r, q, config.IV_MAX, kind)
        assert low > 0.05
        assert bs.implied_vol(low, spot, strike, t_years, r, q, kind) == (
            pytest.approx(config.IV_MIN)
        )
        assert bs.implied_vol(high, spot, strike, t_years, r, q, kind) == (
            pytest.approx(config.IV_MAX)
        )
        assert bs.implied_vol(low / 2, spot, strike, t_years, r, q, kind) is None
        assert bs.implied_vol(high + 1.0, spot, strike, t_years, r, q, kind) is None
    assert bs.implied_vol(spot, spot, strike, t_years, r, q, "C") is None
    assert bs.implied_vol(strike, spot, strike, t_years, r, q, "P") is None


def test_kind_must_be_c_or_p() -> None:
    with pytest.raises(ValueError):
        bs.bs_price(100.0, 100.0, 0.1, 0.01, 0.0, 0.2, "call")
    with pytest.raises(ValueError):
        bs.implied_vol(1.0, 100.0, 100.0, 0.1, 0.01, 0.0, "call")
