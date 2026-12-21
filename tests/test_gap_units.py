"""Empty and error download units for gaps.md."""

from tests.gap_db import raw

from v2 import gap_units


def test_latest_empty_and_error_units_are_listed() -> None:
    con = raw()
    con.execute(
        """
        INSERT INTO job_log (
            job, args, started_at, finished_at, rows_written, status, note
        )
        VALUES
            ('pull_stocks', 'ticker=AAA', '2024-02-01', '2024-02-01', 0, 'ok', NULL),
            ('pull_tiingo', 'ticker=BBB', '2024-02-01', '2024-02-01', 0, 'empty', NULL),
            ('pull_options', 'underlying=CCC', '2024-02-01', '2024-02-01', 0, 'error', 'HTTP 500'),
            ('pull_sec', 'facts cik=1', '2024-02-01', '2024-02-01', 0, 'ok', '404 no data'),
            ('pull_rates', 'year=2024', '2024-02-01', '2024-02-01', 2, 'ok', NULL),
            ('pull_stocks', 'ticker=AAA', '2024-02-02', '2024-02-02', 4, 'ok', NULL)
        """
    )
    lines = gap_units.unit_lines(con)
    text = "\n".join(lines)
    assert "| pull_stocks | ticker=AAA |" not in text
    assert "| pull_tiingo | ticker=BBB | empty |" in text
    assert "| pull_options | underlying=CCC | error | HTTP 500 |" in text
    assert "| pull_sec | facts cik=1 | empty | 404 no data |" in text
    assert "| pull_rates | year=2024 |" not in text
    con.close()


def test_no_empty_or_error_units() -> None:
    con = raw()
    assert gap_units.unit_lines(con) == ["No empty or error units."]
    con.close()
