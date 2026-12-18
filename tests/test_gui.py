"""The Surface page opens the research database read-only."""

from app import gui
from v2 import config, db


def test_the_research_database_is_opened_read_only(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "RESEARCH_DB", tmp_path / "research.duckdb")
    created = db.connect("research")
    created.close()
    seen = {}
    real_connect = db.connect

    def spy(name, read_only=False):
        seen["name"] = name
        seen["read_only"] = read_only
        return real_connect(name, read_only=read_only)

    monkeypatch.setattr(gui.db, "connect", spy)
    con = gui.research_con()
    con.close()
    assert seen == {"name": "research", "read_only": True}


def test_importing_the_page_does_not_draw_it() -> None:
    assert callable(gui.main)
