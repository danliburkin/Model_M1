"""Name normalisation and CIK lookup matching."""

from pathlib import Path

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


def test_parse_lookup_keeps_former_names() -> None:
    rows = cik_names.parse_lookup(LOOKUP.read_text(encoding="utf-8"))
    names = [name for name, cik in rows if cik == 816284]
    assert names == ["CELGENE CORP", "CELGENE CORPORATION /DE/"]
    assert ("APPLE INC", 320193) in rows


def test_exact_match_uses_the_normalised_name() -> None:
    rows = cik_names.parse_lookup(LOOKUP.read_text(encoding="utf-8"))
    found = cik_names.exact_matches("Celgene Corp.", rows)
    assert found == [
        ("CELGENE CORP", 816284),
        ("CELGENE CORPORATION /DE/", 816284),
    ]
    assert cik_names.exact_matches("Partner One, Inc.", rows) == [
        ("PARTNER ONE INC", 1111111)
    ]


def test_near_matches_share_the_first_word_and_stop_at_five() -> None:
    rows = cik_names.parse_lookup(LOOKUP.read_text(encoding="utf-8"))
    near = cik_names.near_matches("Zeta Analytics Inc", rows)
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
