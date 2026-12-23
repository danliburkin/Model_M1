"""Lean rules on invented option rows."""

from datetime import date, timedelta

from v3.lean import lean_on_day

DAY = date(2024, 6, 3)
EXPIRY = DAY + timedelta(days=30)


def quote(strike, kind, delta, vol=0.30, bid=3.0, ask=3.2, expiry=EXPIRY):
    return {
        "date": DAY,
        "act_symbol": "AAA",
        "expiration": expiry,
        "strike": strike,
        "call_put": kind,
        "bid": bid,
        "ask": ask,
        "vol": vol,
        "delta": delta,
    }


def test_same_vol_keeps_put_nearest_half_delta():
    rows = [
        quote(90, "Put", -0.27, vol=0.40),
        quote(80, "Put", -0.12, vol=0.40),
        quote(70, "Put", -0.04, vol=0.40),
        quote(100, "Call", 0.50, vol=0.25),
    ]
    assert lean_on_day(rows) == 0.40 - 0.25


def test_copy_outside_band_leaves_no_usable_put():
    rows = [
        quote(90, "Put", -0.47, vol=0.40),
        quote(80, "Put", -0.27, vol=0.40),
        quote(100, "Call", 0.50, vol=0.25),
    ]
    assert lean_on_day(rows) is None


def test_quote_gap_rule():
    call = quote(100, "Call", 0.50, vol=0.25, bid=3.0, ask=5.0)
    put = quote(90, "Put", -0.25, vol=0.40, bid=3.0, ask=5.0)
    assert lean_on_day([put, call]) == 0.40 - 0.25
    assert lean_on_day([quote(90, "Put", -0.25, bid=0.0, ask=1.0), call]) is None
    assert lean_on_day([quote(90, "Put", -0.25, bid=3.0, ask=2.0), call]) is None


def test_expiry_nearer_thirty_days():
    near = DAY + timedelta(days=25)
    far = DAY + timedelta(days=35)
    rows = [
        quote(90, "Put", -0.25, vol=0.41, expiry=near),
        quote(100, "Call", 0.50, vol=0.21, expiry=near),
        quote(90, "Put", -0.25, vol=0.55, expiry=far),
        quote(100, "Call", 0.50, vol=0.22, expiry=far),
    ]
    assert lean_on_day(rows) == 0.41 - 0.21
