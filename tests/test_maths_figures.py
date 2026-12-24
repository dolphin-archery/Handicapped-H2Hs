"""The committed data of the "How it works" figures is what `scripts/maths_figures.py` computes."""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "maths_figures.py"


def _load_script():
    """Import `scripts/maths_figures.py` (it is not a package).

    Returns
    -------
    module
        The script's module.
    """
    spec = importlib.util.spec_from_file_location("maths_figures", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _same(a: object, b: object, path: str = "") -> None:
    """Assert two JSON values are equal, floats to a relative 1e-9 (as the bridge fixtures do).

    Parameters
    ----------
    a, b : object
        Parsed JSON values.
    path : str
        Where in the document the values are, for the failure message.
    """
    if isinstance(a, dict):
        assert isinstance(b, dict) and a.keys() == b.keys(), path
        for key in a:
            _same(a[key], b[key], f"{path}/{key}")
    elif isinstance(a, list):
        assert isinstance(b, list) and len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            _same(x, y, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        assert math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9), f"{path}: {a} != {b}"
    else:
        assert a == b, path


def test_script_reproduces_the_committed_json() -> None:
    """Running the script gives the committed figure data."""
    committed = json.loads((ROOT / "web" / "src" / "maths" / "figures.json").read_text("utf-8"))
    _same(_load_script().build_figures(), committed)


def test_figures_match_the_engine_and_the_worked_example() -> None:
    """The data has the facts the page's text quotes (mathsExplained.md 7.2, 6.3)."""
    data = _load_script().build_figures()
    a, b = data["percentiles"]
    assert (a["handicap"], a["score"], round(a["percentile"], 3)) == (30, 108, 0.189)
    assert (b["handicap"], b["score"], round(b["percentile"], 3)) == (50, 95, 0.626)
    low, high = data["curves"]
    assert round(low["mean"], 2) == 110.85 and round(low["std"], 1) == 2.7
    assert round(high["mean"], 1) == 93.6 and round(high["std"], 1) == 5.3
    for curve in data["curves"]:
        assert math.isclose(sum(p["y"] for p in curve["points"]), 1.0, abs_tol=1e-4)
    for group in data["target"]["groups"]:
        assert len(group["arrows"]) == 36
    assert [g["sigma_r_cm"] for g in data["target"]["groups"]] == [3.316105, 6.598348]


def test_set_figure_matches_the_engine_and_the_page_text() -> None:
    """The single match figure: a set of 3 arrows, the higher score losing on percentile."""
    data = _load_script().build_figures()["set"]
    low, high = data["archers"]
    assert (data["arrows"], data["max_score"]) == (3, 30)
    assert (low["handicap"], low["score"], low["percentile_text"]) == (30, 27, "40.8%")
    assert (high["handicap"], high["score"], high["percentile_text"]) == (50, 25, "77.4%")
    assert (low["mean_text"], high["mean_text"]) == ("27.7", "23.4")
    # The archer with the lower raw score has the higher percentile and wins the set.
    assert (data["winner"], data["winner_decided_by"]) == (1, "percentile")
    for archer in data["archers"]:
        assert math.isclose(sum(p["y"] for p in archer["points"]), 1.0, abs_tol=1e-3)
        assert archer["shaded"][-1]["x"] == archer["score"]


def test_team_figure_matches_the_engine_and_the_page_text() -> None:
    """The teams figure: members of handicap 30 and 50, 3 arrows each, summed into a team total."""
    data = _load_script().build_figures()["teams"]
    a, b = data["members"]
    team = data["team"]
    assert data["arrows"] == 3
    assert (a["handicap"], a["mean_text"], b["handicap"], b["mean_text"]) == (30, "27.7", 50, "23.4")
    assert (team["size"], team["arrows"], team["max_score"]) == (2, 6, 60)
    assert (team["mean_text"], team["std_text"]) == ("51.1", "3.0")
    assert (team["score"], team["percentile_text"]) == (48, "18.8%")
    # The curve is drawn over a window of 4 standard deviations, so it holds all but ~1e-4 of the mass;
    # its mean is the sum of the members' means.
    assert math.isclose(sum(p["y"] for p in team["points"]), 1.0, abs_tol=5e-4)
    mean = sum(p["x"] * p["y"] for p in team["points"])
    assert math.isclose(mean, 27.7 + 23.4, abs_tol=0.1)
    assert all(p["x"] <= team["score"] for p in team["shaded"])
