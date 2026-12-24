"""Tests of the match-play decision rules (Specification/prd.json task 77)."""

import ast
from pathlib import Path

import pytest

from h2h import match_play, stats
from h2h.match_play import decide_cumulative, decide_set, decide_shoot_off, set_match_state


def sets(*pairs):
    """Decisions for sets given as (percentile_a, score_a, percentile_b, score_b)."""
    return [decide_set(*p) for p in pairs]


A_WINS = (0.8, 27, 0.2, 20)
B_WINS = (0.2, 20, 0.8, 27)
DRAW = (0.5, 25, 0.5, 25)


def test_higher_percentile_wins_two_points_even_when_the_other_score_is_higher():
    """A's percentile is higher, B's raw score is higher: A earns 2 set points."""
    decision = decide_set(0.7, 24, 0.3, 28)
    assert decision == match_play.SetDecision("a", "percentile", 2, 0)


def test_equal_percentiles_go_to_the_higher_score():
    """Equal percentiles with different scores: the higher score wins 2 points."""
    assert decide_set(0.5, 24, 0.5, 26) == match_play.SetDecision("b", "score", 0, 2)
    assert decide_set(0.5, 26, 0.5 * (1 + 1e-12), 24).winner == "a"  # within the tolerance


def test_equal_percentile_and_score_is_a_drawn_set_with_one_point_each():
    """Neither percentile nor score separates them: 1 point each, no closest decision."""
    assert decide_set(*DRAW) == match_play.SetDecision(None, "draw", 1, 1)


def test_six_two_after_four_sets_ends_the_match():
    """Sets 2-0, 2-0, 0-2, 2-0 give 6-2; A has reached 6 and wins."""
    state = set_match_state(sets(A_WINS, A_WINS, B_WINS, A_WINS), 6)
    assert (state.points_a, state.points_b, state.winner, state.shoot_off_due) == (6, 2, "a", False)
    unfinished = set_match_state(sets(A_WINS, A_WINS, B_WINS), 6)
    assert (unfinished.points_a, unfinished.points_b, unfinished.winner) == (4, 2, None)


def test_four_four_then_a_draw_is_five_five_and_a_shoot_off():
    """4-4 then a drawn set gives 5-5: both are at set_points_to_win - 1, so a shoot-off is due."""
    state = set_match_state(sets(A_WINS, A_WINS, B_WINS, B_WINS, DRAW), 6)
    assert (state.points_a, state.points_b) == (5, 5)
    assert state.winner is None and state.shoot_off_due


def test_five_three_then_a_draw_is_six_four_and_a_wins():
    """5-3 then a drawn set gives 6-4: A reaches 6 and wins, no shoot-off.

    Set points are 2 for a win and 1 each for a draw, so the totals always differ by an even number;
    5-3 is reachable (A, B, A, then a drawn set) and every decision here comes from `decide_set`.
    """
    before = set_match_state(sets(A_WINS, B_WINS, A_WINS, DRAW), 6)
    assert (before.points_a, before.points_b, before.winner, before.shoot_off_due) == (5, 3, None, False)
    state = set_match_state(sets(A_WINS, B_WINS, A_WINS, DRAW, DRAW), 6)
    assert (state.points_a, state.points_b) == (6, 4)
    assert state.winner == "a" and not state.shoot_off_due


def test_a_level_score_below_the_shoot_off_threshold_is_not_a_shoot_off():
    """2-2 with 6 to win: more sets are shot."""
    state = set_match_state(sets(A_WINS, B_WINS), 6)
    assert not state.shoot_off_due and state.winner is None


def test_short_matches():
    """One point to win: a won set ends it, a drawn set needs a shoot-off; nothing before any set."""
    assert set_match_state([], 1).shoot_off_due is False
    assert set_match_state(sets(A_WINS), 1).winner == "a"
    assert set_match_state(sets(DRAW), 1).shoot_off_due


def test_cumulative_higher_percentile_wins_even_with_the_lower_total():
    """The higher total percentile wins although that competitor's total is lower."""
    decision = decide_cumulative(0.9, 130, 0.4, 140)
    assert decision == match_play.CumulativeDecision("a", "total percentile", False)


def test_cumulative_equal_percentiles_go_to_the_higher_total():
    """Equal percentiles (within tolerance) and different totals: the higher total wins."""
    decision = decide_cumulative(1.0, 140, 1.0 - 1e-16, 150)
    assert decision == match_play.CumulativeDecision("b", "total score", False)


def test_cumulative_equal_percentiles_and_totals_need_a_shoot_off():
    """Two perfect totals on the same face tie on percentile and total."""
    decision = decide_cumulative(1.0, 150, 1.0, 150)
    assert decision == match_play.CumulativeDecision(None, None, True)


def test_shoot_off_percentile_then_score_then_closest():
    """The shoot-off uses the round robin chain; a full tie with no closest raises."""
    assert decide_shoot_off(0.9, 9, 0.5, 10) == stats.PassDecision("a", "percentile")
    assert decide_shoot_off(0.5, 9, 0.5, 8) == stats.PassDecision("a", "score")
    assert decide_shoot_off(0.5, 9, 0.5, 9, "b") == stats.PassDecision("b", "closest")
    with pytest.raises(stats.TieBreakRequired):
        decide_shoot_off(0.5, 9, 0.5, 9)


def test_module_imports_no_flask_web_or_file_code():
    """match_play imports only the standard library helpers it needs and h2h.stats."""
    tree = ast.parse(Path(match_play.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0] or "." + "".join(a.name for a in node.names))
    assert imported <= {"__future__", "math", "collections", "typing", ".stats"}
