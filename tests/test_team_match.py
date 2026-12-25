"""Tests of the team single match (Feedback 11, AISpec.md 5.10 and 5.11, task 85)."""

import csv
import io
from datetime import datetime

import pypdf
import pytest

from h2h import chart_data, match_outputs, stats
from h2h.models import Archer, Bowstyle, RoundSetup, Team
from h2h.single_match import (
    CUMULATIVE,
    SAME,
    SETS,
    TEAM_DEFAULT_ARROWS_PER_END,
    TEAM_DEFAULT_N_ENDS,
    TEAM_DEFAULT_SET_POINTS_TO_WIN,
    UPDATED,
    MatchSettings,
    MatchStateError,
    Series,
    SingleMatch,
)

PORTSMOUTH = RoundSetup("portsmouth")
NOW = datetime(2026, 10, 4, 15, 30, 12)


def teams(size=2):
    """Two teams of `size` with staggered handicaps."""
    return [
        Team("Reds", [Archer(f"R{j}", 30 + 10 * j, Bowstyle.RECURVE) for j in range(size)]),
        Team("Blues", [Archer(f"B{j}", 30 + 10 * j, Bowstyle.COMPOUND) for j in range(size)]),
    ]


def set_series(points=5, apa=2):
    """A team set system series on Portsmouth."""
    return Series(MatchSettings(SETS, apa, set_points_to_win=points), teams(), PORTSMOUTH)


def test_team_defaults_are_two_arrows_first_to_five_and_four_ends():
    """The World Archery team defaults offered for teams (AISpec.md 5.10)."""
    assert (TEAM_DEFAULT_ARROWS_PER_END, TEAM_DEFAULT_SET_POINTS_TO_WIN, TEAM_DEFAULT_N_ENDS) == (2, 5, 4)


def test_end_distributions_and_maxima_are_the_team_ones():
    """A set is `arrows_per_end` arrows per member; the maximum is the sum over the members."""
    match = set_series().current
    members = [(30.0, match._targets[0][0]), (40.0, match._targets[0][1])]
    assert match.distribution(0, 2) == stats.team_score_distribution(members, 2)
    assert match.max_end_score(0) == 2 * 2 * 10
    assert match.max_arrow(0) == 2 * 10  # a shoot-off: one arrow per member
    assert match.handicaps == ((30.0, 40.0), (30.0, 40.0))


def test_a_four_all_set_match_goes_to_a_team_shoot_off_with_the_one_arrow_per_member_distribution():
    """First to 5 and level at 4-4 after four drawn sets: a shoot-off is due, on the team's one-arrow-per-member distribution."""
    identical = [
        Team("Reds", [Archer("R0", 30, Bowstyle.RECURVE), Archer("R1", 40, Bowstyle.RECURVE)]),
        Team("Blues", [Archer("B0", 30, Bowstyle.RECURVE), Archer("B1", 40, Bowstyle.RECURVE)]),
    ]
    match = Series(MatchSettings(SETS, 2, set_points_to_win=5), identical, PORTSMOUTH).current
    for _ in range(4):
        match.record_end((30, 30))  # identical teams with equal scores draw the set: 1 point each
    state = match.state()
    assert state.points == (4, 4) and state.shoot_off_due and state.winner is None
    with pytest.raises(MatchStateError, match="shoot-off is due"):
        match.record_end((30, 30))
    members = list(zip((30.0, 40.0), match._targets[0], strict=True))
    assert match.distribution(0, 1) == stats.team_score_distribution(members, 1)
    with pytest.raises(stats.TieBreakRequired):
        match.record_shoot_off([15, 15])
    with pytest.raises(ValueError, match="shoot-off score must be a whole number from 0 to 20"):
        match.record_shoot_off([21, 15])
    shoot = match.record_shoot_off([15, 15], closest=1)
    assert (shoot.winner, shoot.decided_by) == (1, "closest")
    assert match.state().winner == 1 and match.state().decided_by == "shoot-off"
    assert match.shoot_off_percentiles([15, 15])[0] == pytest.approx(stats.percentile(match.distribution(0, 1), 15))


def test_a_cumulative_team_match_uses_team_totals():
    """The running totals are compared in the team's distribution of all the arrows shot."""
    match = SingleMatch(MatchSettings(CUMULATIVE, 2, n_ends=2), teams(), PORTSMOUTH)
    match.record_end((30, 20))
    match.record_end((25, 25))
    assert match.running_totals(1) == (55, 45)
    pa, pb = match.end_percentiles(1)
    assert pa == pytest.approx(stats.percentile(match.distribution(0, 4), 55))
    assert match.state().winner == 0 and match.state().decided_by == "total percentile"


def test_team_matches_have_no_match_handicaps_and_updated_rematches_are_refused():
    """`updated` is refused for teams, even before the match is decided; `same` works and keeps the member handicaps."""
    series = set_series(points=1)
    match = series.current
    match.record_end((20, 10))
    assert match.match_handicap(0) is None and match.is_decided
    with pytest.raises(ValueError, match="not available for teams"):
        match.updated_handicaps()
    with pytest.raises(ValueError, match="not available for teams"):
        series.rematch(UPDATED)
    assert len(series.matches) == 1
    series.rematch(SAME)
    assert len(series.matches) == 2 and series.current.handicaps == match.handicaps
    assert series.tally() == (1, 0)


def test_archers_and_teams_cannot_be_mixed_and_teams_must_match_in_size():
    """One of each, or teams of different sizes, are refused."""
    mixed = [teams()[0], Archer("Solo", 30, Bowstyle.RECURVE)]
    with pytest.raises(ValueError, match="not one of each"):
        SingleMatch(MatchSettings(SETS, 2, set_points_to_win=5), mixed, PORTSMOUTH)
    uneven = [teams(2)[0], teams(3)[1]]
    with pytest.raises(ValueError, match="same number of members"):
        SingleMatch(MatchSettings(SETS, 2, set_points_to_win=5), uneven, PORTSMOUTH)


def test_team_match_outputs_have_no_handicaps_and_the_chart_names_the_members():
    """The CSV has no `Handicap used` column or `Match handicap` rows; the PDF lists members; the legend has handicaps."""
    series = set_series(points=1)
    series.current.record_end((20, 10))
    rows = list(csv.reader(io.StringIO(match_outputs.match_results_csv(series, NOW), newline="")))
    assert rows[0] == [
        "Match", "Competitor", "Members", "Set/End", "Score", "Percentile (%)", "Set points/Running total", "Exported",
    ]
    assert len(rows) == 3 and all(len(r) == 8 for r in rows)
    assert rows[1][2] == "R0; R1"
    assert not any("andicap" in cell for row in rows for cell in row)
    text = "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(match_outputs.match_report_pdf(series, NOW))).pages)
    flat = text.replace("\n", " ")
    assert "Reds: R0 (handicap 30), R1 (handicap 40)" in flat and "Match handicap" not in flat
    chart = chart_data.build_match_chart_data(series.current)
    assert chart["competitor_a"]["legend"] == "Reds (handicaps 30, 40)"
    assert chart["x_max"] <= 40  # a set is at most 2 arrows x 2 members x 10
