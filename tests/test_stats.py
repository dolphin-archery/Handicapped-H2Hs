"""Tests for the h2h.stats statistical engine."""

import math
import random

import pytest
from archeryutils import handicaps as hc
from archeryutils import load_rounds

from h2h import stats

_AGB_SCHEME = hc.handicap_scheme("AGB")
_PORTSMOUTH_TARGET = load_rounds.AGB_indoor.portsmouth.passes[0].target
_WA18_TARGET = load_rounds.WA_indoor.wa18.passes[0].target
_TARGETS = [_PORTSMOUTH_TARGET, _WA18_TARGET]
_HANDICAPS = [0, 10, 25, 50, 80]


@pytest.mark.parametrize("target", _TARGETS)
@pytest.mark.parametrize("handicap", _HANDICAPS)
def test_per_arrow_pmf_sums_to_one(target, handicap):
    """The per-arrow PMF must be a valid probability distribution."""
    pmf = stats.per_arrow_pmf(handicap, target)
    assert math.isclose(sum(pmf.values()), 1.0, abs_tol=1e-9)


@pytest.mark.parametrize("target", _TARGETS)
@pytest.mark.parametrize("handicap", _HANDICAPS)
def test_per_arrow_pmf_matches_archeryutils_mean(target, handicap):
    """The PMF's expectation must match archeryutils's own expected arrow score."""
    pmf = stats.per_arrow_pmf(handicap, target)
    expected = sum(score * prob for score, prob in pmf.items())
    reference = float(_AGB_SCHEME.arrow_score(handicap, target))
    assert math.isclose(expected, reference, abs_tol=1e-6)


@pytest.mark.parametrize("target", _TARGETS)
@pytest.mark.parametrize("handicap", _HANDICAPS)
def test_per_arrow_pmf_nonnegative(target, handicap):
    """No probability in the PMF may be negative."""
    pmf = stats.per_arrow_pmf(handicap, target)
    assert all(p >= 0.0 for p in pmf.values())


@pytest.mark.parametrize("n_pass", [1, 6, 12, 60])
@pytest.mark.parametrize("handicap", _HANDICAPS)
def test_n_pass_distribution_sums_to_one(handicap, n_pass):
    """The n_pass score distribution must be a valid probability distribution."""
    pmf = stats.per_arrow_pmf(handicap, _PORTSMOUTH_TARGET)
    dist = stats.n_pass_score_distribution(pmf, n_pass)
    assert math.isclose(sum(dist.values()), 1.0, abs_tol=1e-6)


@pytest.mark.parametrize("n_pass", [1, 6, 12, 60])
@pytest.mark.parametrize("handicap", _HANDICAPS)
def test_n_pass_distribution_mean_scales_linearly(handicap, n_pass):
    """The n_pass distribution's mean must equal n_pass times the per-arrow mean."""
    pmf = stats.per_arrow_pmf(handicap, _PORTSMOUTH_TARGET)
    dist = stats.n_pass_score_distribution(pmf, n_pass)
    mean_n_pass = sum(score * prob for score, prob in dist.items())
    reference = n_pass * float(_AGB_SCHEME.arrow_score(handicap, _PORTSMOUTH_TARGET))
    assert math.isclose(mean_n_pass, reference, abs_tol=1e-6)


@pytest.mark.parametrize("handicap", _HANDICAPS)
def test_n_pass_distribution_identity_for_single_arrow(handicap):
    """n_pass=1 must reproduce the input per-arrow PMF exactly."""
    pmf = stats.per_arrow_pmf(handicap, _PORTSMOUTH_TARGET)
    dist = stats.n_pass_score_distribution(pmf, 1)
    assert dist == pytest.approx(pmf, abs=1e-12)


def test_n_pass_distribution_rejects_non_positive_n_pass():
    """n_pass must be a positive integer."""
    pmf = stats.per_arrow_pmf(10, _PORTSMOUTH_TARGET)
    with pytest.raises(ValueError):
        stats.n_pass_score_distribution(pmf, 0)


@pytest.fixture
def dist_h25():
    """n_pass=12 score distribution for a handicap-25 archer on Portsmouth."""
    pmf = stats.per_arrow_pmf(25, _PORTSMOUTH_TARGET)
    return stats.n_pass_score_distribution(pmf, 12)


def test_percentile_is_in_unit_interval(dist_h25):
    """Percentiles must always lie in [0, 1]."""
    for score in dist_h25:
        p = stats.percentile(dist_h25, score)
        assert 0.0 <= p <= 1.0


def test_percentile_extremes(dist_h25):
    """The worst achievable score has a near-zero percentile, the best near one."""
    min_score = min(dist_h25)
    max_score = max(dist_h25)
    assert stats.percentile(dist_h25, min_score) == pytest.approx(
        dist_h25[min_score], abs=1e-9
    )
    assert stats.percentile(dist_h25, max_score) == pytest.approx(1.0, abs=1e-9)


def test_decide_pass_winner_picks_higher_percentile():
    """A clearly higher percentile wins regardless of raw score."""
    assert stats.decide_pass_winner(0.9, 100, 0.1, 200) == ("a", "percentile")
    assert stats.decide_pass_winner(0.1, 200, 0.9, 100) == ("b", "percentile")


def test_decide_pass_winner_tie_breaks_on_raw_score():
    """Equal percentiles fall back to comparing raw scores."""
    assert stats.decide_pass_winner(0.5, 110, 0.5, 100) == ("a", "score")
    assert stats.decide_pass_winner(0.5, 100, 0.5, 110) == ("b", "score")


@pytest.mark.parametrize("closest", ["a", "b"])
def test_decide_pass_winner_full_tie_goes_to_the_closest_archer(closest):
    """Equal percentile and score: the archer closest to the middle wins."""
    assert stats.decide_pass_winner(0.5, 100, 0.5, 100, closest=closest) == (closest, "closest")


def test_decide_pass_winner_full_tie_without_a_closest_archer_is_refused_not_guessed():
    """There is no coin flip: the caller must be told the tie needs resolving."""
    with pytest.raises(stats.TieBreakRequired):
        stats.decide_pass_winner(0.5, 100, 0.5, 100)
    assert issubclass(stats.TieBreakRequired, ValueError)


def test_decide_pass_winner_ignores_closest_unless_percentile_and_score_are_tied():
    """A supplied closest archer never overrides the percentile or the score."""
    assert stats.decide_pass_winner(0.9, 100, 0.1, 100, closest="b") == ("a", "percentile")
    assert stats.decide_pass_winner(0.5, 110, 0.5, 100, closest="b") == ("a", "score")


def test_decide_pass_winner_rejects_a_closest_value_that_is_not_a_or_b():
    """closest is 'a', 'b' or None only."""
    with pytest.raises(ValueError):
        stats.decide_pass_winner(0.5, 100, 0.5, 100, closest="c")


def test_decide_pass_winner_is_deterministic_and_takes_no_random_source():
    """The same inputs always give the same output, and no rng parameter exists."""
    results = {stats.decide_pass_winner(0.5, 100, 0.5, 100, closest="a") for _ in range(100)}
    assert results == {("a", "closest")}
    with pytest.raises(TypeError):
        stats.decide_pass_winner(0.5, 100, 0.5, 100, rng=random.Random(0))


@pytest.mark.parametrize(
    ("percentile_a", "percentile_b"),
    [(1.0, 1.0 - 1e-12), (0.5, 0.5 + 1e-12), (0.0, 0.0), (1e-18, 1e-18 * (1 + 1e-12))],
)
def test_percentiles_within_rounding_of_each_other_are_tied(percentile_a, percentile_b):
    """Floating-point noise must not decide a pass: such percentiles fall through to the score."""
    assert stats.decide_pass_winner(percentile_a, 101, percentile_b, 100) == ("a", "score")


@pytest.mark.parametrize(
    ("percentile_a", "percentile_b", "winner"),
    [(0.5, 0.5 + 1e-6, "b"), (1e-18, 1e-20, "a"), (1e-20, 1e-18, "b")],
)
def test_percentiles_that_genuinely_differ_are_not_tied(percentile_a, percentile_b, winner):
    """The tolerance is relative: very small percentiles that differ a lot are not a tie."""
    assert stats.decide_pass_winner(percentile_a, 100, percentile_b, 100) == (winner, "percentile")


# --- Feedback 1: equivalent_handicap -------------------------------------


def test_equivalent_handicap_none_for_zero_score():
    """A score of 0 has an undefined equivalent handicap."""
    assert stats.equivalent_handicap(0, 12, _PORTSMOUTH_TARGET) is None


@pytest.mark.parametrize("handicap", [25, 45, 70])
def test_equivalent_handicap_round_trips_through_expected_score(handicap):
    """Feeding a handicap's own expected n_pass score back in recovers ~that handicap.

    Deliberately avoids very low handicaps: their expected n_pass score
    saturates near the maximum achievable score, where archeryutils treats
    the score<->handicap mapping as a boundary case (many handicaps round to
    the same maximum score) rather than a like-for-like mean estimate, so a
    round-trip comparison there is not meaningful.
    """
    n_pass = 12
    pmf = stats.per_arrow_pmf(handicap, _PORTSMOUTH_TARGET)
    dist = stats.n_pass_score_distribution(pmf, n_pass)
    expected_score = round(sum(s * p for s, p in dist.items()))

    implied = stats.equivalent_handicap(expected_score, n_pass, _PORTSMOUTH_TARGET)

    assert implied == pytest.approx(handicap, abs=2.0)


def test_equivalent_handicap_worse_score_gives_worse_handicap():
    """A lower pass score must imply a numerically larger (worse) AGB handicap."""
    better = stats.equivalent_handicap(110, 12, _PORTSMOUTH_TARGET)
    worse = stats.equivalent_handicap(60, 12, _PORTSMOUTH_TARGET)
    assert worse > better


def _mean_var(dist):
    """Return the mean and variance of a score distribution dict."""
    mean = sum(k * p for k, p in dist.items())
    return mean, sum((k - mean) ** 2 * p for k, p in dist.items())


def test_team_of_one_equals_the_archers_pass_distribution():
    """A one-member team has that archer's own n-pass distribution."""
    expected = stats.n_pass_score_distribution(
        stats.per_arrow_pmf(30, _WA18_TARGET), 6
    )
    got = stats.team_score_distribution([(30, _WA18_TARGET)], 6)
    assert got.keys() == expected.keys()
    for score, prob in expected.items():
        assert math.isclose(got[score], prob, abs_tol=1e-12)


def test_team_mean_and_variance_add_over_members():
    """Mean and variance of the team total are sums over the members."""
    members = [(20, _WA18_TARGET), (45, _PORTSMOUTH_TARGET), (60, _WA18_TARGET)]
    team = stats.team_score_distribution(members, 5)
    assert math.isclose(sum(team.values()), 1.0, abs_tol=1e-9)
    mean, var = _mean_var(team)
    singles = [
        _mean_var(stats.n_pass_score_distribution(stats.per_arrow_pmf(h, t), 5))
        for h, t in members
    ]
    assert math.isclose(mean, sum(m for m, _ in singles), rel_tol=1e-9)
    assert math.isclose(var, sum(v for _, v in singles), rel_tol=1e-9)


def test_team_on_different_targets_is_the_convolution_and_max_adds():
    """Two members on different faces: convolution of their own distributions."""
    compound = load_rounds.WA_indoor.wa18_compound.passes[0].target
    members = [(25, compound), (40, _WA18_TARGET)]
    da = stats.n_pass_score_distribution(stats.per_arrow_pmf(25, compound), 3)
    db = stats.n_pass_score_distribution(stats.per_arrow_pmf(40, _WA18_TARGET), 3)
    expected: dict[float, float] = {}
    for a, pa in da.items():
        for b, pb in db.items():
            expected[a + b] = expected.get(a + b, 0.0) + pa * pb
    got = stats.team_score_distribution(members, 3)
    for score, prob in expected.items():
        assert math.isclose(got.get(score, 0.0), prob, abs_tol=1e-12)
    assert max(got) == max(da) + max(db)
    assert stats.team_max_score(members, 3) == max(da) + max(db)


def test_team_rejects_empty_team_and_bad_n_pass():
    """An empty team or a non-positive arrow count is refused."""
    with pytest.raises(ValueError):
        stats.team_score_distribution([], 3)
    with pytest.raises(ValueError):
        stats.team_score_distribution([(30, _WA18_TARGET)], 0)
