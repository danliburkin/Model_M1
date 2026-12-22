"""The download page draws view rows and does not open a database."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import downloads
from v2 import config, download_view

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app" / "downloads.py"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "progress.jsonl"


def test_importing_the_page_does_not_draw_it() -> None:
    assert callable(downloads.main)


def test_the_page_reads_progress_and_not_duckdb() -> None:
    text = APP.read_text(encoding="utf-8")
    assert "download_view" in text
    assert "PROGRESS_PATH" in text
    assert "st.fragment" in text
    assert "meta http-equiv" not in text
    assert "duckdb" not in text
    assert "research" not in text


def test_streamlit_binds_to_localhost() -> None:
    text = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert 'address = "127.0.0.1"' in text
    assert "gatherUsageStats = false" in text


def _copy_fixture() -> None:
    Path(config.PROGRESS_PATH).write_text(
        FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
    )


def _app() -> AppTest:
    return AppTest.from_file(str(APP), default_timeout=15).run()


def _job_table(at: AppTest):
    return at.dataframe[0].value


def test_an_earlier_run_stays_picked_after_a_rerun() -> None:
    _copy_fixture()
    at = _app()
    assert at.selectbox[0].value == config.DOWNLOAD_LATEST_RUN
    events = download_view.read_events(Path(config.PROGRESS_PATH))
    earlier = download_view.list_runs(events)[0]["start"]
    at.selectbox[0].select(earlier).run()
    assert at.selectbox[0].value == earlier
    jobs = list(_job_table(at)["job"])
    assert jobs == ["pull_stocks", "pull_rates", "pull_options"]
    at.run()
    assert at.selectbox[0].value == earlier
    assert list(_job_table(at)["job"]) == ["pull_stocks", "pull_rates", "pull_options"]


def test_two_runs_with_one_run_id_give_each_its_own_rows() -> None:
    Path(config.PROGRESS_PATH).write_text(
        "\n".join(
            [
                '{"job":"downloads","kind":"run_start","at":"2026-04-30T10:00:00Z","run_id":"SAME","jobs":["pull_stocks"]}',
                '{"job":"pull_stocks","kind":"job_start","at":"2026-04-30T10:00:00Z","module":"v2.pull_stocks","args":[]}',
                '{"job":"downloads","kind":"run_stop","at":"2026-04-30T10:01:00Z"}',
                '{"job":"downloads","kind":"run_start","at":"2026-04-30T10:00:00Z","run_id":"SAME","jobs":["pull_rates"]}',
                '{"job":"pull_rates","kind":"job_start","at":"2026-04-30T10:00:00Z","module":"v2.pull_rates","args":[]}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    at = _app()
    events = download_view.read_events(Path(config.PROGRESS_PATH))
    runs = download_view.list_runs(events)
    at.selectbox[0].select(runs[0]["start"]).run()
    assert list(_job_table(at)["job"]) == ["pull_stocks"]
    at.selectbox[0].select(runs[1]["start"]).run()
    assert list(_job_table(at)["job"]) == ["pull_rates"]


def test_a_stopped_job_with_units_left_shows_no_time_left() -> None:
    _copy_fixture()
    at = _app()
    events = download_view.read_events(Path(config.PROGRESS_PATH))
    stopped = download_view.list_runs(events)[1]["start"]
    at.selectbox[0].select(stopped).run()
    table = _job_table(at)
    stocks = table[table["job"] == "pull_stocks"].iloc[0]
    assert stocks["state"] == "stopped"
    assert stocks["units"] == "1 of 4"
    assert stocks["time left"] == "—"
