"""CIK candidate check: ranges, Tiingo meta, lookup matches, missing rows."""

import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from v2 import cik_candidates, checks, config, db, http

AGENT = "Example Research research@example.com"
KEY = "tiingo-key-123456"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
LOOKUP = (FIXTURES / "cik_lookup.txt").read_text(encoding="utf-8")
PART_META = json.loads((FIXTURES / "tiingo_meta_part.json").read_text(encoding="utf-8"))
ZETA_META = json.loads((FIXTURES / "tiingo_meta_zeta.json").read_text(encoding="utf-8"))


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 4, 30, 15, 0, 0)
        self.slept = []

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now = self.now + timedelta(seconds=seconds)


class Response:
    def __init__(self, status_code: int, payload) -> None:
        self.status_code = status_code
        self.payload = payload
        self.text = payload if isinstance(payload, str) else ""

    def json(self):
        if isinstance(self.payload, str):
            raise ValueError("not json")
        return self.payload


class FakeGet:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None):
        self.calls.append(
            {"url": url, "params": params, "headers": headers, "timeout": timeout}
        )
        return self.handler(url)


@pytest.fixture(autouse=True)
def fresh_pace():
    http._last_call.clear()
    yield
    http._last_call.clear()


def _sessions(con, days: list[date]) -> None:
    previous = None
    for index, day in enumerate(days):
        nxt = days[index + 1] if index + 1 < len(days) else None
        con.execute(
            "INSERT INTO session (date, prev_date, next_date) VALUES (?, ?, ?)",
            [day, previous, nxt],
        )
        previous = day


def _db(members: list[tuple[date, str]], mapped: list[tuple] | None = None):
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    days = sorted({day for day, _ in members})
    _sessions(con, days)
    con.executemany("INSERT INTO member_day (date, ticker) VALUES (?, ?)", members)
    for row in mapped or []:
        con.execute(
            """
            INSERT INTO cik_map (ticker, valid_from, valid_to, cik, company, origin)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            row,
        )
    return con


def _handler(meta_by_ticker: dict, missing: set[str] | None = None):
    gone = missing or set()

    def handle(url: str):
        if url == config.CIK_LOOKUP_URL:
            return Response(200, LOOKUP)
        for ticker, payload in meta_by_ticker.items():
            if url == cik_candidates.meta_url(ticker):
                if ticker in gone:
                    return Response(404, {"detail": "Not found."})
                return Response(200, payload)
        raise AssertionError(f"unexpected url {url}")

    return handle


def test_two_membership_ranges_and_an_exact_candidate(tmp_path) -> None:
    con = _db(
        [
            (date(2018, 6, 1), "AAPL"),
            (date(2018, 6, 1), "PART"),
            (date(2018, 6, 4), "AAPL"),
            (date(2024, 1, 2), "AAPL"),
            (date(2024, 1, 2), "PART"),
            (date(2024, 1, 3), "AAPL"),
            (date(2024, 1, 3), "PART"),
        ],
        [("AAPL", date(2011, 1, 3), None, 320193, "Apple Inc.", "sec_tickers")],
    )
    clock = Clock()
    get = FakeGet(_handler({"PART": PART_META}))
    path = cik_candidates.write_candidates(
        con, get, KEY, AGENT, path=tmp_path / "cik_candidates.md", clock=clock, sleep=clock.sleep
    )
    text = path.read_text(encoding="utf-8")
    assert "## PART" in text
    assert "## AAPL" not in text
    assert "Membership: 2018-06-01 to 2018-06-01; 2024-01-02 to 2024-01-03" in text
    assert "Tiingo: Partner One, Inc., 2010-01-04 to 2026-04-30" in text
    assert "- PARTNER ONE INC: 1111111" in text
    assert "SEC lookup: 11 rows; skipped: 0 with an empty name, 0 malformed" in text
    assert get.calls[0]["url"] == config.CIK_LOOKUP_URL
    assert get.calls[0]["headers"] == {"User-Agent": AGENT}
    assert get.calls[1]["url"] == cik_candidates.meta_url("PART")
    assert get.calls[1]["headers"]["Authorization"] == "Token " + KEY
    logged = con.execute(
        "SELECT source, url_without_key FROM http_log ORDER BY rowid"
    ).fetchall()
    assert logged[0] == ("sec", config.CIK_LOOKUP_URL)
    assert KEY not in logged[1][1]
    assert AGENT not in logged[0][1]


def test_no_tiingo_row_is_written(tmp_path) -> None:
    con = _db([(date(2019, 1, 2), "CELG")])
    clock = Clock()
    get = FakeGet(_handler({"CELG": {}}, missing={"CELG"}))
    path = cik_candidates.write_candidates(
        con, get, KEY, AGENT, path=tmp_path / "cik_candidates.md", clock=clock, sleep=clock.sleep
    )
    text = path.read_text(encoding="utf-8")
    assert "## CELG" in text
    assert "Membership: 2019-01-02 to 2019-01-02" in text
    assert "Tiingo: no row" in text
    assert "Candidates: none (no Tiingo name)" in text
    assert "CELGENE" not in text


def test_no_candidate_lists_near_names(tmp_path) -> None:
    con = _db([(date(2020, 1, 2), "ZETA")])
    clock = Clock()
    get = FakeGet(_handler({"ZETA": ZETA_META}))
    path = cik_candidates.write_candidates(
        con, get, KEY, AGENT, path=tmp_path / "cik_candidates.md", clock=clock, sleep=clock.sleep
    )
    text = path.read_text(encoding="utf-8")
    assert "Tiingo: Zeta Analytics Inc, 2015-06-01 to 2026-04-30" in text
    assert "Candidates: none" in text
    assert "Near names:" in text
    near_lines = [line for line in text.splitlines() if line.startswith("- ZETA")]
    assert 1 <= len(near_lines) <= config.CIK_NEAR_LIMIT
    assert all("OTHER NAME" not in line for line in text.splitlines())
    assert "PARTNER ONE" not in text


def test_second_tiingo_call_waits_the_pace(tmp_path) -> None:
    con = _db(
        [
            (date(2019, 1, 2), "CELG"),
            (date(2020, 1, 2), "ZETA"),
        ]
    )
    clock = Clock()
    get = FakeGet(
        _handler(
            {
                "CELG": {
                    "ticker": "CELG",
                    "name": "Celgene Corp",
                    "startDate": "1987-07-29",
                    "endDate": "2019-11-20",
                },
                "ZETA": ZETA_META,
            }
        )
    )
    cik_candidates.write_candidates(
        con, get, KEY, AGENT, path=tmp_path / "cik_candidates.md", clock=clock, sleep=clock.sleep
    )
    assert clock.slept == [config.TIINGO_PACE_S]
    text = (tmp_path / "cik_candidates.md").read_text(encoding="utf-8")
    assert "- CELGENE CORP: 816284" in text
    assert "- CELGENE CORPORATION /DE/: 816284" in text


def test_empty_membership_does_not_fetch(tmp_path) -> None:
    con = db.connect(":memory:")
    db.run_sql_file(con, config.RAW_SCHEMA)
    get = FakeGet(_handler({}))
    with pytest.raises(RuntimeError, match="members"):
        cik_candidates.write_candidates(
            con, get, KEY, AGENT, path=tmp_path / "out.md", clock=Clock()
        )
    assert get.calls == []


def test_main_writes_cik_candidates(tmp_path, monkeypatch) -> None:
    raw = tmp_path / "raw.duckdb"
    monkeypatch.setattr(config, "RAW_DB", raw)
    monkeypatch.setattr(config, "CHECKS_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["v2.checks", "cik-candidates"])
    monkeypatch.setattr(
        cik_candidates.keys,
        "read",
        lambda name: KEY if name == config.TIINGO_KEY_ENV else AGENT,
    )
    con = db.connect(str(raw))
    db.run_sql_file(con, config.RAW_SCHEMA)
    _sessions(con, [date(2018, 6, 1), date(2018, 6, 4), date(2024, 1, 2)])
    con.execute(
        "INSERT INTO member_day (date, ticker) VALUES (?, ?)",
        [date(2018, 6, 1), "PART"],
    )
    con.close()

    def fake_get(url, params=None, headers=None, timeout=None):
        return _handler({"PART": PART_META})(url)

    monkeypatch.setattr(cik_candidates.requests, "get", fake_get)
    checks.main()
    text = (tmp_path / "cik_candidates.md").read_text(encoding="utf-8")
    assert "## PART" in text
    assert "Membership: 2018-06-01 to 2018-06-01" in text
