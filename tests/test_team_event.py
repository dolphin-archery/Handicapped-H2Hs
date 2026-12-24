"""Tests for team round robin events (Feedback 11, AISpec.md 5.11): `Team` and `Event` with teams."""

import pytest

from h2h import stats
from h2h.models import (
    DEFAULT_TEAM_SIZE,
    MAX_TEAM_SIZE,
    MIN_TEAM_SIZE,
    Archer,
    Bowstyle,
    Event,
    Team,
    default_team_arrows,
    nearest_team_arrows,
    team_arrow_options,
)
from h2h.rotation import build_schedule, build_sit_out_schedule

from .helpers import PORTSMOUTH, WA18


def make_team(index, size=2):
    """A team called "Team<index>" of `size` members with staggered handicaps."""
    members = [
        Archer(f"T{index}M{j}", 20 + 10 * index + 5 * j, Bowstyle.RECURVE if j % 2 == 0 else Bowstyle.COMPOUND)
        for j in range(size)
    ]
    return Team(f"Team{index}", members)


def make_team_event(n_teams=3, size=2, k=3, passes=None, target_setup=PORTSMOUTH, sit_out=False):
    """A team Event with `n_teams` teams of `size`, `k` arrows per archer per pass."""
    teams = [make_team(i, size) for i in range(n_teams)]
    passes = passes if passes is not None else (n_teams if n_teams % 2 else n_teams - 1)
    build = build_sit_out_schedule if sit_out else build_schedule
    return Event(teams, k, target_setup, build(n_teams, passes))


# --- valid arrows per archer ----------------------------------------------------------------


def test_team_size_limits_and_defaults():
    """Teams are 2 to 6, default 2; the default arrows per archer is 3 for a pair and 2 otherwise."""
    assert (MIN_TEAM_SIZE, MAX_TEAM_SIZE, DEFAULT_TEAM_SIZE) == (2, 6, 2)
    assert [default_team_arrows(n) for n in range(2, 7)] == [3, 2, 2, 2, 2]


def test_valid_arrows_per_archer_are_those_whose_team_pass_divides_the_total():
    """`team_size * k` must divide the total: 60 arrows, teams of 2 allow k = 1, 2, 3, 5, 6, 10, 15, 30."""
    assert team_arrow_options(60, 2) == [1, 2, 3, 5, 6, 10, 15, 30]
    assert team_arrow_options(60, 3) == [1, 2, 4, 5, 10, 20]
    assert team_arrow_options(60, 4) == [1, 3, 5, 15]  # k = 2 is out: 8 does not divide 60
    assert team_arrow_options(60, 5) == [1, 2, 3, 4, 6, 12]
    assert team_arrow_options(7, 2) == []
    assert team_arrow_options(0, 2) == []


def test_arrows_snap_to_the_nearest_valid_value_the_larger_on_a_tie():
    """A team of 4 with 60 arrows snaps k = 2 to 3 (a tie between 1 and 3 goes to the larger, Task 87)."""
    assert nearest_team_arrows(60, 4, 2) == 3
    assert nearest_team_arrows(60, 4, 4) == 5  # 3 and 5 tie: the larger
    assert nearest_team_arrows(60, 2, 3) == 3
    assert nearest_team_arrows(7, 2, 3) is None


# --- the event -------------------------------------------------------------------------------


def test_a_60_arrow_event_of_pairs_with_three_arrows_has_ten_passes():
    """A team pass is 6 arrows, so a 60-arrow round has 10 passes per team (Assumption 75)."""
    event = make_team_event(n_teams=2, size=2, k=3, passes=60 // (2 * 3))
    assert event.pass_arrows == 6
    assert len(event.schedule) == 10


def test_a_team_pass_is_the_team_distribution_and_the_maximum_is_the_sum():
    """The team's distribution is the convolution of its members' arrows on their own targets."""
    event = make_team_event(n_teams=2, size=3, k=2)
    team = event.archers[0]
    members = [(m.handicap, event.target_for(0)[j]) for j, m in enumerate(team.members)]
    assert event.distribution_for(0) == stats.team_score_distribution(members, 2)
    assert event.max_score_for(0) == stats.team_max_score(members, 2) == 3 * 2 * 10
    assert event.team_size == 3
    assert event.pass_arrows == 6


def test_members_on_different_targets_in_advanced_setup_set_the_maximum():
    """Each member's own target counts: a 5-zone member lowers the team maximum."""
    from h2h.models import METRE, TargetSetup

    five_zone = TargetSetup(distance=18, unit=METRE, face_cm=40, face_type="5_zone")
    team = Team("Mixed", [Archer("A", 30, Bowstyle.RECURVE, WA18), Archer("B", 40, Bowstyle.RECURVE, five_zone)])
    other = make_team(1)
    event = Event([team, Team("Other", [Archer("C", 30, Bowstyle.RECURVE, WA18), Archer("D", 30, Bowstyle.RECURVE, WA18)])], 3, None, build_schedule(2, 1))
    assert event.max_score_for(0) == 3 * 10 + 3 * 9
    assert event.max_score_for(1) == 6 * 10
    assert other.name == "Team1"


def test_a_3_team_event_with_byes_shot_runs_to_completion_with_a_winner_for_every_pair():
    """Three teams, byes shot: every paired pass has exactly one winner, and the event completes."""
    event = make_team_event(n_teams=3, size=2, k=3, passes=3)
    for pass_index in range(3):
        for match in event.matches(event.current_rotation_index):
            players = [p for p in match if p is not None]
            scores = {p: 20 + 3 * p + pass_index for p in players}
            if len(players) == 2:
                results = event.record_match(scores, closest=players[0])
                assert sum(r.won for r in results) == 1
            else:
                (result,) = event.record_match(scores)
                assert result.won is None and result.opponent_index is None
        if pass_index < 2:
            event.advance()
    assert event.is_complete


def test_a_sat_out_event_runs_too():
    """Five teams, byes sat out: the schedule has a catch-up pass and the event completes."""
    event = make_team_event(n_teams=5, size=2, k=2, passes=4, sit_out=True)
    while True:
        for match in event.matches(event.current_rotation_index):
            players = [p for p in match if p is not None]
            event.record_match({p: 10 + p for p in players}, closest=players[0] if len(players) == 2 else None)
        if event.is_complete:
            break
        event.advance()
    assert len(event.completed_passes) == len(event.schedule)


def test_team_pass_results_have_no_handicaps():
    """`PassResult.handicap` is None for a team, paired or on a bye."""
    event = make_team_event(n_teams=3, size=2, k=3, passes=3)
    results = []
    for match in event.matches(0):
        players = [p for p in match if p is not None]
        results += event.record_match({p: 25 for p in players}, closest=players[0] if len(players) == 2 else None)
    assert results and all(r.handicap is None for r in results)


def test_team_scores_are_checked_against_the_team_maximum():
    """A score above the team's maximum (or not whole) is refused and records nothing."""
    event = make_team_event(n_teams=2, size=2, k=3, passes=1)
    maximum = event.max_score_for(0)
    assert maximum == 60
    with pytest.raises(ValueError, match="between 0 and 60 for a 6-arrow pass"):
        event.record_match({0: 61, 1: 10})
    with pytest.raises(ValueError, match="whole number"):
        event.record_match({0: 10.5, 1: 10})
    assert event.results == []
    event.record_match({0: 60, 1: 0})
    assert event.results[0].percentile == pytest.approx(1.0)


def test_the_tie_break_chain_works_for_teams():
    """Equal percentiles and scores need a closest-to-the-middle team, as for archers."""
    event = Event(
        [
            Team("Same A", [Archer("A1", 30, Bowstyle.RECURVE), Archer("A2", 40, Bowstyle.RECURVE)]),
            Team("Same B", [Archer("B1", 30, Bowstyle.RECURVE), Archer("B2", 40, Bowstyle.RECURVE)]),
        ],
        3,
        PORTSMOUTH,
        build_schedule(2, 1),
    )
    with pytest.raises(stats.TieBreakRequired):
        event.record_match({0: 40, 1: 40})
    results = event.record_match({0: 40, 1: 40}, closest=1)
    assert [r.won for r in results] == [False, True]
    assert results[1].decided_by == "closest"


def test_handicap_updating_is_refused_for_teams():
    """Assumption 77: teams cannot update handicaps; a team has no single handicap either."""
    teams = [make_team(0), make_team(1)]
    with pytest.raises(ValueError, match="cannot be updated in a team event"):
        Event(teams, 3, PORTSMOUTH, build_schedule(2, 1), update_handicaps=True, n_lookback=2, start_weight=2)
    event = make_team_event(n_teams=2, passes=1)
    with pytest.raises(ValueError, match="no single handicap"):
        event.handicap_for(0)
    assert event.member_handicaps(0) == [20.0, 25.0]


@pytest.mark.parametrize("size", [1, 7])
def test_team_size_outside_2_to_6_is_refused(size):
    """A team of 1 or 7 is refused."""
    teams = [make_team(0, size), make_team(1, size)]
    with pytest.raises(ValueError, match="Teams need 2 to 6 members"):
        Event(teams, 2, PORTSMOUTH, build_schedule(2, 1))


def test_teams_must_be_the_same_size_and_not_mixed_with_archers():
    """Different team sizes, or archers beside teams, are refused."""
    with pytest.raises(ValueError, match="must all have 2"):
        Event([make_team(0, 2), make_team(1, 3)], 2, PORTSMOUTH, build_schedule(2, 1))
    with pytest.raises(ValueError, match="all archers or all teams"):
        Event([make_team(0), Archer("Solo", 30, Bowstyle.RECURVE)], 2, PORTSMOUTH, build_schedule(2, 1))


def test_individual_events_are_unchanged():
    """An event of archers has team size 1 and `pass_arrows == n_pass`."""
    archers = [Archer("A", 30, Bowstyle.RECURVE), Archer("B", 40, Bowstyle.RECURVE)]
    event = Event(archers, 12, PORTSMOUTH, build_schedule(2, 1))
    assert (event.is_team_event, event.team_size, event.pass_arrows) == (False, 1, 12)
    assert event.handicap_for(0) == 30
    (a, b) = event.record_match({0: 100, 1: 90})
    assert a.handicap is not None
