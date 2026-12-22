"""Treasury CSV: the 3 Mo column by name, and a format that differs."""

from datetime import date
from pathlib import Path

import pytest

from v2 import rate_rows


def _fixture(name: str) -> str:
    path = Path(__file__).parent / "fixtures" / name
    return path.read_text(encoding="utf-8")


def test_fixture_reads_3_mo_by_name_and_sorts_dates() -> None:
    rows = rate_rows.rows_from(_fixture("treasury_2024.csv"), 2024)
    assert rows == [
        (date(2024, 1, 2), 5.40),
        (date(2024, 1, 3), 5.45),
    ]


def test_column_order_does_not_matter() -> None:
    text = "1 Yr, 3 Mo, Date\n4.80, 5.10, 02/01/2025\n"
    rows = rate_rows.rows_from(text, 2025)
    assert rows == [(date(2025, 2, 1), 5.10)]


def test_last_copy_of_a_date_wins_and_a_blank_line_is_skipped() -> None:
    text = (
        "\ufeffDate,3 Mo\n"
        "\n"
        "03/01/2023,4.80\n"
        "03/01/2023,4.90\n"
    )
    rows = rate_rows.rows_from(text, 2023)
    assert rows == [(date(2023, 3, 1), 4.90)]


def test_a_date_after_the_last_included_day_is_dropped() -> None:
    text = "Date,3 Mo\n04/30/2026,4.20\n05/04/2026,4.21\n"
    rows = rate_rows.rows_from(text, 2026)
    assert rows == [(date(2026, 4, 30), 4.20)]


def test_a_bad_holdout_cell_is_dropped_before_the_value_is_read() -> None:
    text = "Date,3 Mo\n04/30/2026,4.20\n05/04/2026,N/A\n"
    rows = rate_rows.rows_from(text, 2026)
    assert rows == [(date(2026, 4, 30), 4.20)]
    with pytest.raises(RuntimeError, match="format differs"):
        rate_rows.rows_from("Date,3 Mo\n04/30/2026,N/A\n", 2026)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Date,1 Mo\n01/02/2024,5.40\n",
        "Date,3 Mo\n2024-01-02,5.40\n",
        "Date,3 Mo\n1/2/2024,5.40\n",
        "Date,3 Mo\n01/02/2025,5.40\n",
        "Date,3 Mo\n01/02/2024,\n",
        "Date,3 Mo\n01/02/2024,N/A\n",
        "Date,3 Mo\n01/02/2024,nan\n",
    ],
)
def test_a_different_shape_raises(text: str) -> None:
    with pytest.raises(RuntimeError, match="format differs"):
        rate_rows.rows_from(text, 2024)
