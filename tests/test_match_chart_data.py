"""Tests of the single match chart payload (task 80)."""

import json

import pytest

from h2h import chart_data
from h2h.models import Archer, Bowstyle, RoundSetup
from h2h.single_match import CUMULATIVE, SETS, MatchSettings, SingleMatch

PORTSMOUTH = RoundSetup("portsmouth")


def make(settings, handicaps=(35.0, 22.5)):
    """A match of two recurve archers on Portsmouth."""
    pair = [Archer("Ann", handicaps[0], Bowstyle.RECURVE), Archer("Ben", handicaps[1], Bowstyle.RECURVE)]
    return SingleMatch(settings, pair, PORTSMOUTH)


def covers(payload, scores):
    """Whether the x-axis covers every score."""
    return payload["x_min"] <= min(scores) and max(scores) <= payload["x_max"]


def test_a_set_match_after_three_sets_has_three_markers_per_competitor_on_three_arrow_curves():
    """Markers are labelled S1 to S3 at the set scores; the curves are the 3-arrow distributions."""
    match = make(MatchSettings(SETS, 3, set_points_to_win=6))
    for scores in ([28, 20], [25, 27], [30, 1]):
        match.record_end(scores)
    payload = chart_data.build_match_chart_data(match)
    assert payload["system"] == "sets" and payload["arrows"] == 3
    assert payload["competitor_a"]["markers"] == [
        {"label": "S1", "score": 28}, {"label": "S2", "score": 25}, {"label": "S3", "score": 30},
    ]
    assert [m["label"] for m in payload["competitor_b"]["markers"]] == ["S1", "S2", "S3"]
    assert payload["competitor_a"]["legend"] == "Ann (handicap 35)"
    assert payload["competitor_b"]["legend"] == "Ben (handicap 22.5)"
    by_x = {p["x"]: p["y"] for p in payload["distribution_a"]}
    assert by_x[28] == pytest.approx(match.distribution(0, 3)[28.0])
    assert sum(by_x.values()) <= 1.0 + 1e-12


def test_cumulative_match_shows_the_arrows_so_far_and_one_total_marker():
    """After 2 of 5 ends: 6-arrow curves and a T marker at each running total; after all 5: 15 arrows."""
    match = make(MatchSettings(CUMULATIVE, 3, n_ends=5))
    empty = chart_data.build_match_chart_data(match)
    assert empty["arrows"] == 3 and empty["competitor_a"]["markers"] == []
    match.record_end([27, 20])
    match.record_end([25, 22])
    payload = chart_data.build_match_chart_data(match)
    assert payload["arrows"] == 6
    assert payload["competitor_a"]["markers"] == [{"label": "T", "score": 52}]
    assert payload["competitor_b"]["markers"] == [{"label": "T", "score": 42}]
    by_x = {p["x"]: p["y"] for p in payload["distribution_b"]}
    assert by_x[42] == pytest.approx(match.distribution(1, 6)[42.0])
    for scores in ([26, 26], [27, 24], [28, 20]):
        match.record_end(scores)
    final = chart_data.build_match_chart_data(match)
    assert final["arrows"] == 15
    assert final["competitor_a"]["markers"] == [{"label": "T", "score": 133}]


def test_the_x_axis_covers_every_marker_even_far_from_the_curves():
    """A very low score is outside the trimmed range of the curves, but the axis widens to include it."""
    match = make(MatchSettings(SETS, 3, set_points_to_win=6), handicaps=(10.0, 10.0))
    match.record_end([30, 0])
    payload = chart_data.build_match_chart_data(match)
    assert covers(payload, [0, 30])
    assert payload["distribution_a"][0]["x"] == payload["x_min"] and payload["distribution_a"][-1]["x"] == payload["x_max"]
    assert payload["x_min"] == 0 and payload["x_max"] <= 30
    cumulative = make(MatchSettings(CUMULATIVE, 3, n_ends=2), handicaps=(10.0, 10.0))
    cumulative.record_end([30, 0])
    assert covers(chart_data.build_match_chart_data(cumulative), [0, 30])


def test_the_payload_is_json_serialisable_without_nan():
    """The bridge sends it with allow_nan=False."""
    match = make(MatchSettings(SETS, 3, set_points_to_win=6))
    match.record_end([28, 20])
    json.dumps(chart_data.build_match_chart_data(match), allow_nan=False)
