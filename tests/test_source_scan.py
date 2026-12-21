"""Source scan for the clock, missing-value and DDL rules in BUILD §10."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE_DIRS = (ROOT / "v2", ROOT / "app", ROOT / "research")
FILL_MARKS = ("fillna", "ffill", "bfill", "forward_fill")
DDL_MARKS = (
    "CREATE TABLE",
    "CREATE TEMP",
    "CREATE VIEW",
    "CREATE INDEX",
    "CREATE SCHEMA",
    "ALTER TABLE",
    "DROP TABLE",
    "DROP VIEW",
)
LOG_CLOCKS = {"_utc_now", "utc_now"}


def _py_files(folder: Path) -> list[Path]:
    return sorted(path for path in folder.rglob("*.py") if path.is_file())


def test_no_date_today_in_production_code() -> None:
    found = []
    for folder in CODE_DIRS:
        for path in _py_files(folder):
            if "date.today" in path.read_text(encoding="utf-8"):
                found.append(str(path.relative_to(ROOT)))
    assert found == []


def test_datetime_now_only_stamps_logs() -> None:
    found = []
    for folder in CODE_DIRS:
        for path in _py_files(folder):
            current = None
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("def "):
                    current = stripped[4:].split("(")[0]
                if "datetime.now" in line and current not in LOG_CLOCKS:
                    found.append(f"{path.relative_to(ROOT)}:{stripped}")
    assert found == []


def test_no_fillna_or_forward_fill_under_v2() -> None:
    found = []
    for path in _py_files(ROOT / "v2"):
        text = path.read_text(encoding="utf-8")
        for mark in FILL_MARKS:
            if mark in text:
                found.append(f"{path.relative_to(ROOT)}:{mark}")
    assert found == []


def test_ddl_lives_only_in_sql_files() -> None:
    found = []
    for folder in CODE_DIRS:
        for path in _py_files(folder):
            text = path.read_text(encoding="utf-8").upper()
            for mark in DDL_MARKS:
                if mark in text:
                    found.append(f"{path.relative_to(ROOT)}:{mark}")
    assert found == []


def test_tests_set_no_environment_variables() -> None:
    found = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        set_call = "." + "setenv("
        del_call = "." + "delenv("
        if set_call in text or del_call in text:
            found.append(str(path.relative_to(ROOT)))
    assert found == []
