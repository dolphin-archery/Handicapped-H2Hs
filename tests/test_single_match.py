"""Tests of the single match model: settings, a match, rematches and the series (task 78)."""

import pytest

from h2h import stats
from h2h.models import Archer, Bowstyle, RoundSetup
from h2h.single_match import (
    CUMULATIVE,
    SAME,
    SETS,
    UPDATED,
    MatchSettings,
    MatchStateError,
    Series,
    SingleMatch,
)

PORTSMOUTH = RoundSetup("portsmouth")


def archers(handicap_a=35.0, handicap_b=35.0):
    """Two recurve archers."""
    return [Archer("Ann", handicap_a, Bowstyle.RECURVE), Archer("Ben", handicap_b, Bowstyle.RECURVE)]


def set_match(points=6, apa=3, handicaps=None):
    """A set system match on Portsmouth."""
    return SingleMatch(MatchSettings(SETS, apa, set_points_to_win=points), archers(), PORTSMOUTH, handicaps)


def cumulative_match(n_ends=5, apa=3):
    """A cumulative match on Portsmouth."""
    return SingleMatch(MatchSettings(CUMULATIVE, apa, n_ends=n_ends), archers(), PORTSMOUTH)


def test_settings_defaults_are_accepted_and_the_limits_are_one_to_thirty():
    """Whole numbers from 1 to 30 are accepted; 0, 31, a fraction, a bool and a wrong system are refused."""
    assert MatchSettings(SETS, 3, set_points_to_win=6).as_dict() == {
        "system": "sets", "arrows_per_end": 3, "set_points_to_win": 6, "n_ends": None,
    }
    assert MatchSettings(CUMULATIVE, 1, n_ends=30).n_ends == 30
    for bad in (0, 31, 2.5, True, "3", None):
        with pytest.raises(ValueError, match="Arrows per set must be a whole number from 1 to 30"):
            MatchSettings(SETS, bad, set_points_to_win=6)
    with pytest.raises(ValueError, match="Set points to win must be a whole number from 1 to 30, got 0"):
        MatchSettings(SETS, 3, set_points_to_win=0)
    with pytest.raises(ValueError, match="Number of ends must be a whole number from 1 to 30, got 31"):
        MatchSettings(CUMULATIVE, 3, n_ends=31)
    with pytest.raises(ValueError, match="Arrows per end"):
        MatchSettings(CUMULATIVE, 0, n_ends=5)
    with pytest.raises(ValueError, match="Choose a scoring system"):
        MatchSettings("knockout", 3)
    with pytest.raises(ValueError, match="no number of ends"):
        MatchSettings(SETS, 3, set_points_to_win=6, n_ends=5)


def test_exactly_two_competitors_and_valid_handicaps():
    """A third competitor, one competitor, or a handicap outside 0 to 150 is refused."""
    settings = MatchSettings(SETS, 3, set_points_to_win=6)
    three = [*archers(), Archer("Cat", 40.0, Bowstyle.RECURVE)]
    with pytest.raises(ValueError, match="exactly two competitors, got 3"):
        SingleMatch(settings, three, PORTSMOUTH)
    with pytest.raises(ValueError, match="exactly two competitors, got 1"):
        SingleMatch(settings, archers()[:1], PORTSMOUTH)
    with pytest.raises(ValueError, match="between 0 and 150"):
        SingleMatch(settings, archers(), PORTSMOUTH, [10, 151])


def test_scores_above_the_maximum_or_not_whole_are_refused():
    """A set score is 0 to arrows times the maximum per arrow (30 for 3 arrows on a 10-zone face)."""
    match = set_match()
    with pytest.raises(ValueError, match="to 30, got 31\\.$"):
        match.record_end([31.0, 20])
    with pytest.raises(ValueError, match="to 30, got 30.5\\.$"):
        match.record_end([30.5, 20])
    with pytest.raises(ValueError, match="Ann's set score must be a whole number from 0 to 30, got 31"):
        match.record_end([31, 20])
    with pytest.raises(ValueError, match="Ben's set score"):
        match.record_end([20, -1])
    with pytest.raises(ValueError, match="Ben's set score"):
        match.record_end([20, 20.5])
    assert match.ends == []
    assert match.record_end([30, 0]).points == (2, 0)


def test_five_zone_maximum_comes_from_the_archers_own_target():
    """The score limit follows the face: a 5-zone target scores at most 9 per arrow."""
    from h2h.models import TargetSetup

    five_zone = TargetSetup.parse_advanced("20yd", 60, "5_zone")
    ten_zone = TargetSetup.parse_advanced("20yd", 60, "10_zone")
    pair = [Archer("Ann", 35.0, Bowstyle.RECURVE, five_zone), Archer("Ben", 35.0, Bowstyle.RECURVE, ten_zone)]
    match = SingleMatch(MatchSettings(SETS, 3, set_points_to_win=6), pair, None)
    assert (match.max_end_score(0), match.max_end_score(1)) == (27, 30)
    with pytest.raises(ValueError, match="Ann's set score must be a whole number from 0 to 27"):
        match.record_end([28, 20])


def test_correcting_the_latest_set_updates_the_points_and_earlier_sets_are_locked():
    """Latest set: win to loss changes the points; set 1 of 2 cannot be corrected; a skipped index fails."""
    match = set_match()
    assert match.record_end([28, 20]).points == (2, 0)
    assert match.record_end([27, 20]).points == (4, 0)
    assert match.record_end([20, 28], index=1).points == (2, 2)  # the latest, from a win to a loss
    assert match.ends[1] == (20, 28)
    with pytest.raises(MatchStateError, match="Only the latest set can be corrected"):
        match.record_end([20, 20], index=0)
    with pytest.raises(MatchStateError, match="Only the latest set can be corrected"):
        match.record_end([20, 20], index=5)
    with pytest.raises(ValueError, match="must be a whole number"):
        match.record_end([20, 20], index=-1)
    assert match.ends == [(28, 20), (20, 28)]


def test_no_set_can_be_entered_after_the_match_is_decided_but_the_latest_can_be_corrected():
    """6-0 after three sets: a fourth is refused; correcting the last set to a loss reopens the match."""
    match = set_match()
    for _ in range(3):
        match.record_end([28, 20])
    state = match.state()
    assert (state.points, state.winner, state.decided_by) == ((6, 0), 0, "sets")
    with pytest.raises(MatchStateError, match="decided, so no more sets"):
        match.record_end([28, 20])
    state = match.record_end([20, 28], index=2)
    assert (state.points, state.winner) == ((4, 2), None)
    assert match.record_end([20, 28]).points == (4, 4)


def test_sets_level_at_five_five_need_a_shoot_off_and_sets_are_refused_meanwhile():
    """5-5 with 6 to win: shoot-off due, more sets refused, the shoot-off decides, handicap excludes it."""
    match = set_match()
    for scores in ([28, 26], [26, 28], [27, 27], [27, 27], [27, 27]):
        match.record_end(scores)
    state = match.state()
    assert state.points == (5, 5) and state.shoot_off_due and state.winner is None
    with pytest.raises(MatchStateError, match="shoot-off is due"):
        match.record_end([20, 20])
    before = [match.match_handicap(0), match.match_handicap(1)]
    shoot = match.record_shoot_off([10, 9])
    assert (shoot.winner, shoot.decided_by, shoot.closest) == (0, "percentile", None)
    state = match.state()
    assert (state.winner, state.decided_by) == (0, "shoot-off")
    assert [match.match_handicap(0), match.match_handicap(1)] == before
    with pytest.raises(MatchStateError, match="only the shoot-off can be corrected"):
        match.record_end([20, 20], index=4)
    assert match.record_shoot_off([8, 9]).winner == 1  # the shoot-off itself can be corrected


def test_a_tied_shoot_off_needs_closest_and_a_shoot_off_only_when_due():
    """Equal one-arrow scores raise TieBreakRequired until closest is given; none is stored otherwise."""
    match = set_match()
    with pytest.raises(MatchStateError, match="No shoot-off is needed"):
        match.record_shoot_off([9, 9])
    for scores in ([28, 26], [26, 28], [27, 27], [27, 27], [27, 27]):
        match.record_end(scores)
    with pytest.raises(stats.TieBreakRequired):
        match.record_shoot_off([9, 9])
    assert match.shoot_off is None
    with pytest.raises(ValueError, match="closest to the middle must be 0 or 1"):
        match.record_shoot_off([9, 9], closest=2)
    with pytest.raises(ValueError, match="shoot-off score must be a whole number from 0 to 10"):
        match.record_shoot_off([11, 9])
    shoot = match.record_shoot_off([9, 9], closest=1)
    assert (shoot.winner, shoot.decided_by, shoot.closest) == (1, "closest", 1)
    assert match.record_shoot_off([10, 9], closest=1).closest is None  # stored only when it decided


def test_match_handicap_is_the_equivalent_handicap_of_the_total():
    """135 over 15 arrows on Portsmouth gives the equivalent handicap of 135; nothing entered gives None."""
    match = set_match()
    assert match.match_handicap(0) is None
    for scores in ([28, 26], [26, 28], [27, 27], [27, 27], [27, 27]):
        match.record_end(scores)
    expected = stats.equivalent_handicap(135, 15, match._targets[0])
    assert match.match_handicap(0) == pytest.approx(expected) == pytest.approx(match.match_handicap(1))


def test_cumulative_match_is_decided_after_the_last_end_by_total_percentile():
    """No decision before every end is in; then the higher total percentile wins; no more ends."""
    match = cumulative_match(n_ends=2)
    state = match.record_end([27, 20])
    assert state.winner is None and state.points is None and not state.ends_complete
    state = match.record_end([27, 20])
    assert (state.winner, state.decided_by) == (0, "total percentile") and state.ends_complete
    with pytest.raises(MatchStateError, match="decided"):
        match.record_end([27, 20])
    state = match.record_end([20, 27], index=1)  # correcting the last end: equal totals now
    assert match.running_totals(1) == (47, 47) and state.shoot_off_due and state.winner is None


def test_cumulative_equal_totals_need_a_shoot_off():
    """Equal totals on the same target at the same handicap tie on percentile and total."""
    match = cumulative_match(n_ends=2)
    match.record_end([25, 25])
    state = match.record_end([27, 27])
    assert state.shoot_off_due and state.winner is None
    with pytest.raises(MatchStateError, match="shoot-off is due"):
        match.record_end([20, 20])
    match.record_shoot_off([8, 6])
    assert (match.state().winner, match.state().decided_by) == (0, "shoot-off")


def test_cumulative_percentiles_are_of_the_running_total():
    """Each cumulative end shows the percentile of the running total of the arrows shot so far."""
    match = cumulative_match(n_ends=2)
    match.record_end([27, 20])
    match.record_end([25, 22])
    dist = match.distribution(0, 6)
    assert match.end_percentiles(1)[0] == pytest.approx(stats.percentile(dist, 52))
    assert match.end_percentiles(0)[0] == pytest.approx(stats.percentile(match.distribution(0, 3), 27))


def test_rematch_same_and_updated_handicaps():
    """`same` keeps the used handicaps; `updated` uses the match handicap to 1 dp; a total of 0 gives 150."""
    series = Series(MatchSettings(SETS, 3, set_points_to_win=6), archers(35.0, 50.0), PORTSMOUTH)
    first = series.current
    for _ in range(3):
        first.record_end([27, 0])
    assert series.modes == ["start"]
    second = series.rematch(UPDATED)
    expected = round(first.match_handicap(0), 1)
    assert second.handicaps == (expected, 150.0)  # Ben shot 0 in every set
    assert series.modes == ["start", "updated"]
    for _ in range(3):
        second.record_end([20, 28])
    third = series.rematch(SAME)
    assert third.handicaps == second.handicaps
    assert series.matches[0].handicaps == (35.0, 50.0)


def test_updated_handicaps_are_clamped_to_zero_to_one_fifty():
    """A perfect score gives a very low handicap, never below 0."""
    match = set_match()
    for _ in range(3):
        match.record_end([30, 0])
    low = match.updated_handicaps()[0]
    assert 0.0 <= low <= 150.0 and low == round(low, 1)


def test_rematch_needs_a_decided_match_and_a_valid_mode():
    """No rematch while undecided; an unknown mode is a value error."""
    series = Series(MatchSettings(SETS, 3, set_points_to_win=6), archers(), PORTSMOUTH)
    with pytest.raises(ValueError, match="same handicaps or updated"):
        series.rematch("fresh")
    with pytest.raises(MatchStateError, match="not decided yet"):
        series.rematch(SAME)
    assert len(series.matches) == 1


def test_a_three_match_series_reports_the_tally_of_match_wins():
    """Ann, Ben, Ann: tally 2-1; an undecided match counts for nobody."""
    series = Series(MatchSettings(SETS, 3, set_points_to_win=6), archers(), PORTSMOUTH)
    assert series.tally() == (0, 0)
    for winner_scores in ([28, 20], [20, 28], [28, 20]):
        for _ in range(3):
            series.current.record_end(winner_scores)
        if len(series.matches) < 3:
            series.rematch(SAME)
    assert series.tally() == (2, 1)
    assert series.modes == ["start", "same", "same"]
