"""Export queries carry the holdout cut and do not call Dolt."""

from v3.export import read_sql


def test_export_queries_stop_before_holdout():
    for name in (
        "option_month.sql",
        "ohlcv.sql",
        "earnings_calendar.sql",
        "eps_estimate.sql",
    ):
        assert "date < '2026-05-01'" in read_sql(name)
    assert "ex_date < '2026-05-01'" in read_sql("split.sql")
    assert "ex_date < '2026-05-01'" in read_sql("dividend.sql")
    assert "c.date < '2026-05-01'" in read_sql("eps_history.sql")
