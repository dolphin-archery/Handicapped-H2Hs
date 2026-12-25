"""Decision rules of single match mode (AISpec.md section 5.10), as pure functions.

A single match between two competitors is shot either as **sets** (World Archery's recurve
format) or as **cumulative ends** (the compound format), and a **shoot-off** settles a match
the first two rules leave level. Every comparison is made on percentiles in each competitor's
own distribution (`h2h.stats`), with the relative tolerance of Assumption 33, so competitors
of different handicaps and targets can be compared fairly. Nothing here knows about archers,
targets or events: callers pass percentiles and scores in, and get decisions out.

Deliberately has no dependency on Flask, the web or files.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import NamedTuple

from . import stats

# Set points for a won and a drawn set (World Archery; AISpec.md Assumption 66).
SET_WIN_POINTS = 2
SET_DRAW_POINTS = 1

# Values of `decided_by` for a match (AISpec.md section 6).
BY_SETS = "sets"
BY_TOTAL_PERCENTILE = "total percentile"
BY_TOTAL_SCORE = "total score"
BY_SHOOT_OFF = "shoot-off"


class SetDecision(NamedTuple):
    """The outcome of one set.

    Attributes
    ----------
    winner : str | None
        "a" or "b", or None for a drawn set.
    decided_by : str
        "percentile", "score" or "draw".
    points_a, points_b : int
        The set points each competitor earned (2 and 0, 0 and 2, or 1 and 1).
    """

    winner: str | None
    decided_by: str
    points_a: int
    points_b: int


class SetMatchState(NamedTuple):
    """Where a set-system match stands.

    Attributes
    ----------
    points_a, points_b : int
        The competitors' set points so far.
    winner : str | None
        "a" or "b" once one has reached the points to win (the higher if both have), else None.
    shoot_off_due : bool
        Whether the match is level at (or past) `set_points_to_win - 1` each after at least one
        set, so a shoot-off must decide it.
    """

    points_a: int
    points_b: int
    winner: str | None
    shoot_off_due: bool


class CumulativeDecision(NamedTuple):
    """The outcome of a cumulative match after its last end.

    Attributes
    ----------
    winner : str | None
        "a" or "b", or None when a shoot-off is needed.
    decided_by : str | None
        "total percentile" or "total score", or None when a shoot-off is needed.
    shoot_off_due : bool
        True when both the total percentiles and the totals are equal.
    """

    winner: str | None
    decided_by: str | None
    shoot_off_due: bool


def percentiles_equal(percentile_a: float, percentile_b: float) -> bool:
    """Whether two percentiles count as equal (relative tolerance, Assumption 33).

    Parameters
    ----------
    percentile_a, percentile_b : float
        Percentiles as fractions in [0, 1].

    Returns
    -------
    bool
        True when they differ by a relative amount below `stats.PERCENTILE_REL_TOLERANCE`.
    """
    return math.isclose(percentile_a, percentile_b, rel_tol=stats.PERCENTILE_REL_TOLERANCE, abs_tol=0.0)


def decide_set(percentile_a: float, score_a: float, percentile_b: float, score_b: float) -> SetDecision:
    """Decide one set: higher percentile, then higher score, else a draw (Assumption 66).

    Parameters
    ----------
    percentile_a, percentile_b : float
        Each competitor's percentile of their set score in their own set distribution.
    score_a, score_b : float
        Each competitor's raw set score (used only when the percentiles are equal).

    Returns
    -------
    SetDecision
        The winner (None if drawn), the deciding step and the set points each earned. There is
        no closest-to-the-middle step within a set.
    """
    if not percentiles_equal(percentile_a, percentile_b):
        a_wins = percentile_a > percentile_b
        by = "percentile"
    elif score_a != score_b:
        a_wins = score_a > score_b
        by = "score"
    else:
        return SetDecision(None, "draw", SET_DRAW_POINTS, SET_DRAW_POINTS)
    if a_wins:
        return SetDecision("a", by, SET_WIN_POINTS, 0)
    return SetDecision("b", by, 0, SET_WIN_POINTS)


def set_match_state(decisions: Sequence[SetDecision], set_points_to_win: int) -> SetMatchState:
    """Add up the set points and say whether the match is won or needs a shoot-off.

    Parameters
    ----------
    decisions : Sequence[SetDecision]
        The decided sets so far, in order.
    set_points_to_win : int
        The set points that win the match (default 6 for individuals).

    Returns
    -------
    SetMatchState
        The totals; the winner once someone has `set_points_to_win` (the higher total if both
        have it); and `shoot_off_due` when the totals are equal, at least one set was shot and
        both have at least `set_points_to_win - 1` (for example 5-5 with 6 to win).
    """
    points_a = sum(d.points_a for d in decisions)
    points_b = sum(d.points_b for d in decisions)
    winner = None
    if max(points_a, points_b) >= set_points_to_win and points_a != points_b:
        winner = "a" if points_a > points_b else "b"
    due = bool(decisions) and points_a == points_b and points_a >= set_points_to_win - 1
    return SetMatchState(points_a, points_b, winner, due)


def decide_cumulative(
    percentile_a: float, total_a: float, percentile_b: float, total_b: float
) -> CumulativeDecision:
    """Decide a cumulative match from the competitors' totals (Assumption 68 as amended).

    Parameters
    ----------
    percentile_a, percentile_b : float
        Each competitor's percentile of their match total in their own match-total distribution.
    total_a, total_b : float
        The raw match totals (used only when the percentiles are equal).

    Returns
    -------
    CumulativeDecision
        The higher percentile wins; equal percentiles go to the higher total; equal totals too
        need a shoot-off (`shoot_off_due`).
    """
    if not percentiles_equal(percentile_a, percentile_b):
        return CumulativeDecision("a" if percentile_a > percentile_b else "b", BY_TOTAL_PERCENTILE, False)
    if total_a != total_b:
        return CumulativeDecision("a" if total_a > total_b else "b", BY_TOTAL_SCORE, False)
    return CumulativeDecision(None, None, True)


def decide_shoot_off(
    percentile_a: float,
    score_a: float,
    percentile_b: float,
    score_b: float,
    closest: str | None = None,
) -> stats.PassDecision:
    """Decide a shoot-off: percentile, then score, then closest to the middle (Assumption 67).

    Parameters
    ----------
    percentile_a, percentile_b : float
        Each competitor's percentile in their own one-arrow distribution.
    score_a, score_b : float
        The shoot-off scores.
    closest : str | None, default=None
        "a" or "b": whose arrow was closest to the middle; used only when percentile and score
        are both tied.

    Returns
    -------
    h2h.stats.PassDecision
        The winner ("a" or "b") and the step ("percentile", "score" or "closest").

    Raises
    ------
    h2h.stats.TieBreakRequired
        If percentile and score are both tied and `closest` is None.
    ValueError
        If `closest` is not None, "a" or "b".
    """
    return stats.decide_pass_winner(percentile_a, score_a, percentile_b, score_b, closest)
