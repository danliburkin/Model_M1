"""The download page draws view rows and does not open a database."""

from pathlib import Path

from app import downloads

ROOT = Path(__file__).resolve().parents[1]


def test_importing_the_page_does_not_draw_it() -> None:
    assert callable(downloads.main)


def test_the_page_reads_progress_and_not_duckdb() -> None:
    text = (ROOT / "app" / "downloads.py").read_text(encoding="utf-8")
    assert "download_view" in text
    assert "PROGRESS_PATH" in text
    assert "duckdb" not in text
    assert "research" not in text


def test_streamlit_binds_to_localhost() -> None:
    text = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert 'address = "127.0.0.1"' in text
