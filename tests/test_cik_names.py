"""Name normalisation and CIK lookup matching."""

from pathlib import Path

import pytest

from v2 import cik_names, config

LOOKUP = Path(__file__).resolve().parent / "fixtures" / "cik_lookup.txt"


def test_normalise_drops_tag_punctuation_and_suffix() -> None:
    assert cik_names.normalise("Apple Inc.") == "APPLE"
    assert cik_names.normalise("MICROSOFT CORPORATION") == "MICROSOFT"
    assert cik_names.normalise("Celgene Corporation /DE/") == "CELGENE"
    assert cik_names.normalise("  Partner,  One   Inc.  ") == "PARTNER ONE"
    assert cik_names.normalise("AT&T Inc.") == "ATT"
    assert cik_names.normalise("The Coca-Cola Co") == "THE COCACOLA"
    assert cik_names.normalise("Example PLC") == "EXAMPLE"
    assert cik_names.normalise("Example NV") == "EXAMPLE"
    assert cik_names.normalise("Example LP") == "EXAMPLE"
    assert cik_names.normalise("Example LTD") == "EXAMPLE"
    assert cik_names.normalise("Example CORP") == "EXAMPLE"


def _good_lines(count: int) -> str:
    return "\n".join(f"NAME {index}:0000000001:" for index in range(count))


def test_parse_lookup_keeps_former_names() -> None:
    rows = cik_names.parse_lookup(LOOKUP.read_text(encoding="utf-8")).rows
    names = [name for name, cik in rows if cik == 816284]
    assert names == ["CELGENE CORP", "CELGENE CORPORATION /DE/"]
    assert ("APPLE INC", 320193) in rows


def test_empty_name_line_is_skipped_and_counted() -> None:
    parsed = cik_names.parse_lookup(":0001003197:\n" + _good_lines(100))
    assert parsed.empty_names == 1
    assert parsed.malformed == 0
    assert len(parsed.rows) == 100
    assert all(name for name, _cik in parsed.rows)


def test_name_with_a_colon_parses() -> None:
    parsed = cik_names.parse_lookup("ABC: FUND:0000000001:\n")
    assert parsed.rows == [("ABC: FUND", 1)]
    assert parsed.empty_names == 0
    assert parsed.malformed == 0


def test_malformed_line_is_skipped_and_counted() -> None:
    parsed = cik_names.parse_lookup("not a lookup line\n" + _good_lines(100))
    assert parsed.malformed == 1
    assert parsed.empty_names == 0
    assert len(parsed.rows) == 100


def test_parse_raises_when_no_row_parses() -> None:
    with pytest.raises(RuntimeError, match="no NAME:CIK:"):
        cik_names.parse_lookup(":0001003197:\nnot a lookup line\n")


def test_parse_raises_when_skipped_lines_exceed_one_percent() -> None:
    text = ":0001003197:\nnot a lookup line\n" + _good_lines(100)
    with pytest.raises(RuntimeError, match="1%"):
        cik_names.parse_lookup(text)


def test_exact_match_uses_the_normalised_name() -> None:
    rows = cik_names.parse_lookup(LOOKUP.read_text(encoding="utf-8")).rows
    index = cik_names.prepare_lookup(rows)
    found = cik_names.exact_matches("Celgene Corp.", index)
    assert found == [
        ("CELGENE CORP", 816284),
        ("CELGENE CORPORATION /DE/", 816284),
    ]
    assert cik_names.exact_matches("Partner One, Inc.", index) == [
        ("PARTNER ONE INC", 1111111)
    ]


def test_near_matches_share_the_first_word_and_stop_at_five() -> None:
    rows = cik_names.parse_lookup(LOOKUP.read_text(encoding="utf-8")).rows
    index = cik_names.prepare_lookup(rows)
    near = cik_names.near_matches("Zeta Analytics Inc", index)
    assert len(near) == config.CIK_NEAR_LIMIT
    names = [name for _, name, _ in near]
    assert names == [
        "ZETA MARKETS LTD",
        "ZETA SYSTEMS NV",
        "ZETA LABS CORP",
        "ZETA PARTNERS LP",
        "ZETA HOLDINGS INC",
    ]
    ratios = [ratio for ratio, _, _ in near]
    assert ratios == sorted(ratios, reverse=True)
    assert "ZETA RESEARCH PLC" not in names
    assert "OTHER NAME CO" not in names
