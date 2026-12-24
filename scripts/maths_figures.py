"""Generate the data for the static figures on the "How it works" page.

The figures (Feedback 9, decision D20) are drawn in the browser by Chart.js and SVG from numbers
computed here through the engine (`h2h.stats`, `h2h.models`), so they stay correct if the engine
changes. The result is committed as `web/src/maths/figures.json`; the browser never computes it.

Run from the repository root after any change to the engine's statistics::

    uv run python scripts/maths_figures.py

Use ``--check`` to fail (exit code 1) if the committed file is out of date.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from h2h import models, outputs, stats  # noqa: E402

OUTPUT = ROOT / "web" / "src" / "maths" / "figures.json"

ROUND = "wa18"
ARROWS_PER_PASS = 12
HANDICAPS = (30, 50)
# The scores shot in the percentile figure: archer A (handicap 30) and archer B (handicap 50).
SCORES = (108, 95)
# The single match figure (Feedback 10): one set of this many arrows, and the two set scores shot.
SET_ARROWS = 3
SET_SCORES = (27, 25)
# The team figure (Feedback 11): a team of two, each member shooting this many arrows, and the team's
# total shot (for example 26 and 22).
TEAM_ARROWS = 3
TEAM_SCORE = 48
# How many standard deviations either side of the mean the curves are drawn.
SPAN = 4.0
SCATTER_ARROWS = 36
DECIMALS = 6


def _round(value: float) -> float:
    """Round a number for the JSON file.

    Parameters
    ----------
    value : float
        The number.

    Returns
    -------
    float
        The number to `DECIMALS` places.
    """
    return round(float(value), DECIMALS)


def _pass_distribution(handicap: float, target) -> dict[float, float]:
    """The pass score distribution of a handicap on a target, from the engine.

    Parameters
    ----------
    handicap : float
        The AGB handicap.
    target : archeryutils.targets.Target
        The target face.

    Returns
    -------
    dict[float, float]
        Pass total to probability (`stats.n_pass_score_distribution`).
    """
    return stats.n_pass_score_distribution(stats.per_arrow_pmf(handicap, target), ARROWS_PER_PASS)


def _mean_std(distribution: dict[float, float]) -> tuple[float, float]:
    """The mean and standard deviation of a score distribution.

    Parameters
    ----------
    distribution : dict[float, float]
        Score to probability.

    Returns
    -------
    tuple[float, float]
        The mean and the standard deviation.
    """
    mean = sum(score * p for score, p in distribution.items())
    variance = sum(p * (score - mean) ** 2 for score, p in distribution.items())
    return mean, math.sqrt(variance)


def _window(distribution: dict[float, float], top: int) -> range:
    """The whole scores to draw a curve over: the mean plus or minus `SPAN` standard deviations.

    Parameters
    ----------
    distribution : dict[float, float]
        Score to probability.
    top : int
        The highest possible pass score.

    Returns
    -------
    range
        Whole scores, clipped to 0 and `top`.
    """
    mean, std = _mean_std(distribution)
    return range(max(0, math.floor(mean - SPAN * std)), min(top, math.ceil(mean + SPAN * std)) + 1)


def _build_set_figure(setup, target) -> dict:
    """The data of the single match figure: one set of `SET_ARROWS` arrows for the two handicaps.

    Parameters
    ----------
    setup : h2h.models.RoundSetup
        The round of the other figures.
    target : archeryutils.targets.Target
        Its target face.

    Returns
    -------
    dict
        `arrows` (per set), `max_score` (of one set), and per archer in `archers`: `handicap`,
        `score` (the set score shot), `percentile`, `percentile_text` (as the app shows the pair),
        `mean_text`, `points` (probability of each set score over the archer's own window) and
        `shaded` (the points up to the score); `winner` (0 or 1) and `winner_decided_by`
        ("percentile" or "score"), from `stats.decide_pass_winner`.
    """
    top = int(max(target.face_spec.values())) * SET_ARROWS
    distributions = [
        stats.n_pass_score_distribution(stats.per_arrow_pmf(h, target), SET_ARROWS) for h in HANDICAPS
    ]
    percentiles = [stats.percentile(d, s) for d, s in zip(distributions, SET_SCORES, strict=True)]
    texts = outputs.percentile_pair_text(*percentiles)
    decision = stats.decide_pass_winner(percentiles[0], SET_SCORES[0], percentiles[1], SET_SCORES[1])
    archers = []
    for h, d, score, pct, text in zip(HANDICAPS, distributions, SET_SCORES, percentiles, texts, strict=True):
        points = [{"x": s, "y": _round(d.get(float(s), 0.0))} for s in _window(d, top)]
        archers.append(
            {
                "handicap": h,
                "score": score,
                "percentile": _round(pct),
                "percentile_text": text,
                "mean_text": f"{_mean_std(d)[0]:.1f}",
                "points": points,
                "shaded": [p for p in points if p["x"] <= score],
            }
        )
    return {
        "arrows": SET_ARROWS,
        "max_score": top,
        "archers": archers,
        "winner": 0 if decision.winner == "a" else 1,
        "winner_decided_by": decision.decided_by,
    }


def _build_team_figure(target) -> dict:
    """The data of the teams figure: two members' distributions and the team's total.

    Parameters
    ----------
    target : archeryutils.targets.Target
        The target face every member shoots.

    Returns
    -------
    dict
        `arrows` (each member shoots), `members` (per member of the `HANDICAPS` pair: `handicap`,
        `mean_text` and `points` of `{x, y}` over a window shared by both) and `team`:
        `size`, `arrows` (the team's whole pass), `max_score`, `mean_text`, `std_text`, `score`
        (the total shot, `TEAM_SCORE`), `percentile`, `percentile_text`, `points` and `shaded` (the
        points up to the score). The team's distribution is `stats.team_score_distribution`.
    """
    top = int(max(target.face_spec.values())) * TEAM_ARROWS
    members = [
        stats.n_pass_score_distribution(stats.per_arrow_pmf(h, target), TEAM_ARROWS) for h in HANDICAPS
    ]
    team = stats.team_score_distribution([(h, target) for h in HANDICAPS], TEAM_ARROWS)
    low = min(_window(d, top).start for d in members)
    high = max(_window(d, top).stop for d in members)
    mean, std = _mean_std(team)
    percentile = stats.percentile(team, TEAM_SCORE)
    points = [{"x": s, "y": _round(team.get(float(s), 0.0))} for s in _window(team, top * len(HANDICAPS))]
    return {
        "arrows": TEAM_ARROWS,
        "members": [
            {
                "handicap": h,
                "mean_text": f"{_mean_std(d)[0]:.1f}",
                "points": [{"x": s, "y": _round(d.get(float(s), 0.0))} for s in range(low, high)],
            }
            for h, d in zip(HANDICAPS, members, strict=True)
        ],
        "team": {
            "size": len(HANDICAPS),
            "arrows": TEAM_ARROWS * len(HANDICAPS),
            "max_score": top * len(HANDICAPS),
            "mean_text": f"{mean:.1f}",
            "std_text": f"{std:.1f}",
            "score": TEAM_SCORE,
            "percentile": _round(percentile),
            "percentile_text": f"{100 * percentile:.1f}%",
            "points": points,
            "shaded": [p for p in points if p["x"] <= TEAM_SCORE],
        },
    }


def build_figures() -> dict:
    """Compute every static figure's data.

    Returns
    -------
    dict
        JSON-serialisable: `round` (name), `arrows_per_pass`, `max_pass_score`, `handicaps`, `curves` (per
        handicap: `mean`, `std` and their one-place text, and `points` of `{x: pass score, y: probability}`, over a window
        shared by both), `centred` (per handicap: points with x as the score minus the mean),
        `percentiles` (per archer: `handicap`, `score`, `percentile`, `percentile_text` (as the
        app shows it), `mean`, `points` over the
        archer's own window and `shaded`, the points up to the score) and `target` (the ring
        diameters in cm, the arrow radius in cm and per handicap the Rayleigh scale `sigma_r_cm`
        and `arrows`, `SCATTER_ARROWS` arrow positions in cm, placed at the distribution's
        quantiles around the face at the golden angle so the picture is exact and repeatable) and
        `set` (the single match figure, see `_build_set_figure`) and `teams` (the teams figure, see
        `_build_team_figure`).
    """
    setup = models.RoundSetup(ROUND)
    target = setup.target
    top = int(max(target.face_spec.values())) * ARROWS_PER_PASS
    distributions = {h: _pass_distribution(h, target) for h in HANDICAPS}

    low = min(_window(d, top).start for d in distributions.values())
    high = max(_window(d, top).stop for d in distributions.values())
    curves = []
    centred = []
    for h, d in distributions.items():
        mean, std = _mean_std(d)
        curves.append(
            {
                "handicap": h,
                "mean": _round(mean),
                "mean_text": f"{mean:.1f}",
                "std": _round(std),
                "std_text": f"{std:.1f}",
                "points": [{"x": s, "y": _round(d.get(float(s), 0.0))} for s in range(low, high)],
            }
        )
        centred.append(
            {
                "handicap": h,
                "points": [
                    {"x": _round(s - mean), "y": _round(d.get(float(s), 0.0))}
                    for s in _window(d, top)
                ],
            }
        )

    percentiles = []
    percentile_texts = outputs.percentile_pair_text(
        *(stats.percentile(distributions[h], s) for h, s in zip(HANDICAPS, SCORES, strict=True))
    )
    for (h, score), text in zip(zip(HANDICAPS, SCORES, strict=True), percentile_texts, strict=True):
        d = distributions[h]
        window = _window(d, top)
        points = [{"x": s, "y": _round(d.get(float(s), 0.0))} for s in window]
        percentiles.append(
            {
                "handicap": h,
                "score": score,
                "percentile": _round(stats.percentile(d, score)),
                "percentile_text": text,
                "mean": _round(_mean_std(d)[0]),
                "mean_text": f"{_mean_std(d)[0]:.1f}",
                "points": points,
                "shaded": [p for p in points if p["x"] <= score],
            }
        )

    golden = math.pi * (3 - math.sqrt(5))
    groups = []
    for h in HANDICAPS:
        sigma_cm = float(stats._AGB_SCHEME.sigma_r(h, target.distance)) * 100
        arrows = []
        for i in range(SCATTER_ARROWS):
            u = (i + 0.5) / SCATTER_ARROWS
            radius = sigma_cm * math.sqrt(-math.log(1 - u))
            arrows.append([_round(radius * math.cos(i * golden)), _round(radius * math.sin(i * golden))])
        groups.append(
            {
                "handicap": h,
                "sigma_r_cm": _round(sigma_cm),
                "sigma_text": f"{sigma_cm:.1f}",
                "arrows": arrows,
            })
    set_figure = _build_set_figure(setup, target)
    team_figure = _build_team_figure(target)
    arrow_d = stats._AGB_SCHEME.arw_d_in if target.indoor else stats._AGB_SCHEME.arw_d_out

    return {
        "round": setup.round.name,
        "arrows_per_pass": ARROWS_PER_PASS,
        "max_pass_score": top,
        "handicaps": list(HANDICAPS),
        "curves": curves,
        "centred": centred,
        "percentiles": percentiles,
        "set": set_figure,
        "teams": team_figure,
        "target": {
            "ring_diameters_cm": [_round(d * 100) for d in sorted(target.face_spec)],
            "arrow_radius_cm": _round(arrow_d * 100 / 2),
            "groups": groups,
        },
    }


def render() -> str:
    """The committed file's text.

    Returns
    -------
    str
        The figure data as indented JSON with a final newline.
    """
    return json.dumps(build_figures(), indent=1) + "\n"


def main() -> int:
    """Write (or with ``--check``, verify) `web/src/maths/figures.json`.

    Returns
    -------
    int
        0 on success, 1 if ``--check`` finds the file out of date.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the file is out of date")
    args = parser.parse_args()
    text = render()
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8").replace("\r\n", "\n") if OUTPUT.exists() else ""
        if current != text:
            print(f"{OUTPUT} is out of date; run: uv run python scripts/maths_figures.py")
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
