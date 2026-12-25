"""The single match model: settings, one match and a series of rematches (AISpec.md 5.10, 6).

`MatchSettings` says how a match is shot, `SingleMatch` holds the two competitors' entered set
or end scores and an optional shoot-off and derives everything else (percentiles, set points or
running totals, the winner and how it was decided, the match handicaps), and `Series` keeps the
matches of an event: a first match and any rematches. Only inputs are stored; each
rematch's handicaps are derived from the previous match, so replaying the same inputs always
gives the same series. The decision rules themselves are in `h2h.match_play`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from . import match_play, stats
from .models import (
    MAX_HANDICAP,
    MIN_HANDICAP,
    MAX_TEAM_SIZE,
    MIN_TEAM_SIZE,
    Archer,
    RoundSetup,
    TargetSetup,
    Team,
    format_number,
    max_arrow_score,
    resolve_target,
)

SETS = "sets"
CUMULATIVE = "cumulative"
SYSTEMS = (SETS, CUMULATIVE)

# Match length limits and World Archery defaults for individuals (AISpec.md Assumption 74).
MIN_MATCH_LENGTH = 1
MAX_MATCH_LENGTH = 30
DEFAULT_ARROWS_PER_END = 3
DEFAULT_SET_POINTS_TO_WIN = 6
DEFAULT_N_ENDS = 5
# The World Archery team defaults: arrows are per archer (AISpec.md 5.10 and 5.11, Assumption 74).
TEAM_DEFAULT_ARROWS_PER_END = 2
TEAM_DEFAULT_SET_POINTS_TO_WIN = 5
TEAM_DEFAULT_N_ENDS = 4

# How a rematch's handicaps are chosen (`Series.rematch`), and the first match's.
START = "start"
SAME = "same"
UPDATED = "updated"
REMATCH_MODES = (SAME, UPDATED)

SHOOT_OFF_TIE_MESSAGE = (
    "Percentile and score are tied. Tick which competitor's arrow was closest "
    "to the middle, then save again."
)
# AISpec 5.11: team events use team wording throughout.
TEAM_SHOOT_OFF_TIE_MESSAGE = (
    "Percentile and score are tied. Tick which team's arrow was closest "
    "to the middle, then save again."
)


class MatchStateError(ValueError):
    """An action the match's current state does not allow (as opposed to a bad value)."""


class ShootOff(NamedTuple):
    """A recorded shoot-off.

    Attributes
    ----------
    scores : tuple[int, int]
        Each competitor's shoot-off score.
    closest : int | None
        0 or 1: the competitor whose arrow was closest to the middle, kept only when it decided
        the shoot-off.
    winner : int
        0 or 1: the winner.
    decided_by : str
        "percentile", "score" or "closest".
    """

    scores: tuple[int, int]
    closest: int | None
    winner: int
    decided_by: str


class MatchState(NamedTuple):
    """Where a match stands, derived from its entered scores.

    Attributes
    ----------
    points : tuple[int, int] | None
        Set points (set system), else None.
    winner : int | None
        0 or 1 once decided, else None.
    decided_by : str | None
        "sets", "total percentile", "total score" or "shoot-off" once decided.
    shoot_off_due : bool
        Whether a shoot-off must be shot (or has been, and decides the match).
    ends_complete : bool
        Whether no more sets or ends can be entered: the match is won on sets, every cumulative
        end is entered, or a shoot-off is due.
    """

    points: tuple[int, int] | None
    winner: int | None
    decided_by: str | None
    shoot_off_due: bool
    ends_complete: bool


def _length(value: object, label: str) -> int:
    """Check one match length setting.

    Parameters
    ----------
    value : object
        The setting.
    label : str
        What it is, for the message (for example "Arrows per set").

    Returns
    -------
    int
        The value.

    Raises
    ------
    ValueError
        If it is not a whole number from `MIN_MATCH_LENGTH` to `MAX_MATCH_LENGTH`.
    """
    if type(value) is not int or not MIN_MATCH_LENGTH <= value <= MAX_MATCH_LENGTH:
        msg = f"{label} must be a whole number from {MIN_MATCH_LENGTH} to {MAX_MATCH_LENGTH}, got {value!r}."
        raise ValueError(msg)
    return value


class MatchSettings:
    """How a single match is shot (AISpec.md 5.10, Setup).

    Parameters
    ----------
    system : str
        `SETS` or `CUMULATIVE`.
    arrows_per_end : int
        Arrows per set or end (per archer, for teams), 1 to 30.
    set_points_to_win : int | None, default=None
        Set system only: the set points that win the match, 1 to 30.
    n_ends : int | None, default=None
        Cumulative system only: the number of ends, 1 to 30.

    Raises
    ------
    ValueError
        If the system is not one of the two, a length is not a whole number from 1 to 30, or a
        setting of the other system is given.
    """

    def __init__(
        self,
        system: str,
        arrows_per_end: int,
        set_points_to_win: int | None = None,
        n_ends: int | None = None,
    ) -> None:
        if system not in SYSTEMS:
            msg = "Choose a scoring system: the set system or the cumulative system."
            raise ValueError(msg)
        label = "Arrows per set" if system == SETS else "Arrows per end"
        self.system = system
        self.arrows_per_end = _length(arrows_per_end, label)
        if system == SETS:
            if n_ends is not None:
                msg = "The set system has no number of ends."
                raise ValueError(msg)
            self.set_points_to_win = _length(set_points_to_win, "Set points to win")
            self.n_ends = None
        else:
            if set_points_to_win is not None:
                msg = "The cumulative system has no set points to win."
                raise ValueError(msg)
            self.n_ends = _length(n_ends, "Number of ends")
            self.set_points_to_win = None

    def as_dict(self) -> dict:
        """dict: `system`, `arrows_per_end`, `set_points_to_win` and `n_ends` (None if unused)."""
        return {
            "system": self.system,
            "arrows_per_end": self.arrows_per_end,
            "set_points_to_win": self.set_points_to_win,
            "n_ends": self.n_ends,
        }

    @property
    def end_name(self) -> str:
        """str: "Set" or "End", what one entry is called."""
        return "Set" if self.system == SETS else "End"


def _target_for(archer: Archer, target_setup: TargetSetup | RoundSetup | None):
    """The archer's target: their own setup, else the shared one (see `resolve_target`)."""
    setup = archer.target_setup or target_setup
    if setup is None:
        msg = f"Archer {archer.name!r} has no target setup and no shared one was given."
        raise ValueError(msg)
    return resolve_target(setup, archer.bowstyle)


def _entered_handicaps(competitor: Archer | Team) -> float | tuple[float, ...]:
    """The handicap an archer entered, or a team's members' handicaps in member order."""
    if isinstance(competitor, Team):
        return tuple(float(m.handicap) for m in competitor.members)
    return competitor.handicap


class SingleMatch:
    """One match between two competitors (AISpec.md 5.10).

    Competitor 0 and 1 are the two archers in order ("a" and "b" in `h2h.match_play`), or two
    teams (AISpec.md 5.11): then "arrows" below are per team member, a set, end or shoot-off
    score is the team's total, the distributions are `h2h.stats.team_score_distribution` and
    there are no match handicaps (Assumption 77). Each competitor's distributions are built once
    from their handicap for this match and their own target; the handicap is constant within the
    match (Assumption 73).

    Parameters
    ----------
    settings : MatchSettings
        How the match is shot.
    archers : Sequence[h2h.models.Archer] | Sequence[h2h.models.Team]
        Exactly two archers (names, bowstyle, own target setup in advanced setup), or two teams
        of the same size.
    target_setup : h2h.models.TargetSetup | h2h.models.RoundSetup | None
        The shared target (simple setup); may be None only if every archer has their own.
    handicaps : Sequence[float] | Sequence[Sequence[float]] | None, default=None
        The handicaps used for this match, each 0 to 150; defaults to the archers' own. For
        teams, one sequence of member handicaps per team.

    Attributes
    ----------
    ends : list[tuple[int, int]]
        The entered set or end scores, in order, as (competitor 0, competitor 1).
    shoot_off : ShootOff | None
        The recorded shoot-off, if any.

    Raises
    ------
    ValueError
        If there are not exactly two competitors, archers and teams are mixed, teams differ in
        size or are not 2 to 6 members, a handicap is outside 0 to 150, or an archer has no target.
    """

    def __init__(
        self,
        settings: MatchSettings,
        archers: Sequence[Archer],
        target_setup: TargetSetup | RoundSetup | None,
        handicaps: Sequence[float] | None = None,
    ) -> None:
        if len(archers) != 2:
            msg = f"A single match needs exactly two competitors, got {len(archers)}."
            raise ValueError(msg)
        is_team = [isinstance(a, Team) for a in archers]
        if any(is_team) and not all(is_team):
            msg = "A single match is between two archers or two teams, not one of each."
            raise ValueError(msg)
        self.is_team = all(is_team)
        if self.is_team:
            sizes = {len(a.members) for a in archers}
            if len(sizes) != 1 or not MIN_TEAM_SIZE <= sizes.copy().pop() <= MAX_TEAM_SIZE:
                msg = f"Teams must have the same number of members, {MIN_TEAM_SIZE} to {MAX_TEAM_SIZE}."
                raise ValueError(msg)
        used = [_entered_handicaps(a) for a in archers] if handicaps is None else list(handicaps)
        for value in used:
            for single in value if self.is_team else (value,):
                if not MIN_HANDICAP <= single <= MAX_HANDICAP:  # also rejects nan
                    msg = f"Handicap must be between {MIN_HANDICAP} and {MAX_HANDICAP}, got {format_number(single)}."
                    raise ValueError(msg)
        self.settings = settings
        self.archers = list(archers)
        self.handicaps = tuple(tuple(float(h) for h in v) if self.is_team else float(v) for v in used)
        self._targets = [
            [_target_for(m, target_setup) for m in a.members] if self.is_team else _target_for(a, target_setup)
            for a in archers
        ]
        self.ends: list[tuple[int, int]] = []
        self.shoot_off: ShootOff | None = None
        self._pmfs = (
            None
            if self.is_team
            else [stats.per_arrow_pmf(h, t) for h, t in zip(self.handicaps, self._targets, strict=True)]
        )
        self._distributions: dict[tuple[int, int], dict[float, float]] = {}

    # --- distributions and percentiles ---------------------------------------------------

    def _members(self, competitor: int) -> list[tuple[float, object]]:
        """list[tuple[float, Target]]: a team's members as (handicap, target) pairs, for `h2h.stats`."""
        return list(zip(self.handicaps[competitor], self._targets[competitor], strict=True))

    def max_total(self, competitor: int, n_arrows: int) -> int:
        """int: the most a competitor can score with `n_arrows` arrows (per member, for a team)."""
        if self.is_team:
            return int(stats.team_max_score(self._members(competitor), n_arrows))
        return n_arrows * max_arrow_score(self._targets[competitor])

    def max_arrow(self, competitor: int) -> int:
        """int: the most one arrow can score on a competitor's own target (a team: one arrow per member)."""
        return self.max_total(competitor, 1)

    def max_end_score(self, competitor: int) -> int:
        """int: the highest set or end score possible for a competitor."""
        return self.max_total(competitor, self.settings.arrows_per_end)

    def distribution(self, competitor: int, n_arrows: int) -> dict[float, float]:
        """A competitor's distribution of the total of `n_arrows` arrows in this match.

        Parameters
        ----------
        competitor : int
            0 or 1.
        n_arrows : int
            Arrows summed (per team member, for a team): `arrows_per_end` for a set or end,
            `n_ends * arrows_per_end` for a cumulative match total, 1 for a shoot-off.

        Returns
        -------
        dict[float, float]
            Score -> probability (`h2h.stats.n_pass_score_distribution`), cached.
        """
        key = (competitor, n_arrows)
        if key not in self._distributions:
            if self.is_team:
                self._distributions[key] = stats.team_score_distribution(self._members(competitor), n_arrows)
            else:
                self._distributions[key] = stats.n_pass_score_distribution(self._pmfs[competitor], n_arrows)
        return self._distributions[key]

    def running_totals(self, end_index: int) -> tuple[int, int]:
        """tuple[int, int]: each competitor's total over ends 0 to `end_index` inclusive."""
        return (
            sum(e[0] for e in self.ends[: end_index + 1]),
            sum(e[1] for e in self.ends[: end_index + 1]),
        )

    def end_percentiles(self, end_index: int) -> tuple[float, float]:
        """The two percentiles shown for one entered set or end.

        Parameters
        ----------
        end_index : int
            0-based index of an entered set or end.

        Returns
        -------
        tuple[float, float]
            Set system: each competitor's percentile of the set score in their set
            distribution. Cumulative: the percentile of the running total in the distribution
            of the arrows shot so far (information only, Assumption 69).
        """
        apa = self.settings.arrows_per_end
        if self.settings.system == SETS:
            scores = self.ends[end_index]
            n_arrows = apa
        else:
            scores = self.running_totals(end_index)
            n_arrows = apa * (end_index + 1)
        return tuple(stats.percentile(self.distribution(i, n_arrows), scores[i]) for i in (0, 1))

    def shoot_off_percentiles(self, scores: Sequence[float]) -> tuple[float, float]:
        """tuple[float, float]: percentiles of two shoot-off scores in the one-arrow distributions."""
        return tuple(stats.percentile(self.distribution(i, 1), scores[i]) for i in (0, 1))

    # --- state -----------------------------------------------------------------------------

    def set_decisions(self) -> list[match_play.SetDecision]:
        """list[SetDecision]: the decision of every entered set (set system only)."""
        decisions = []
        for k, (score_a, score_b) in enumerate(self.ends):
            percentile_a, percentile_b = self.end_percentiles(k)
            decisions.append(match_play.decide_set(percentile_a, score_a, percentile_b, score_b))
        return decisions

    def state(self) -> MatchState:
        """Derive where the match stands from the entered scores and shoot-off.

        Returns
        -------
        MatchState
            Set points (set system), whether a shoot-off is due, the winner and how it was
            decided, and whether more sets or ends can still be entered.
        """
        settings = self.settings
        points = None
        winner = None
        decided_by = None
        if settings.system == SETS:
            st = match_play.set_match_state(self.set_decisions(), settings.set_points_to_win)
            points = (st.points_a, st.points_b)
            if st.winner is not None:
                winner, decided_by = "ab".index(st.winner), match_play.BY_SETS
            due = st.shoot_off_due
            closed = st.winner is not None or due
        else:
            due = False
            closed = len(self.ends) >= settings.n_ends
            if closed:
                last = len(self.ends) - 1
                pa, pb = self.end_percentiles(last)
                ta, tb = self.running_totals(last)
                decision = match_play.decide_cumulative(pa, ta, pb, tb)
                due = decision.shoot_off_due
                if decision.winner is not None:
                    winner, decided_by = "ab".index(decision.winner), decision.decided_by
        if due and self.shoot_off is not None:
            winner, decided_by = self.shoot_off.winner, match_play.BY_SHOOT_OFF
        return MatchState(points, winner, decided_by, due, closed)

    @property
    def is_decided(self) -> bool:
        """bool: whether the match has a winner."""
        return self.state().winner is not None

    def match_handicap(self, competitor: int) -> float | None:
        """The handicap implied by a competitor's total over all the set or end arrows.

        The shoot-off is excluded (AISpec.md 5.10); it is the "equivalent handicap" of
        `h2h.stats.equivalent_handicap` on the competitor's own target.

        Parameters
        ----------
        competitor : int
            0 or 1.

        Returns
        -------
        float | None
            The implied handicap, or None if nothing has been entered or the total is 0, and
            always None for a team (Assumption 77).
        """
        if self.is_team or not self.ends:
            return None
        total = sum(e[competitor] for e in self.ends)
        n_arrows = len(self.ends) * self.settings.arrows_per_end
        return stats.equivalent_handicap(total, n_arrows, self._targets[competitor])

    def updated_handicaps(self) -> tuple[float, float]:
        """The handicaps an "updated" rematch would use (Assumption 71).

        Returns
        -------
        tuple[float, float]
            Each competitor's match handicap rounded to one decimal place and kept within 0 to
            150; 150 for a total of 0.

        Raises
        ------
        ValueError
            For teams, which have no match handicaps (Assumption 77).
        """
        if self.is_team:
            msg = "Updated handicaps are not available for teams: choose the same handicaps."
            raise ValueError(msg)
        result = []
        for i in (0, 1):
            handicap = self.match_handicap(i)
            result.append(float(MAX_HANDICAP) if handicap is None else min(max(round(handicap, 1), MIN_HANDICAP), MAX_HANDICAP))
        return result[0], result[1]

    # --- entering and correcting scores ----------------------------------------------------

    def _checked_scores(self, scores: Sequence[float], limits: Sequence[int], what: str) -> tuple[int, int]:
        """Validate a pair of scores.

        Parameters
        ----------
        scores : Sequence[float]
            The two scores.
        limits : Sequence[int]
            Each competitor's highest possible score.
        what : str
            "set", "end" or "shoot-off", for the message.

        Returns
        -------
        tuple[int, int]
            The scores as integers.

        Raises
        ------
        ValueError
            If a score is not a whole number from 0 to its limit.
        """
        checked = []
        for i in (0, 1):
            value = scores[i]
            if isinstance(value, bool) or not float(value).is_integer() or not 0 <= value <= limits[i]:
                msg = f"{self.archers[i].name}'s {what} score must be a whole number from 0 to {limits[i]}, got {format_number(value)}."
                raise ValueError(msg)
            checked.append(int(value))
        return checked[0], checked[1]

    def record_end(self, scores: Sequence[float], index: int | None = None) -> MatchState:
        """Enter the next set or end, or correct the latest one.

        Parameters
        ----------
        scores : Sequence[float]
            Each competitor's score, 0 to their `max_end_score`.
        index : int | None, default=None
            The 0-based index of the set or end: the next one (`len(ends)`), or the latest
            entered (to correct it). None means the next one.

        Returns
        -------
        MatchState
            The state after the entry.

        Raises
        ------
        MatchStateError
            If the match is decided or a shoot-off is due or entered (nothing more can be
            added), or `index` is an earlier set or end than the latest.
        ValueError
            If `index` is not a whole number or a score is invalid.
        """
        name = self.settings.end_name.lower()
        count = len(self.ends)
        if index is None:
            index = count
        if type(index) is not int or index < 0:
            msg = f"The {name} number must be a whole number, got {index!r}."
            raise ValueError(msg)
        if self.shoot_off is not None:
            msg = "The shoot-off has been entered, so only the shoot-off can be corrected."
            raise MatchStateError(msg)
        if index == count:
            state = self.state()
            if state.winner is not None:
                msg = f"The match is decided, so no more {name}s can be entered."
                raise MatchStateError(msg)
            if state.ends_complete:
                msg = (
                    f"A shoot-off is due, so enter it instead of another {name}."
                    if state.shoot_off_due
                    else f"All {self.settings.n_ends} ends have been entered."
                )
                raise MatchStateError(msg)
        elif index != count - 1:
            msg = f"Only the latest {name} can be corrected (the {name} entered last is number {count})."
            raise MatchStateError(msg)
        limits = [self.max_end_score(i) for i in (0, 1)]
        checked = self._checked_scores(scores, limits, name)
        if index == count:
            self.ends.append(checked)
        else:
            self.ends[index] = checked
        return self.state()

    def record_shoot_off(self, scores: Sequence[float], closest: int | None = None) -> ShootOff:
        """Enter (or correct) the shoot-off.

        Parameters
        ----------
        scores : Sequence[float]
            Each competitor's one-arrow score, 0 to the most an arrow scores on their target.
        closest : int | None, default=None
            0 or 1: whose arrow was closest to the middle; used, and stored, only when the
            percentiles and scores are both tied.

        Returns
        -------
        ShootOff
            The recorded shoot-off.

        Raises
        ------
        MatchStateError
            If no shoot-off is due.
        h2h.stats.TieBreakRequired
            If percentile and score are both tied and `closest` is None.
        ValueError
            If a score is invalid or `closest` is not None, 0 or 1.
        """
        if not self.state().shoot_off_due:
            msg = "No shoot-off is needed."
            raise MatchStateError(msg)
        if closest not in (None, 0, 1) or isinstance(closest, bool):
            msg = "The competitor closest to the middle must be 0 or 1."
            raise ValueError(msg)
        checked = self._checked_scores(scores, [self.max_arrow(0), self.max_arrow(1)], "shoot-off")
        percentiles = self.shoot_off_percentiles(checked)
        decision = match_play.decide_shoot_off(
            percentiles[0], checked[0], percentiles[1], checked[1], None if closest is None else "ab"[closest]
        )
        self.shoot_off = ShootOff(
            checked,
            closest if decision.decided_by == "closest" else None,
            "ab".index(decision.winner),
            decision.decided_by,
        )
        return self.shoot_off


class Series:
    """A first match and its rematches (AISpec.md 5.10, Rematches and the series).

    Parameters
    ----------
    settings : MatchSettings
        Shared by every match (Assumption 72).
    archers : Sequence[h2h.models.Archer] | Sequence[h2h.models.Team]
        The two competitors (archers or teams), with their starting handicaps.
    target_setup : h2h.models.TargetSetup | h2h.models.RoundSetup | None
        The shared target, or None in advanced setup.

    Attributes
    ----------
    matches : list[SingleMatch]
        Every match, the first with the starting handicaps.
    modes : list[str]
        How each match's handicaps were chosen: `START`, `SAME` or `UPDATED`.
    """

    def __init__(
        self,
        settings: MatchSettings,
        archers: Sequence[Archer],
        target_setup: TargetSetup | RoundSetup | None,
    ) -> None:
        self.settings = settings
        self.archers = list(archers)
        self.target_setup = target_setup
        self.matches = [SingleMatch(settings, archers, target_setup)]
        self.modes = [START]

    @property
    def current(self) -> SingleMatch:
        """SingleMatch: the latest match, the only one that can be corrected."""
        return self.matches[-1]

    def rematch(self, mode: str) -> SingleMatch:
        """Start a rematch once the latest match is decided.

        Parameters
        ----------
        mode : str
            `SAME`: each archer keeps the handicap used in the match just finished.
            `UPDATED`: each archer's handicap is their previous match handicap
            (`SingleMatch.updated_handicaps`); not available for teams.

        Returns
        -------
        SingleMatch
            The new match, now `current`.

        Raises
        ------
        ValueError
            If `mode` is not "same" or "updated", or is "updated" for teams.
        MatchStateError
            If the latest match is not decided.
        """
        if mode not in REMATCH_MODES:
            msg = "Choose the same handicaps or updated handicaps for the rematch."
            raise ValueError(msg)
        if mode == UPDATED and self.current.is_team:
            msg = "Updated handicaps are not available for teams: choose the same handicaps."
            raise ValueError(msg)
        if not self.current.is_decided:
            msg = "The match is not decided yet, so a rematch cannot start."
            raise MatchStateError(msg)
        previous = self.current
        handicaps = previous.handicaps if mode == SAME else previous.updated_handicaps()
        self.matches.append(SingleMatch(self.settings, self.archers, self.target_setup, handicaps))
        self.modes.append(mode)
        return self.current

    def tally(self) -> tuple[int, int]:
        """tuple[int, int]: matches won by each competitor over the decided matches."""
        wins = [m.state().winner for m in self.matches]
        return wins.count(0), wins.count(1)
