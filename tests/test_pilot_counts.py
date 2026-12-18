"""Usable share, smile totals and feature statuses on a tiny database."""

import pytest

from tests.pilot_db import research

from v2 import pilot_counts, pilot_rank


def test_usable_share_and_smiles() -> None:
    con = research()
    names = pilot_rank.pilot_names(con)
    usable = {row.ticker: (row.sessions, row.usable) for row in pilot_counts.usable_rows(con, names)}
    assert usable["AAPL"] == (3, 0)
    assert usable["CCC"] == (3, 2)
    smiles = {(row.ticker, row.expiry.isoformat()): row for row in pilot_counts.smile_rows(con, names)}
    march = smiles[("CCC", "2025-03-21")]
    assert (march.sessions, march.points, march.fits, march.too_few) == (2, 13, 1, 1)
    assert (march.bad_fit, march.other, march.dividend, march.no_solution) == (0, 0, 1, 1)
    april = smiles[("CCC", "2025-04-17")]
    assert (april.sessions, april.points, april.bad_fit, april.no_solution) == (1, 4, 1, 0)
    may = smiles[("CCC", "2025-05-16")]
    assert (may.sessions, may.points, may.no_solution) == (0, 0, 1)
    statuses = [(row.status, row.sessions) for row in pilot_counts.status_rows(con, names)]
    assert statuses == [("kept", 2), ("no_bracket", 1)]
    con.close()


def test_no_pilot_sessions_raises() -> None:
    con = research()
    con.execute("DELETE FROM session WHERE date >= DATE '2025-02-01'")
    with pytest.raises(RuntimeError, match="no sessions from 2025-02-03 through 2025-02-28"):
        pilot_counts.usable_rows(con, ("CCC",))
    con.close()
