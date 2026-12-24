"""Tests for the static score-to-handicap calculator (h2h.stats and the h2h.models lookups).

The calculator command and view are tested in tests/test_bridge.py and web/e2e/calculator.spec.ts.
"""

import pytest
from archeryutils import handicaps as hc
from archeryutils import load_rounds

from h2h import stats
from h2h.models import (
    DEFAULT_CALCULATOR_ROUND,
    INDOOR,
    OUTDOOR,
    calculator_round,
    calculator_rounds,
)

_AGB_SCHEME = hc.handicap_scheme("AGB")


def test_handicap_for_round_score_matches_archeryutils_directly():
    """The wrapper must match calling archeryutils directly on the real round."""
    rnd = load_rounds.AGB_indoor.portsmouth
    expected = _AGB_SCHEME.handicap_from_score(500, rnd)
    assert stats.handicap_for_round_score(500, rnd) == expected


def test_handicap_for_round_score_works_for_wa18():
    """The wrapper must also work against the real WA18 round."""
    rnd = load_rounds.WA_indoor.wa18
    expected = _AGB_SCHEME.handicap_from_score(550, rnd)
    assert stats.handicap_for_round_score(550, rnd) == expected


# --- the round lists ------------------------------------------------------------------------


def non_compound(round_set):
    """The codenames of a round set that are not compound variants."""
    return {k for k in round_set if not k.endswith(("_compound", "_compound_triple"))}


def test_indoor_list_is_the_non_compound_agb_and_wa_indoor_rounds():
    """Bray, Stafford, Portsmouth, Worcester, Vegas, WA 18m and 25m (with triples), each once."""
    indoor = calculator_rounds(INDOOR)
    assert set(indoor) == non_compound(load_rounds.AGB_indoor) | non_compound(load_rounds.WA_indoor)
    assert len(indoor) == 16
    names = [r.name for r in indoor.values()]
    assert len(names) == len(set(names))
    for expected in ("Portsmouth", "WA 18m", "WA 25m", "Bray I", "Stafford", "Worcester", "Vegas"):
        assert expected in names


def test_outdoor_list_is_the_non_compound_agb_and_wa_outdoor_rounds():
    """Imperial and metric AGB rounds and the WA rounds, each once."""
    outdoor = calculator_rounds(OUTDOOR)
    expected = (
        non_compound(load_rounds.AGB_outdoor_imperial)
        | non_compound(load_rounds.AGB_outdoor_metric)
        | non_compound(load_rounds.WA_outdoor)
    )
    assert set(outdoor) == expected and len(outdoor) == 76
    for needed in ("york", "hereford", "metric_i", "wa1440_90", "wa720_70", "wa900"):
        assert needed in outdoor


def test_no_compound_variant_is_listed_and_the_lists_do_not_overlap():
    """Compound variants are reached through the checkbox, not the dropdown."""
    both = set(calculator_rounds(INDOOR)) | set(calculator_rounds(OUTDOOR))
    assert not any(k.endswith(("_compound", "_compound_triple")) for k in both)
    assert not set(calculator_rounds(INDOOR)) & set(calculator_rounds(OUTDOOR))


def test_the_lists_exclude_the_other_round_families():
    """No Australian, visually-impaired, field, experimental or miscellaneous round."""
    listed = set(calculator_rounds(INDOOR)) | set(calculator_rounds(OUTDOOR))
    for other in (load_rounds.AA_indoor, load_rounds.AA_outdoor_metric, load_rounds.AGB_VI,
                  load_rounds.WA_VI, load_rounds.WA_field, load_rounds.IFAA_field,
                  load_rounds.WA_experimental, load_rounds.misc):
        assert not listed & set(other)


def test_defaults_are_portsmouth_indoors_and_wa_70m_outdoors():
    """Both defaults are in their lists."""
    assert DEFAULT_CALCULATOR_ROUND == {INDOOR: "portsmouth", OUTDOOR: "wa720_70"}
    assert "portsmouth" in calculator_rounds(INDOOR) and "wa720_70" in calculator_rounds(OUTDOOR)
    assert calculator_rounds(OUTDOOR)["wa720_70"].name == "WA 70m"


def test_calculator_round_returns_the_real_archeryutils_rounds_and_compound_variants():
    """A compound indoor choice maps to the compound variant, plain and triple, where one exists."""
    assert calculator_round(INDOOR, "portsmouth", False) is load_rounds.AGB_indoor.portsmouth
    assert calculator_round(INDOOR, "portsmouth", True) is load_rounds.AGB_indoor.portsmouth_compound
    assert calculator_round(INDOOR, "wa18", True) is load_rounds.WA_indoor.wa18_compound
    assert calculator_round(INDOOR, "wa25", True) is load_rounds.WA_indoor.wa25_compound
    assert calculator_round(INDOOR, "bray_ii", True) is load_rounds.AGB_indoor.bray_ii_compound
    assert calculator_round(INDOOR, "stafford", True) is load_rounds.AGB_indoor.stafford_compound
    assert calculator_round(INDOOR, "vegas", True) is load_rounds.AGB_indoor.vegas_compound
    assert calculator_round(INDOOR, "portsmouth_triple", True) is (
        load_rounds.AGB_indoor.portsmouth_compound_triple
    )
    assert calculator_round(INDOOR, "wa18_triple", True) is load_rounds.WA_indoor.wa18_compound_triple


@pytest.mark.parametrize("codename", ["worcester", "worcester_5_centre", "vegas_300", "vegas_300_triple"])
def test_an_indoor_round_without_a_compound_variant_is_used_as_chosen(codename):
    """No error and no substitution when archeryutils has no compound version."""
    assert calculator_round(INDOOR, codename, True) is calculator_rounds(INDOOR)[codename]


def test_outdoor_rounds_ignore_the_compound_flag():
    """Compound only changes indoor scoring."""
    assert calculator_round(OUTDOOR, "york", True) is load_rounds.AGB_outdoor_imperial.york
    assert calculator_round(OUTDOOR, "wa1440_90", True) is load_rounds.WA_outdoor.wa1440_90


@pytest.mark.parametrize(
    ("kind", "codename"),
    [(INDOOR, "york"), (OUTDOOR, "portsmouth"), (INDOOR, "portsmouth_compound"), (INDOOR, "nonsense"),
     (OUTDOOR, ""), ("sideways", "portsmouth")],
)
def test_a_round_outside_the_chosen_kinds_list_is_rejected(kind, codename):
    """Wrong-kind, unlisted and unknown rounds all raise ValueError."""
    with pytest.raises(ValueError):
        calculator_round(kind, codename, False)
