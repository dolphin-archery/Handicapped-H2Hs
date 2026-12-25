"""Tests of the team documents and commands of h2h.bridge (task 86; UISpec.md 5.2, 5.4; AISpec.md 5.11)."""

import base64
import copy
import io
import json

import pypdf
import pytest

from h2h import bridge, stats
from h2h.models import Archer, Bowstyle, Event, RoundSetup, Team
from h2h.rotation import build_schedule
from h2h.single_match import SETS, MatchSettings, Series

NOW = "2026-10-04T15:30:12"
TEAM_FORM = {
    "competitors": "team", "team_size": 2, "n_archers": 3, "total_arrows": 60, "n_pass": 3,
    "setup_mode": "simple", "round": "portsmouth", "shoot_byes": True,
}
TEAM_ROWS = [
    {"name": "Archers A", "members": [
        {"name": "Ann", "bowstyle": "Recurve", "handicap": "30"},
        {"name": "Abe", "bowstyle": "Compound", "handicap": "45"}]},
    {"name": "Bowmen B", "members": [
        {"name": "Bea", "bowstyle": "Recurve", "handicap": "25"},
        {"name": "Bob", "bowstyle": "Barebow", "handicap": "50"}]},
    {"name": "Cadets C", "members": [
        {"name": "Cal", "bowstyle": "Longbow", "handicap": "60"},
        {"name": "Cy", "bowstyle": "Recurve", "handicap": "70"}]},
]
MATCH_FORM = {"competitors": "team", "team_size": 2, "system": "sets", "arrows_per_end": 2, "set_points_to_win": 5,
              "setup_mode": "simple", "round": "portsmouth"}
MATCH_ROWS = TEAM_ROWS[:2]
SCORES = {0: [52, 50, 48, 51, 49, 53, 47, 50, 48, 52], 1: [45, 40, 44, 46, 41, 43, 42, 44, 45, 40],
          2: [30, 28, 32, 31, 29, 33, 27, 30, 28, 31]}


def data(result):
    """The data of a successful envelope."""
    assert result["ok"], result
    return result["data"]


def refused(result, code="validation"):
    """The error of a failed envelope with the given code."""
    assert not result["ok"] and result["error"]["code"] == code, result
    return result["error"]


def team_started(rows=TEAM_ROWS, form=TEAM_FORM):
    """A started 3-team round robin document (Stage 3 confirmed)."""
    doc = data(bridge.new_document("e1", NOW))
    doc = data(bridge.apply_stage1(doc, form))["document"]
    doc = data(bridge.apply_stage2(doc, rows, {}, 4))["document"]
    return data(bridge.start_event(doc))["document"]


def play_pass(doc, pass_index, closest=0):
    """Score every match of the current pass from `SCORES`; returns the new document."""
    for m, match in enumerate(data(bridge.overview(doc))["matches"]):
        view = data(bridge.match(doc, m))
        scores = {str(a["position"]): SCORES[a["position"]][pass_index] for a in view["archers"]}
        result = bridge.record_match(doc, m, scores, closest=closest if len(scores) == 2 else None)
        if not result["ok"]:  # a tie needs the closest team
            result = bridge.record_match(doc, m, scores, closest=view["archers"][0]["position"])
        doc = data(result)["document"]
    return doc


def team_complete():
    """A fully scored 3-team round robin (byes shot, 60 arrows, k = 3: 10 passes)."""
    doc = team_started()
    n = data(bridge.overview(doc))["n_passes"]
    for p in range(n):
        doc = play_pass(doc, p)
        if p < n - 1:
            doc = data(bridge.advance(doc))["document"]
    return doc


# --- team_arrows and options --------------------------------------------------------------------


def test_team_arrows_lists_the_valid_values_and_snaps_the_default():
    """60 arrows: a team of 4 cannot use k = 2 (8 does not divide 60); the default snaps to the nearest valid k."""
    four = data(bridge.team_arrows(60, 4))
    assert four["valid"] == [1, 3, 5, 15] and four["default_wanted"] == 2 and four["default"] == 3
    assert four["passes"] == {"1": 15, "3": 5, "5": 3, "15": 1}
    pair = data(bridge.team_arrows("60", "2"))
    assert pair["valid"] == [1, 2, 3, 5, 6, 10, 15, 30] and pair["default"] == 3 and pair["passes"]["3"] == 10
    assert data(bridge.team_arrows(60, 3))["default"] == 2
    none = data(bridge.team_arrows(7, 2))
    assert none["valid"] == [] and none["default"] is None


@pytest.mark.parametrize(("total", "size", "message"), [
    (60, 1, "Team size must be a whole number from 2 to 6, got 1."),
    (60, 7, "Team size must be a whole number from 2 to 6, got 7."),
    (60, "x", "Team size must be a whole number from 2 to 6, got 'x'."),
    (0, 2, "Total arrows must be a positive whole number"),
    ("abc", 2, "invalid literal for int()"),
])
def test_team_arrows_refuses_bad_input(total, size, message):
    """A team size outside 2 to 6 or a total that is not a positive whole number is a validation error."""
    assert message in refused(bridge.team_arrows(total, size))["message"]


# --- Stage 1 -------------------------------------------------------------------------------------


def test_team_stage_1_stores_the_team_setup_and_reports_the_passes():
    """60 arrows, teams of 2, k = 3: 10 passes per team; the valid k are returned; the document validates."""
    result = data(bridge.apply_stage1(data(bridge.new_document("e1", NOW)), TEAM_FORM))
    assert result["competitors"] == "team" and result["passes_per_archer"] == 10 and result["n_passes"] == 10
    assert result["valid_arrows_per_archer"] == [1, 2, 3, 5, 6, 10, 15, 30]
    doc = result["document"]
    assert doc["schema_version"] == 4 and doc["teams"] == [] and "archers" not in doc
    assert (doc["setup"]["competitors"], doc["setup"]["team_size"], doc["setup"]["n_pass"]) == ("team", 2, 3)
    assert bridge.validate_document(doc) == {"ok": True, "data": doc}
    back = data(bridge.apply_stage1(doc, {**TEAM_FORM, "competitors": "individual", "n_pass": 12}))["document"]
    assert back["archers"] == [] and "teams" not in back and back["setup"]["team_size"] is None


@pytest.mark.parametrize(("changes", "message"), [
    ({"team_size": 1}, "Team size must be a whole number from 2 to 6, got 1."),
    ({"team_size": 7}, "Team size must be a whole number from 2 to 6, got 7."),
    ({"team_size": "two"}, "Team size must be a whole number from 2 to 6, got 'two'."),
    ({"team_size": 4, "n_pass": 2}, "A team pass of 4 x 2 = 8 arrows must evenly divide total arrows (60). "
                                    "Arrows per archer that fit: 1, 3, 5, 15."),
    ({"n_pass": 0}, "Arrows per archer must be a whole number of at least 1, got 0."),
    ({"n_archers": 1}, "Need at least 2 teams, got 1."),
    ({"total_arrows": 7}, "Arrows per archer that fit: none."),
    ({"competitors": "squad"}, "Competitors must be Individuals or Teams, got 'squad'."),
])
def test_team_stage_1_refuses_invalid_input(changes, message):
    """Team size 1 or 7, a k that does not divide the total and the like are refused with clear messages."""
    result = bridge.apply_stage1(data(bridge.new_document("e1", NOW)), {**TEAM_FORM, **changes})
    assert message in refused(result)["message"]


# --- Stage 2 -------------------------------------------------------------------------------------


def stage1():
    """A document at Stage 1 of a 3-team event."""
    return data(bridge.apply_stage1(data(bridge.new_document("e1", NOW)), TEAM_FORM))["document"]


def stage2_rows(mutate):
    """A copy of the team rows after `mutate(rows)`."""
    rows = copy.deepcopy(TEAM_ROWS)
    mutate(rows)
    return rows


def test_team_stage_2_stores_teams_draws_and_validates():
    """The rows become `teams` entries, the draw is a permutation, the document validates and stage2_info says team."""
    doc = data(bridge.apply_stage2(stage1(), TEAM_ROWS, {}, 4))["document"]
    assert [t["name"] for t in doc["teams"]] == ["Archers A", "Bowmen B", "Cadets C"]
    assert doc["teams"][0]["members"][1] == {"name": "Abe", "bowstyle": "Compound", "handicap": 45.0, "target": None}
    assert sorted(doc["assignment"]) == [0, 1, 2] and doc["setup"]["stage"] == 2
    assert bridge.validate_document(doc) == {"ok": True, "data": doc}
    info = data(bridge.stage2_info(doc))
    assert (info["competitors"], info["team_size"], info["n_archers"], info["default_start_weight"]) == ("team", 2, 3, 10)
    pairings = data(bridge.pairings(doc))
    assert pairings["competitors"] == "team" and len(pairings["passes"]) == 10
    names = {n for p in pairings["passes"] for m in p["matches"] for n in (m["a"], m["b"]) if n}
    assert names == {"Archers A", "Bowmen B", "Cadets C"}
    assert pairings["members"][0][0] == {"name": doc["teams"][doc["assignment"][0]]["members"][0]["name"],
                                         "handicap": f"{doc['teams'][doc['assignment'][0]]['members'][0]['handicap']:g}"}
    assert data(bridge.redraw(doc, 9))["document"]["teams"] == doc["teams"]


@pytest.mark.parametrize(("mutate", "row", "member", "field", "message"), [
    (lambda r: r[1].update(name=" "), 1, None, "name", "Team 2: a team name is required."),
    (lambda r: r[0]["members"][1].update(name=""), 0, 1, "name",
     "Team 1, member 2: name, handicap, and bowstyle are all required."),
    (lambda r: r[2]["members"][0].update(bowstyle="Crossbow"), 2, 0, "bowstyle",
     "Team 3, member 1: 'Crossbow' is not a valid bowstyle."),
    (lambda r: r[1]["members"][1].update(handicap="abc"), 1, 1, "handicap", "Team 2, member 2: handicap must be a number."),
    (lambda r: r[1]["members"][0].update(handicap="151"), 1, 0, "handicap",
     "Team 2, member 1: handicap must be between 0 and 150, got 151."),
    (lambda r: r[0].update(members=r[0]["members"][:1]), 0, 1, "name",
     "Team 1, member 2: name, handicap, and bowstyle are all required."),
    (lambda r: r[2].update(name="archers a"), 2, None, "name",
     "Teams 1 and 3 have the same name ('archers a'). Use names that tell the teams apart, e.g. 'Reds A' and 'Reds B'."),
    (lambda r: r[2]["members"][1].update(name=" ANN "), 2, 1, "name",
     "Team 1, member 1 and Team 3, member 2 have the same name ('ANN'). Every archer in the event needs a "
     "different name, e.g. 'Alex W' and 'Alex T'."),
    (lambda r: r[0]["members"][1].update(name="ann"), 0, 1, "name",
     "Team 1, member 1 and Team 1, member 2 have the same name ('ann')."),
])
def test_team_stage_2_errors_name_the_team_member_and_field(mutate, row, member, field, message):
    """Each refusal carries the team (row), the member (None for the team name) and the field, and names the rows."""
    error = refused(bridge.apply_stage2(stage1(), stage2_rows(mutate), {}, 4))
    assert error["message"].startswith(message)
    assert (error["row"], error["member"], error["field"]) == (row, member, field)


def test_team_stage_2_refuses_handicap_updating():
    """Updating is not offered for teams (Assumption 77)."""
    error = refused(bridge.apply_stage2(stage1(), TEAM_ROWS, {"update_handicaps": True, "n_lookback": 2, "start_weight": 2}, 4))
    assert error["message"] == "Handicaps cannot be updated in a team event." and error["field"] == "update_handicaps"


def test_individual_stage_2_errors_have_no_member_key():
    """An individual's row error is exactly as before: row and field only."""
    doc = data(bridge.apply_stage1(data(bridge.new_document("e1", NOW)), {**TEAM_FORM, "competitors": "individual", "n_pass": 12}))["document"]
    error = refused(bridge.apply_stage2(doc, [{"name": ""}], {}, 4))
    assert set(error) == {"code", "message", "row", "field"}


def test_team_advanced_setup_rows_carry_each_members_target():
    """In advanced setup every member has their own target, validated with the Row/Team messages."""
    form = {**TEAM_FORM, "setup_mode": "advanced"}
    doc = data(bridge.apply_stage1(data(bridge.new_document("e1", NOW)), form))["document"]
    target = {"distance": "70m", "face_cm": "122", "face_type": "10_zone"}
    rows = copy.deepcopy(TEAM_ROWS)
    for team in rows:
        for member in team["members"]:
            member.update(target)
    rows[1]["members"][1]["face_cm"] = "999"
    error = refused(bridge.apply_stage2(doc, rows, {}, 4))
    assert error["field"] == "face_cm" and error["message"].startswith("Team 2, member 2:") and error["member"] == 1
    rows[1]["members"][1]["face_cm"] = "122"
    stored = data(bridge.apply_stage2(doc, rows, {}, 4))["document"]
    assert stored["teams"][2]["members"][0]["target"] == {"distance_key": "70m", "face_cm": 122, "face_type": "10_zone"}
    assert bridge.validate_document(stored)["ok"]


# --- the round robin ----------------------------------------------------------------------------------


def test_a_team_round_robin_replays_from_its_document_equal_to_the_model_built_directly():
    """The rebuilt event has the same distributions, maxima and results as an Event built from Team objects."""
    doc = team_complete()
    assert doc["status"] == "complete" and doc["setup"]["n_pass"] == 3
    rebuilt = bridge.rebuild_event(doc)
    teams = [Team(t["name"], [Archer(m["name"], m["handicap"], Bowstyle(m["bowstyle"])) for m in t["members"]])
             for t in doc["teams"]]
    direct = Event([teams[i] for i in doc["assignment"]], 3, RoundSetup("portsmouth"), build_schedule(3, 10))
    assert len(rebuilt.schedule) == len(direct.schedule) == 10
    for i in range(3):
        assert rebuilt.max_score_for(i) == direct.max_score_for(i) == 60
        assert rebuilt.distribution_for(i) == direct.distribution_for(i)
    for p in range(10):
        direct.current_rotation_index = p
        for m, match in enumerate(direct.matches(p)):
            stored = doc["scores"][str(p)][str(m)]
            direct.record_match({int(k): v for k, v in stored["scores"].items()}, stored["closest"])
    assert [(r.rotation_index, r.archer_index, r.score, r.percentile, r.handicap, r.won) for r in rebuilt.results] == [
        (r.rotation_index, r.archer_index, r.score, r.percentile, r.handicap, r.won) for r in direct.results]
    assert all(r.handicap is None for r in rebuilt.results) and rebuilt.is_complete
    assert bridge.validate_document(doc) == {"ok": True, "data": doc}


def test_team_views_say_team_and_have_no_handicap_fields():
    """Overview, match, results and team results report `competitors` and leave out every handicap."""
    doc = team_complete()
    overview = data(bridge.overview(doc))
    assert overview["competitors"] == "team" and overview["n_pass"] == 6
    assert (overview["team_size"], overview["arrows_per_archer"]) == (2, 3)
    view = data(bridge.match(doc, 0))
    assert view["competitors"] == "team"
    assert [set(a) for a in view["archers"]] == [{"position", "name", "max_score", "score", "members"}] * 2
    assert view["archers"][0]["members"][0].keys() == {"name", "handicap"}
    assert all(set(row) == {"archer", "score", "percentile", "winner"} for row in view["rows"])
    results = data(bridge.results(doc))
    assert results["competitors"] == "team" and results["show_start_handicap"] is False
    assert all(set(row) == {"archer_index", "rank", "name", "points", "passes_decided"} for row in results["leaderboard"])
    assert all(set(r) == {"archer", "score", "percentile", "winner"} for p in results["passes"] for g in p["groups"] for r in g)
    sections = data(bridge.archer_results(doc))
    assert sections["competitors"] == "team"
    first = sections["sections"][0]
    assert set(first) == {"archer_index", "name", "members", "total_score", "arrows_shot", "rows", "average"}
    assert first["arrows_shot"] == "60" and len(first["rows"]) == 10
    assert set(first["rows"][0]) == {"pass_number", "opponent", "score", "percentile"}
    assert set(first["average"]) == {"score", "percentile"}
    assert first["members"] == [{"name": m["name"], "handicap": f"{m['handicap']:g}"}
                                for m in doc["teams"][doc["assignment"][0]]["members"]]


def test_a_team_pass_score_is_checked_and_a_tie_asks_which_team():
    """A score above the team maximum is a validation error; a tie needs the closest team, worded for teams."""
    doc = team_started()
    view = data(bridge.match(doc, 0))
    positions = [a["position"] for a in view["archers"]]
    too_high = {str(positions[0]): 61, str(positions[1]): 10}
    assert "between 0 and 60 for a 6-arrow pass" in refused(bridge.record_match(doc, 0, too_high))["message"]
    assert refused(bridge.record_match(doc, 0, {str(positions[0]): "x", str(positions[1]): 5}))["message"].endswith(
        "score must be a number.")
    # Teams with the same members tie on equal scores.
    same = [{"name": n, "members": [{"name": f"{n}1", "bowstyle": "Recurve", "handicap": "30"},
                                    {"name": f"{n}2", "bowstyle": "Recurve", "handicap": "40"}]} for n in ("X", "Y")]
    form = {**TEAM_FORM, "n_archers": 2, "total_arrows": 6}
    tied = data(bridge.apply_stage1(data(bridge.new_document("t", NOW)), form))["document"]
    tied = data(bridge.apply_stage2(tied, same, {}, 1))["document"]
    tied = data(bridge.start_event(tied))["document"]
    tie = bridge.record_match(tied, 0, {"0": 20, "1": 20})
    assert tie["error"]["code"] == "tiebreak_required" and "which team's arrow" in tie["error"]["message"]
    assert "team closest to the middle" in refused(bridge.record_match(tied, 0, {"0": 20, "1": 20}, closest=5))["message"]
    assert data(bridge.record_match(tied, 0, {"0": 20, "1": 20}, closest=1))["competitors"] == "team"


def test_team_exports_say_team_and_list_the_members_in_the_pdf():
    """The leaderboard CSV has Team headers and no handicaps; the PDF lists each team's members."""
    doc = team_complete()
    board = data(bridge.export(doc, "leaderboard_csv", NOW))
    assert board["filename"] == "leaderboard_20261004-153012.csv"
    assert board["content"].splitlines()[0] == "Rank,Team,Members,Points,Passes decided,Exported"
    results = data(bridge.export(doc, "archer_results_csv", NOW))
    assert results["filename"] == "team-results_20261004-153012.csv"
    assert results["content"].splitlines()[0] == "Team,Members,Pass,Opponent,Score,Percentile (%),Exported"
    pdf = data(bridge.export(doc, "results_pdf", NOW))
    text = " ".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(base64.b64decode(pdf["content"]))).pages)
    text = text.replace("\n", " ")
    assert "Members: Ann (handicap 30), Abe (handicap 45)" in text and "3 teams of 2" in text


def test_team_pair_chart_names_the_members_handicaps():
    """The pair chart legend reads 'Name (handicaps H1, H2)'."""
    doc = team_started()
    chart = data(bridge.pair_chart(doc, 0, 1))
    assert chart["archer_a"]["legend"].startswith(doc["teams"][doc["assignment"][0]]["name"] + " (handicaps ")
    assert "Choose two different teams" in refused(bridge.pair_chart(doc, 0, 0))["message"]


# --- documents ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(("mutate", "message"), [
    (lambda d: d["setup"].update(competitors="squad"), "setup.competitors must be 'individual' or 'team'."),
    (lambda d: d["setup"].update(team_size=7), "setup.team_size must be from 2 to 6."),
    (lambda d: d["setup"].update(team_size=1), "setup.team_size must be a whole number of at least 2."),
    (lambda d: d["setup"].update(n_pass=4), "must evenly divide setup.total_arrows"),
    (lambda d: d["setup"].update(update_handicaps=True, setup_mode="advanced", n_lookback=2, start_weight=2),
     "update_handicaps must be false for teams"),
    (lambda d: d["teams"][0].update(members=d["teams"][0]["members"][:1]), "teams[0].members must have 2 entries."),
    (lambda d: d["teams"].pop(), "teams must have 3 entries, got 2."),
    (lambda d: d.update(archers=[]), None),  # an unknown key is dropped, not refused
    (lambda d: d.pop("teams"), "The document is missing teams"),
])
def test_validate_document_checks_team_documents(mutate, message):
    """A malformed team document is refused with a clear message; an extra `archers` key is dropped."""
    doc = team_started()
    mutate(doc)
    result = bridge.validate_document(doc)
    if message is None:
        assert result["ok"] and "archers" not in result["data"]
    else:
        assert result["error"]["message"].startswith("Invalid event document: ") and message in result["error"]["message"]


def test_individual_documents_must_have_no_team_size():
    """`team_size` is null for individuals."""
    doc = data(bridge.new_document("e1", NOW))
    doc["setup"]["team_size"] = 2
    assert "team_size must be null for individuals" in bridge.validate_document(doc)["error"]["message"]


# --- the single match -------------------------------------------------------------------------------------


def team_match_started(form=MATCH_FORM):
    """A started team single match document."""
    doc = data(bridge.new_document("m1", NOW, "single_match"))
    result = data(bridge.apply_match_setup(doc, form))
    assert result["competitors"] == "team"
    doc = result["document"]
    return data(bridge.apply_stage2(doc, MATCH_ROWS, {}, 0))["document"]


def test_a_team_single_match_replays_from_its_document_equal_to_the_model():
    """Team match documents hold `teams`; the rebuilt series equals a series built from Team objects."""
    doc = team_match_started()
    assert doc["setup"]["team_size"] == 2 and "archers" not in doc and len(doc["teams"]) == 2
    for scores in ([30, 20], [30, 20], [20, 30]):
        result = data(bridge.record_end(doc, None, {"0": scores[0], "1": scores[1]}))
        doc = result["document"]
    assert result["competitors"] == "team" and result["rematch"] == {"available": False, "modes": [], "handicaps": None}
    assert bridge.validate_document(doc) == {"ok": True, "data": doc}
    teams = [Team(t["name"], [Archer(m["name"], m["handicap"], Bowstyle(m["bowstyle"])) for m in t["members"]])
             for t in doc["teams"]]
    model = Series(MatchSettings(SETS, 2, set_points_to_win=5), teams, RoundSetup("portsmouth"))
    for scores in ([30, 20], [30, 20], [20, 30]):
        model.current.record_end(scores)
    rebuilt = bridge.rebuild_series(doc)
    assert rebuilt.current.ends == model.current.ends and rebuilt.current.state() == model.current.state()
    assert rebuilt.current.end_percentiles(0) == model.current.end_percentiles(0)
    view = result["match"]
    assert view["competitors"][0].keys() == {"position", "name", "members", "max_end_score", "max_shoot_off_score"}
    assert (view["competitors"][0]["max_end_score"], view["competitors"][0]["max_shoot_off_score"]) == (40, 20)
    assert view["match_handicaps"] is None


def test_a_team_match_goes_to_a_shoot_off_at_four_all_and_rematches_only_with_the_same_handicaps():
    """Four drawn sets (identical teams) give 4-4 and a shoot-off on the team's one-arrow distribution; `updated` is refused."""
    same = [{"name": n, "members": [{"name": f"{n}1", "bowstyle": "Recurve", "handicap": "30"},
                                    {"name": f"{n}2", "bowstyle": "Recurve", "handicap": "40"}]} for n in ("X", "Y")]
    doc = data(bridge.new_document("m1", NOW, "single_match"))
    doc = data(bridge.apply_match_setup(doc, MATCH_FORM))["document"]
    doc = data(bridge.apply_stage2(doc, same, {}, 0))["document"]
    for _ in range(4):
        result = data(bridge.record_end(doc, None, {"0": 30, "1": 30}))
        doc = result["document"]
    view = result["match"]
    assert view["set_points"] == [4, 4] and view["shoot_off_due"]
    tie = bridge.record_shoot_off(doc, {"0": 15, "1": 15}, None)
    assert tie["error"]["code"] == "tiebreak_required"
    assert tie["error"]["message"] == (
        "Percentile and score are tied. Tick which team's arrow was closest to the middle, then save again."
    )
    over = refused(bridge.record_shoot_off(doc, {"0": 21, "1": 15}, 1))["message"]
    assert "from 0 to 20" in over
    result = data(bridge.record_shoot_off(doc, {"0": 15, "1": 15}, 1))
    doc = result["document"]
    assert result["match"]["winner"] == 1 and result["match"]["decided_by"] == "shoot-off" and doc["status"] == "complete"
    assert result["rematch"] == {"available": True, "modes": ["same"], "handicaps": None}
    assert "not available for teams" in refused(bridge.rematch(doc, "updated"))["message"]
    again = data(bridge.rematch(doc, "same"))
    assert len(again["document"]["series"]) == 2 and again["competitors"] == "team"
    series = bridge.rebuild_series(again["document"])
    assert series.current.handicaps == ((30.0, 40.0), (30.0, 40.0))
    members = [(30.0, series.current._targets[0][0]), (40.0, series.current._targets[0][1])]
    assert series.current.distribution(0, 1) == stats.team_score_distribution(members, 1)
    results = data(bridge.series_results(again["document"]))
    assert results["competitors"] == "team" and results["tally"]["text"] == "X 0 - 1 Y"
    assert bridge.validate_document(again["document"])["ok"]


def test_team_match_exports_have_no_handicap_columns():
    """The match CSV drops `Handicap used` and the match handicap rows; the PDF lists the members."""
    doc = team_match_started()
    doc = data(bridge.record_end(doc, None, {"0": 30, "1": 20}))["document"]
    csv_export = data(bridge.export(doc, "match_results_csv", NOW))
    lines = csv_export["content"].splitlines()
    assert lines[0] == "Match,Competitor,Members,Set/End,Score,Percentile (%),Set points/Running total,Exported"
    assert len(lines) == 3 and "andicap" not in csv_export["content"]
    pdf = data(bridge.export(doc, "match_report_pdf", NOW))
    text = " ".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(base64.b64decode(pdf["content"]))).pages)
    assert "Archers A: Ann (handicap 30), Abe (handicap 45)" in text.replace("\n", " ")
    chart = data(bridge.match_chart(doc, 0))
    assert chart["competitor_a"]["legend"] == "Archers A (handicaps 30, 45)"


def test_team_match_setup_and_stage_2_errors():
    """A team match needs a valid size; its rows are teams with the same row/member errors."""
    doc = data(bridge.new_document("m1", NOW, "single_match"))
    assert "Team size must be" in refused(bridge.apply_match_setup(doc, {**MATCH_FORM, "team_size": 9}))["message"]
    doc = data(bridge.apply_match_setup(doc, MATCH_FORM))["document"]
    rows = copy.deepcopy(MATCH_ROWS)
    rows[1]["members"][0]["name"] = "Ann"
    error = refused(bridge.apply_stage2(doc, rows, {}, 0))
    assert (error["row"], error["member"], error["field"]) == (1, 0, "name")
    assert "Team 1, member 1 and Team 2, member 1 have the same name" in error["message"]
    again = data(bridge.apply_match_setup(doc, {**MATCH_FORM, "competitors": "individual", "arrows_per_end": 3}))["document"]
    assert again["archers"] == [] and "teams" not in again and again["setup"]["team_size"] is None


def test_every_team_command_survives_call_as_json():
    """The team documents and results pass json.dumps(allow_nan=False) through `call`."""
    doc = team_complete()
    for command, payload in (("results", {"doc": doc}), ("archer_results", {"doc": doc}), ("overview", {"doc": doc}),
                             ("team_arrows", {"total_arrows": 60, "team_size": 3}), ("pairings", {"doc": doc})):
        result = json.loads(bridge.call(command, json.dumps(payload, allow_nan=False)))
        assert result["ok"], result
