"""Chart data for the interactive distribution graph on match and pair pages.

Builds a JSON-serialisable payload consumed by the client-side Chart.js
rendering in `h2h/static/match_chart.js`: each archer's score-distribution
curve (trimmed to a sensible range, per Specification/feedback.md), plus every
score each of the two archers has shot so far (against any opponent), so the
browser can toggle which passes' markers are shown without a server round-trip.
The x-range always covers every one of those scores. Kept independent of Flask
so it can be tested in isolation.
"""

from __future__ import annotations

import math

from .models import Event
from .single_match import SETS, SingleMatch

# How many standard deviations either side of the mean to display by
# default; trims the "full score range" per Specification/feedback.md.
_DISPLAY_STD_SPAN = 4.0

# Minimum x-axis width to show, so a near-zero-variance distribution (very
# low or very high handicap) doesn't render as a single spike with no
# visible context either side.
_MIN_DISPLAY_WIDTH = 10

# Room left beside the outermost score marker so its line is not on the plot's edge.
_MARKER_MARGIN = 1


def _mean_and_std(distribution: dict[float, float]) -> tuple[float, float]:
    """Mean and standard deviation of a discrete score distribution."""
    mean = sum(score * prob for score, prob in distribution.items())
    variance = sum(prob * (score - mean) ** 2 for score, prob in distribution.items())
    return mean, math.sqrt(variance)


def _display_range(
    dist_a: dict[float, float], dist_b: dict[float, float], max_possible: int
) -> tuple[int, int]:
    """Compute a shared, sensible x-axis range covering both distributions.

    Picks a window of at least `_MIN_DISPLAY_WIDTH` (but never wider than
    `max_possible`) centred on the two distributions' combined mean +/-
    `_DISPLAY_STD_SPAN` standard deviations, then shifts (without shrinking)
    that window to fit inside `[0, max_possible]` -- so a distribution whose
    mean sits right at one edge (e.g. a very low handicap, near-certain top
    scores) still gets a full-width window instead of being clipped there.
    """
    mean_a, std_a = _mean_and_std(dist_a)
    mean_b, std_b = _mean_and_std(dist_b)

    raw_min = min(mean_a - _DISPLAY_STD_SPAN * std_a, mean_b - _DISPLAY_STD_SPAN * std_b)
    raw_max = max(mean_a + _DISPLAY_STD_SPAN * std_a, mean_b + _DISPLAY_STD_SPAN * std_b)

    width = min(max(_MIN_DISPLAY_WIDTH, raw_max - raw_min), max_possible)
    center = (raw_min + raw_max) / 2
    x_min = center - width / 2
    x_max = center + width / 2

    if x_min < 0:
        x_max -= x_min
        x_min = 0.0
    if x_max > max_possible:
        x_min -= x_max - max_possible
        x_max = float(max_possible)
    x_min = max(0.0, x_min)

    return math.floor(x_min), math.ceil(x_max)


def _scored_passes(event: Event, archer: int) -> list[dict[str, int]]:
    """Every pass an archer has scored so far, whoever their opponent was.

    Parameters
    ----------
    event : h2h.models.Event
        The event the archer belongs to.
    archer : int
        The archer's index.

    Returns
    -------
    list[dict[str, int]]
        `{"index": rotation index (0-based), "score": score}` per scored pass,
        oldest first. Includes a bye pass shot alone; a pass sat out is absent.
    """
    results = sorted(
        (r for r in event.results if r.archer_index == archer), key=lambda r: r.rotation_index
    )
    return [{"index": r.rotation_index, "score": r.score} for r in results]


def _shared_passes(event: Event, a: int, b: int) -> list[int]:
    """The scored passes in which two archers were each other's opponents (AISpec.md 5.6).

    Parameters
    ----------
    event : h2h.models.Event
        The event both archers belong to.
    a, b : int
        The two archers' indices.

    Returns
    -------
    list[int]
        Rotation indices (0-based, ascending) of the passes where `a` and `b` shot a match
        against each other and both scores are recorded.
    """
    scored = {(r.rotation_index, r.archer_index) for r in event.results}
    return [
        i
        for i in range(len(event.schedule))
        if any(set(match) == {a, b} for match in event.matches(i))
        and (i, a) in scored
        and (i, b) in scored
    ]


def _legend_label(event: Event, archer: int) -> str:
    """The archer's chart legend text: "Name (handicap H)".

    H is the handicap the plotted curve is built from (AISpec.md section 5.6, Assumption 51):
    the entered handicap as entered (22.5 stays 22.5, 15.0 shows 15) when handicaps are not
    updated, and the handicap for the current pass, to one decimal place, when they are.

    Parameters
    ----------
    event : h2h.models.Event
        The event.
    archer : int
        The archer's index.

    Returns
    -------
    str
        The legend text.
    """
    name = event.archers[archer].name
    if event.is_team_event:  # "Archers A (handicaps 30, 45)": the members' handicaps (AISpec.md 5.11)
        return f"{name} (handicaps {', '.join(f'{h:g}' for h in event.member_handicaps(archer))})"
    if event.update_handicaps:
        return f"{name} (handicap {event.handicap_for(archer):.1f})"
    return f"{name} (handicap {event.archers[archer].handicap:g})"


def build_pair_chart_data(event: Event, a: int, b: int) -> dict:
    """Build the JSON payload for a pair-of-archers' interactive distribution chart.

    Each archer's distribution comes from their own resolved target
    (`Event.distribution_for`). The marked scores are every score each of the
    two archers has shot so far, against any opponent -- not only passes the
    pair shared -- and the x-range is widened (beyond the curves' trimmed range)
    to include all of them, so no marker is ever outside the plot.

    Parameters
    ----------
    event : h2h.models.Event
        The event both archers belong to.
    a, b : int
        The two archers' indices. They need not have met: a match page charts
        the pair before their first scored pass, in which case each archer's
        `passes` is just whatever they shot in earlier passes against others.

    Returns
    -------
    dict
        JSON-serialisable structure: for each archer a `name`, a `legend` label
        ("Name (handicap H)") and `passes` (`{"index", "score"}` per scored pass);
        each archer's (score, probability) curve points over the shared x-range
        (`x_min` to `x_max`, covering the curves' trimmed range and every
        score in either archer's `passes`, with a margin); the y-axis ceiling
        for the vertical markers; `current_pass`, the index of the pass
        being scored, whose scores a match page shows by default; and
        `shared_passes`, the scored passes the pair shot against each other
        (`_shared_passes`), which the results page shows by default (Feedback 8).
    """
    dist_a = event.distribution_for(a)
    dist_b = event.distribution_for(b)
    max_possible = max(event.max_score_for(a), event.max_score_for(b))

    x_min, x_max = _display_range(dist_a, dist_b, max_possible)

    passes_a = _scored_passes(event, a)
    passes_b = _scored_passes(event, b)
    shot = [p["score"] for p in passes_a + passes_b]
    if shot:
        x_min = max(0, min(x_min, min(shot) - _MARKER_MARGIN))
        x_max = min(max_possible, max(x_max, max(shot) + _MARKER_MARGIN))

    def points(dist: dict[float, float]) -> list[dict[str, float]]:
        # One point per whole score across the final range, zero where the distribution has
        # no probability, so the curve (and its hover tooltip) exists at every score a marker
        # can be at, however far from this archer's usual scores.
        return [{"x": score, "y": dist.get(float(score), 0.0)} for score in range(x_min, x_max + 1)]

    y_max = max(max(dist_a.values()), max(dist_b.values())) * 1.15

    return {
        "archer_a": {
            "name": event.archers[a].name,
            "legend": _legend_label(event, a),
            "passes": passes_a,
        },
        "archer_b": {
            "name": event.archers[b].name,
            "legend": _legend_label(event, b),
            "passes": passes_b,
        },
        "distribution_a": points(dist_a),
        "distribution_b": points(dist_b),
        "x_min": x_min,
        "x_max": x_max,
        "y_max": y_max,
        "current_pass": event.current_rotation_index,
        "shared_passes": _shared_passes(event, a, b),
    }


def build_match_chart_data(match: SingleMatch) -> dict:
    """Build the JSON payload for a single match's distribution chart (AISpec.md 5.10, graph view).

    Both competitors' distributions come from their own target at their handicap for this match
    (`SingleMatch.distribution`). Set system: the distribution of one set, with a marker "S1",
    "S2", ... for every set shot so far. Cumulative system: the distribution of the arrows shot
    so far (the first end's before any is entered, the whole match's once every end is entered)
    with one marker "T" at each competitor's running total (none before the first end). As in
    the pair chart, the x-range covers the curves' trimmed range and every marker, with a
    margin, and each curve has a point at every whole score across it.

    Parameters
    ----------
    match : h2h.single_match.SingleMatch
        The match.

    Returns
    -------
    dict
        `system`, `arrows` (arrows in the plotted distributions), for each competitor
        (`competitor_a`, `competitor_b`) a `name`, a `legend` ("Name (handicap H)", H as
        `{:g}`; a team's "Name (handicaps H1, H2)") and `markers` (`{"label", "score"}`), their (score, probability) curve points
        (`distribution_a`, `distribution_b`), and `x_min`, `x_max` and `y_max` as in
        `build_pair_chart_data`.
    """
    settings = match.settings
    if settings.system == SETS:
        n_arrows = settings.arrows_per_end
        markers = [[{"label": f"S{k + 1}", "score": scores[i]} for k, scores in enumerate(match.ends)] for i in (0, 1)]
    else:
        n_arrows = settings.arrows_per_end * max(1, len(match.ends))
        totals = match.running_totals(len(match.ends) - 1) if match.ends else None
        markers = [[{"label": "T", "score": totals[i]}] if totals else [] for i in (0, 1)]
    dist_a = match.distribution(0, n_arrows)
    dist_b = match.distribution(1, n_arrows)
    max_possible = max(match.max_total(0, n_arrows), match.max_total(1, n_arrows))

    x_min, x_max = _display_range(dist_a, dist_b, max_possible)
    shot = [m["score"] for competitor in markers for m in competitor]
    if shot:
        x_min = max(0, min(x_min, min(shot) - _MARKER_MARGIN))
        x_max = min(max_possible, max(x_max, max(shot) + _MARKER_MARGIN))

    def points(dist: dict[float, float]) -> list[dict[str, float]]:
        return [{"x": score, "y": dist.get(float(score), 0.0)} for score in range(x_min, x_max + 1)]

    def competitor(i: int) -> dict:
        name = match.archers[i].name
        if match.is_team:  # "Archers A (handicaps 30, 45)" (AISpec.md 5.11)
            legend = f"{name} (handicaps {', '.join(f'{h:g}' for h in match.handicaps[i])})"
        else:
            legend = f"{name} (handicap {match.handicaps[i]:g})"
        return {"name": name, "legend": legend, "markers": markers[i]}

    return {
        "system": settings.system,
        "arrows": n_arrows,
        "competitor_a": competitor(0),
        "competitor_b": competitor(1),
        "distribution_a": points(dist_a),
        "distribution_b": points(dist_b),
        "x_min": x_min,
        "x_max": x_max,
        "y_max": max(max(dist_a.values()), max(dist_b.values())) * 1.15,
    }
