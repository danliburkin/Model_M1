"""The project file is the approved v2 stack, and the README points at the runbook."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

APPROVED_DEPENDENCIES = [
    "duckdb==1.1.3",
    "pandas",
    "numpy",
    "scipy",
    "statsmodels",
    "scikit-learn>=1.4,<1.14",
    "requests",
    "streamlit",
    "plotly",
    "python-dotenv",
    "exchange_calendars",
    "nasdaq-100-ticker-history @ git+https://github.com/jmccarrell/n100tickers@4ce85254b67f27540abedbb93a109687eafe39f0",
]


def test_pyproject_declares_the_v2_stack() -> None:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    assert project["requires-python"] == ">=3.11"
    assert project["dependencies"] == APPROVED_DEPENDENCIES
    assert project["optional-dependencies"]["dev"] == ["pytest"]
    assert data["tool"]["setuptools"]["packages"] == ["v2", "v3", "app", "research"]
    pytest_options = data["tool"]["pytest"]["ini_options"]
    assert pytest_options["testpaths"] == ["tests"]
    assert pytest_options["pythonpath"] == ["."]


def test_v2_app_and_research_import() -> None:
    import app
    import research
    import v2

    assert app.__name__ == "app"
    assert research.__name__ == "research"
    assert v2.__name__ == "v2"


def test_readme_v2_section_points_at_the_runbook() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    heading = "## v2: how to run"
    assert heading in text
    section = text.split(heading, 1)[1].split("\n## ", 1)[0]
    assert "docs/v2/RUNBOOK.md" in section
