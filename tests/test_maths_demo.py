"""The `maths_demo` bridge command (UI-34): the How it works page's live demo."""

from __future__ import annotations

import json
import math

import pytest

from h2h import bridge, models, outputs, stats


def _data(**payload) -> dict:
    """Run `maths_demo` and return its data (the call must succeed).

    Parameters
    ----------
    **payload
        The command's keyword arguments.

    Returns
    -------
    dict
        The envelope's data.
    """
    envelope = bridge.maths_demo(**payload)
    assert envelope["ok"], envelope
    return envelope["data"]


BASE = {"round_codename": "wa18", "handicap_a": 30, "handicap_b": 50, "n_arrows": 12}


def test_matches_stats_called_directly() -> None:
    """Distributions, means and percentiles equal the engine's own functions."""
    target = models.RoundSetup("wa18").target
    data = _data(**BASE, score_a=108, score_b=95)
    for key, handicap, score in (("a", 30, 108), ("b", 50, 95)):
        expected = stats.n_pass_score_distribution(stats.per_arrow_pmf(handicap, target), 12)
        archer = data[key]
        assert archer["handicap"] == handicap
        assert archer["percentile"] == stats.percentile(expected, score)
        assert math.isclose(archer["mean"], sum(s * p for s, p in expected.items()))
        for point in archer["distribution"]:
            assert point["y"] == expected.get(float(point["x"]), 0.0)
        assert data["x_min"] <= archer["distribution"][0]["x"]
        assert archer["distribution"][-1]["x"] == data["x_max"]
    texts = outputs.percentile_pair_text(data["a"]["percentile"], data["b"]["percentile"])
    assert (data["a"]["percentile_text"], data["b"]["percentile_text"]) == texts
    assert texts == ("18.9%", "62.6%")
    assert data["winner"] == "b"
    assert data["summary"] == "B wins on percentile."
    assert data["round"] == "WA 18m"
    assert data["max_score"] == 120


def test_without_scores_there_is_no_percentile_or_winner() -> None:
    """The distributions come alone; one score gives only its own percentile."""
    data = _data(**BASE)
    assert data["a"]["percentile"] is None and data["winner"] is None and data["summary"] is None
    one = _data(**BASE, score_a=108)
    assert one["a"]["percentile_text"] == "18.9%"
    assert one["b"]["percentile"] is None and one["winner"] is None
    assert one["x_min"] <= 107 and one["x_max"] >= 109


def test_a_perfect_pair_ties() -> None:
    """Equal percentile and score cannot be decided by the numbers: the summary says so."""
    data = _data(**BASE, score_a=120, score_b=120)
    assert data["winner"] == "tie"
    assert "closest to the middle" in data["summary"]


@pytest.mark.parametrize(
    "change",
    [
        {"round_codename": "no_such_round"},
        {"handicap_a": -1},
        {"handicap_b": 151},
        {"handicap_a": "30"},
        {"handicap_a": True},
        {"handicap_b": float("nan")},
        {"n_arrows": 0},
        {"n_arrows": 61},
        {"n_arrows": 12.5},
        {"score_a": 121},
        {"score_b": -1},
        {"score_a": 100.5},
    ],
)
def test_invalid_input_is_a_validation_error(change: dict) -> None:
    """Bad rounds, handicaps, arrow counts and scores are refused with a message."""
    envelope = bridge.maths_demo(**{**BASE, **change})
    assert envelope["ok"] is False
    assert envelope["error"]["code"] == bridge.VALIDATION
    assert envelope["error"]["message"]


def test_through_the_json_entry_point() -> None:
    """The browser's route: JSON text in, an ok envelope out, with no NaN."""
    reply = json.loads(bridge.call("maths_demo", json.dumps({**BASE, "score_a": 108, "score_b": 95})))
    assert reply["ok"] is True
    assert reply["data"]["winner"] == "b"
