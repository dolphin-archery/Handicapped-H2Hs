"""Tests of the single match documents and commands of h2h.bridge (task 81; UISpec.md 5.2, 5.4)."""

import base64
import copy
import io
import json

import pypdf
import pytest

from h2h import bridge, chart_data, stats
from h2h.models import Archer, Bowstyle, RoundSetup
from h2h.single_match import SETS, MatchSettings, Series

NOW = "2026-10-04T15:30:12"
SETS_FORM = {"system": "sets", "arrows_per_end": 3, "set_points_to_win": 6, "setup_mode": "simple", "round": "portsmouth"}
CUMULATIVE_FORM = {"system": "cumulative", "arrows_per_end": 3, "n_ends": 2, "setup_mode": "simple", "round": "portsmouth"}
ROWS = [
    {"name": "Ann", "bowstyle": "Recurve", "handicap": "35"},
    {"name": "Ben", "bowstyle": "Recurve", "handicap": "35"},
]
ADVANCED_ROWS = [
    {"name": "Ann", "bowstyle": "Recurve", "handicap": "40", "distance": "70m", "face_cm": "122", "face_type": "10_zone"},
    {"name": "Ben", "bowstyle": "Compound", "handicap": "25", "distance": "50m", "face_cm": "80", "face_type": "5_zone"},
]
FIVE_FIVE = ([28, 26], [26, 28], [27, 27], [27, 27], [27, 27])  # two decided sets then three drawn: 5-5


def data(result):
    """The data of a successful envelope."""
    assert result["ok"], result
    return result["data"]


def error(result, code):
    """The message of a failed envelope with the given code."""
    assert not result["ok"] and result["error"]["code"] == code, result
    return result["error"]["message"]


def pair(a, b):
    """A score payload."""
    return {"0": a, "1": b}


def started(form=SETS_FORM, rows=ROWS):
    """A single match document at Stage 2 (the first match started)."""
    doc = data(bridge.new_document("e1", NOW, "single_match"))
    doc = data(bridge.apply_match_setup(doc, form))["document"]
    return data(bridge.apply_stage2(doc, rows, {}, 0))["document"]


def play(doc, scores_list):
    """Enter several sets or ends in turn; returns the last result's data."""
    result = None
    for scores in scores_list:
        result = data(bridge.record_end(doc, None, pair(*scores)))
        doc = result["document"]
    return doc, result


def drawn_five_five(doc=None):
    """A document level at 5-5 in the first match, a shoot-off due."""
    return play(doc or started(), FIVE_FIVE)[0]


def model_series(ends_per_match, shoot_offs=(), modes=("same",)):
    """The reference series built directly on the model, mirroring a scripted document."""
    pair_of_archers = [Archer("Ann", 35.0, Bowstyle.RECURVE), Archer("Ben", 35.0, Bowstyle.RECURVE)]
    series = Series(MatchSettings(SETS, 3, set_points_to_win=6), pair_of_archers, RoundSetup("portsmouth"))
    for k, ends in enumerate(ends_per_match):
        if k:
            series.rematch(modes[k - 1])
        for scores in ends:
            series.current.record_end(scores)
        if k < len(shoot_offs) and shoot_offs[k] is not None:
            series.current.record_shoot_off(*shoot_offs[k])
    return series


# --- documents -------------------------------------------------------------------------------


def test_new_document_takes_a_format_and_defaults_to_a_round_robin():
    """Each format gives its own valid fresh document; an unknown one is refused."""
    single = data(bridge.new_document("e1", NOW, "single_match"))
    assert (single["schema_version"], single["format"], single["status"]) == (4, "single_match", "setup")
    assert single["setup"] == {
        "stage": 0, "competitors": "individual", "team_size": None, "setup_mode": "simple",
        "target": {"round": "portsmouth"}, "match": None,
    }
    assert (single["archers"], single["series"]) == ([], [])
    assert bridge.validate_document(single) == {"ok": True, "data": single}
    robin = data(bridge.new_document("e2", NOW, "round_robin"))
    assert robin["format"] == "round_robin" and robin == data(bridge.new_document("e2", NOW))
    assert error(bridge.new_document("e3", NOW, "ladder"), "validation") == "Choose a format: round robin or single match."


def test_options_lists_the_formats_and_the_match_length_defaults():
    """The match form's limits and World Archery defaults come from the engine."""
    options = data(bridge.options())
    assert options["formats"] == ["round_robin", "single_match"]
    assert options["match"] == {
        "systems": ["sets", "cumulative"], "min_length": 1, "max_length": 30,
        "defaults": {"arrows_per_end": 3, "set_points_to_win": 6, "n_ends": 5},
        "team_defaults": {"arrows_per_end": 2, "set_points_to_win": 5, "n_ends": 4},
    }
    assert options["competitors"] == ["individual", "team"]
    assert options["teams"] == {
        "min_size": 2, "max_size": 6, "default_size": 2,
        "default_arrows": {"2": 3, "3": 2, "4": 2, "5": 2, "6": 2},
    }


def test_apply_match_setup_stores_the_match_settings_and_clears_the_later_stages():
    """Stage 1: sets or cumulative, only that system's length is kept; re-submitting is allowed until Stage 2."""
    doc = data(bridge.new_document("e1", NOW, "single_match"))
    sets = data(bridge.apply_match_setup(doc, SETS_FORM))["document"]
    assert sets["setup"]["stage"] == 1 and sets["setup"]["match"] == {
        "system": "sets", "arrows_per_end": 3, "set_points_to_win": 6, "n_ends": None,
    }
    assert doc["setup"]["stage"] == 0  # the input is not mutated
    both = {**CUMULATIVE_FORM, "set_points_to_win": "oops"}  # the other system's field is ignored
    cumulative = data(bridge.apply_match_setup(sets, both))["document"]
    assert cumulative["setup"]["match"] == {
        "system": "cumulative", "arrows_per_end": 3, "set_points_to_win": None, "n_ends": 2,
    }
    advanced = data(bridge.apply_match_setup(doc, {**SETS_FORM, "setup_mode": "advanced", "round": ""}))["document"]
    assert advanced["setup"]["setup_mode"] == "advanced" and advanced["setup"]["target"] == {"round": "portsmouth"}
    assert bridge.validate_document(cumulative)["ok"] and bridge.validate_document(advanced)["ok"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"system": None}, "Choose a scoring system"),
        ({"system": "knockout"}, "Choose a scoring system"),
        ({"arrows_per_end": 0}, "Arrows per set must be a whole number from 1 to 30, got 0."),
        ({"arrows_per_end": 31}, "Arrows per set must be a whole number from 1 to 30, got 31."),
        ({"arrows_per_end": "three"}, "Arrows per set must be a whole number from 1 to 30, got 'three'."),
        ({"arrows_per_end": "2.5"}, "Arrows per set must be a whole number"),
        ({"arrows_per_end": ""}, "Arrows per set must be a whole number"),
        ({"set_points_to_win": 0}, "Set points to win must be a whole number from 1 to 30, got 0."),
        ({"set_points_to_win": None}, "Set points to win must be a whole number"),
        ({"round": ""}, "Choose a round."),
        ({"round": "york"}, "york"),
        ({"setup_mode": "expert"}, "Setup mode must be Simple or Advanced"),
    ],
)
def test_apply_match_setup_validation(change, message):
    """Each bad Stage 1 value is refused with a clear message, naming the setting."""
    doc = data(bridge.new_document("e1", NOW, "single_match"))
    assert message in error(bridge.apply_match_setup(doc, {**SETS_FORM, **change}), "validation")


def test_apply_match_setup_cumulative_labels_and_limits():
    """Cumulative says "Arrows per end" and "Number of ends"."""
    doc = data(bridge.new_document("e1", NOW, "single_match"))
    assert "Arrows per end must be" in error(bridge.apply_match_setup(doc, {**CUMULATIVE_FORM, "arrows_per_end": 99}), "validation")
    assert "Number of ends must be a whole number from 1 to 30, got 31." in error(
        bridge.apply_match_setup(doc, {**CUMULATIVE_FORM, "n_ends": 31}), "validation"
    )


def test_apply_stage2_starts_the_first_match_for_two_competitors():
    """Stage 2 of a single match takes two rows, draws nothing, and the match is running."""
    doc = started()
    assert doc["status"] == "running" and doc["setup"]["stage"] == 2
    assert doc["series"] == [{"handicap_mode": "start", "ends": [], "shoot_off": None}]
    assert [a["name"] for a in doc["archers"]] == ["Ann", "Ben"]
    assert bridge.validate_document(doc) == {"ok": True, "data": doc}
    extra = started(rows=[*ROWS, {"name": "Cat", "bowstyle": "Recurve", "handicap": "40"}])
    assert len(extra["archers"]) == 2  # extra rows are ignored
    advanced = data(bridge.apply_match_setup(data(bridge.new_document("e1", NOW, "single_match")), {**SETS_FORM, "setup_mode": "advanced"}))["document"]
    advanced = data(bridge.apply_stage2(advanced, ADVANCED_ROWS, {}, 0))["document"]
    assert advanced["archers"][1]["target"]["face_type"] == "5_zone" and bridge.validate_document(advanced)["ok"]


def test_apply_stage2_validation_and_state_errors_for_a_single_match():
    """Row errors keep their row and field; a repeated name; Stage 1 first; no second submit."""
    configured = data(bridge.apply_match_setup(data(bridge.new_document("e1", NOW, "single_match")), SETS_FORM))["document"]
    bad = bridge.apply_stage2(configured, [ROWS[0], {**ROWS[1], "handicap": "151"}], {}, 0)
    assert error(bad, "validation").startswith("Row 2: handicap must be between 0 and 150")
    assert (bad["error"]["row"], bad["error"]["field"]) == (1, "handicap")
    assert error(bridge.apply_stage2(configured, [ROWS[0]], {}, 0), "validation").startswith("Row 2: name, handicap")
    repeated = error(bridge.apply_stage2(configured, [ROWS[0], {**ROWS[1], "name": " ann"}], {}, 0), "validation")
    assert repeated.startswith("Rows 1 and 2 have the same name")
    fresh = data(bridge.new_document("e1", NOW, "single_match"))
    assert error(bridge.apply_stage2(fresh, ROWS, {}, 0), "state") == bridge.STAGE1_FIRST
    assert error(bridge.apply_stage2(started(), ROWS, {}, 0), "state") == bridge.ALREADY_STARTED
    assert error(bridge.apply_match_setup(started(), SETS_FORM), "state") == bridge.ALREADY_STARTED


def test_commands_of_the_wrong_format_are_state_errors():
    """Round robin commands refuse a single match document and the reverse, without a crash."""
    match_doc = started()
    robin = data(bridge.new_document("e1", NOW))
    for refused in (
        bridge.apply_stage1(match_doc, {}), bridge.stage2_info(match_doc), bridge.redraw(match_doc, 1),
        bridge.pairings(match_doc), bridge.start_event(match_doc), bridge.overview(match_doc),
        bridge.results(match_doc), bridge.export(match_doc, "results_pdf", NOW),
        bridge.apply_match_setup(robin, SETS_FORM), bridge.single_match(robin), bridge.series_results(robin),
        bridge.record_end(robin, 0, pair(1, 1)), bridge.rematch(robin, "same"), bridge.match_chart(robin, 0),
        bridge.export(robin, "match_results_csv", NOW),
    ):
        assert not refused["ok"] and refused["error"]["code"] == "state", refused
    assert error(bridge.single_match(data(bridge.new_document("e1", NOW, "single_match"))), "state") == bridge.MATCH_NOT_STARTED


# --- replay and the match commands -------------------------------------------------------------


def test_a_scripted_set_match_replayed_from_the_document_equals_the_model():
    """record_end through the bridge gives the same set points, rows and handicaps as the model."""
    doc, result = play(started(), ([28, 20], [28, 20], [20, 28], [28, 20]))
    assert doc["status"] == "complete" and doc["series"][0]["ends"][2] == {"0": 20, "1": 28}
    model = model_series([[[28, 20], [28, 20], [20, 28], [28, 20]]])
    rebuilt = bridge.rebuild_series(doc)
    assert rebuilt.current.ends == model.current.ends
    assert rebuilt.current.state() == model.current.state()
    view = result["match"]
    assert (view["decided"], view["winner"], view["decided_by"], view["set_points"]) == (True, 0, "sets", [6, 2])
    assert view["result_line"] == "Ann won 6-2 on set points."
    assert view["next_entry"] is None and view["correctable_index"] == 3 and not view["shoot_off_due"]
    assert [r["running"] for r in view["rows"]] == [["2", "0"], ["4", "0"], ["4", "2"], ["6", "2"]]
    assert view["competitors"][0] == {
        "position": 0, "name": "Ann", "handicap": "35", "max_end_score": 30, "max_shoot_off_score": 10,
    }
    assert result["tally"] == {"wins": [1, 0], "text": "Ann 1 - 0 Ben"}
    assert result["rematch"]["available"] and result["rematch"]["modes"] == ["same", "updated"]
    assert bridge.single_match(doc) == {
        "ok": True, "data": {k: result[k] for k in ("competitors", "match", "tally", "rematch")},
    }


def test_record_end_validation_state_and_correction():
    """Bad scores are validation errors, wrong indexes and entries after the end are state errors, nothing changes."""
    doc = started()
    before = copy.deepcopy(doc)
    assert "Ann's set score must be a whole number from 0 to 30, got 31." in error(
        bridge.record_end(doc, None, pair(31, 20)), "validation")
    assert error(bridge.record_end(doc, None, pair("x", 20)), "validation") == "Ann's score must be a number."
    assert error(bridge.record_end(doc, None, {"0": 20}), "validation") == "Ben's score must be a number."
    assert "whole number" in error(bridge.record_end(doc, -1, pair(20, 20)), "validation")
    assert "Only the latest set" in error(bridge.record_end(doc, 3, pair(20, 20)), "state")
    assert doc == before
    doc, _ = play(doc, ([28, 20], [28, 20]))
    assert "Only the latest set" in error(bridge.record_end(doc, 0, pair(20, 28)), "state")
    corrected = data(bridge.record_end(doc, 1, pair(20, 28)))
    assert corrected["match"]["set_points"] == [2, 2] and corrected["document"]["series"][0]["ends"][1] == {"0": 20, "1": 28}
    doc, _ = play(corrected["document"], ([28, 20], [28, 20]))
    assert doc["status"] == "complete"
    assert "decided" in error(bridge.record_end(doc, None, pair(20, 20)), "state")


def test_a_shoot_off_after_five_five_and_its_tie_break():
    """Due at 5-5; sets refused; tie needs closest (tiebreak_required); the winner and match handicaps."""
    doc = drawn_five_five()
    assert doc["status"] == "running"
    view = data(bridge.single_match(doc))["match"]
    assert view["shoot_off_due"] and not view["decided"] and view["next_entry"] is None
    assert "shoot-off is due" in error(bridge.record_end(doc, None, pair(20, 20)), "state")
    handicaps = view["match_handicaps"]
    assert error(bridge.record_shoot_off(doc, pair(9, 9), None), "tiebreak_required") == (
        "Percentile and score are tied. Tick which competitor's arrow was closest to the middle, then save again.")
    assert "closest to the middle must be 0 or 1" in error(bridge.record_shoot_off(doc, pair(9, 9), 2), "validation")
    assert "from 0 to 10" in error(bridge.record_shoot_off(doc, pair(11, 9)), "validation")
    done = data(bridge.record_shoot_off(doc, pair(9, 9), 1))
    assert done["document"]["series"][0]["shoot_off"] == {"scores": {"0": 9, "1": 9}, "closest": 1}
    assert done["document"]["status"] == "complete"
    match = done["match"]
    assert (match["winner"], match["decided_by"]) == (1, "shoot-off") and match["shoot_off"]["decided_by"] == "closest"
    assert match["result_line"] == "Ben won the shoot-off (closest to the middle) after 5-5 on set points."
    assert match["match_handicaps"] == handicaps  # the shoot-off arrow is not in the match handicap
    assert match["shoot_off_correctable"] and match["correctable_index"] is None
    assert "only the shoot-off can be corrected" in error(bridge.record_end(done["document"], 4, pair(20, 20)), "state")
    assert data(bridge.record_shoot_off(done["document"], pair(10, 9)))["match"]["winner"] == 0  # corrected, closest dropped
    assert "No shoot-off" in error(bridge.record_shoot_off(started(), pair(9, 9)), "state")
    assert bridge.validate_document(done["document"])["ok"]


def test_updated_and_same_rematches_derive_their_handicaps_on_replay():
    """The document stores only the mode; replaying equals the model's rematches."""
    doc, _ = play(started(), ([28, 20], [28, 20], [28, 20]))
    assert "Choose the same handicaps or updated" in error(bridge.rematch(doc, "fresh"), "validation")
    assert "not decided yet" in error(bridge.rematch(started(), "same"), "state")
    updated = data(bridge.rematch(doc, "updated"))
    assert updated["document"]["series"][1] == {"handicap_mode": "updated", "ends": [], "shoot_off": None}
    assert updated["document"]["status"] == "running"
    model = model_series([[[28, 20]] * 3, []], modes=("updated",))
    assert updated["match"]["competitors"][0]["handicap"] == f"{model.current.handicaps[0]:g}"
    assert model.current.handicaps[0] == round(model.matches[0].match_handicap(0), 1)
    assert updated["match"]["handicap_mode"] == "updated" and updated["tally"]["text"] == "Ann 1 - 0 Ben"
    assert not updated["rematch"]["available"]
    doc2, _ = play(updated["document"], ([20, 28], [20, 28], [20, 28]))
    same = data(bridge.rematch(doc2, "same"))
    assert same["match"]["competitors"][0]["handicap"] == updated["match"]["competitors"][0]["handicap"]
    replay = bridge.rebuild_series(same["document"])
    reference = model_series([[[28, 20]] * 3, [[20, 28]] * 3, []], modes=("updated", "same"))
    assert [m.handicaps for m in replay.matches] == [m.handicaps for m in reference.matches]
    assert replay.tally() == reference.tally() == (1, 1)
    results = data(bridge.series_results(same["document"]))
    assert results["tally"] == {"wins": [1, 1], "text": "Ann 1 - 1 Ben"}
    assert [m["match_number"] for m in results["matches"]] == [1, 2, 3]
    assert [m["is_current"] for m in results["matches"]] == [False, False, True]
    assert [m["handicap_mode"] for m in results["matches"]] == ["start", "updated", "same"]
    assert results["matches"][0]["result_line"] == "Ann won 6-0 on set points."
    assert "correctable_index" in results["matches"][0] and results["matches"][0]["correctable_index"] is None


def test_a_zero_total_gives_an_updated_handicap_of_150():
    """Ben shoots nothing in the first match: the updated rematch gives him 150."""
    doc, _ = play(started(), ([28, 0], [28, 0], [28, 0]))
    new = data(bridge.rematch(doc, "updated"))
    assert new["match"]["competitors"][1]["handicap"] == "150"
    preview = data(bridge.single_match(doc))["rematch"]["handicaps"]
    assert preview["updated"][1] == "150" and preview["same"] == ["35", "35"]


def test_a_cumulative_match_through_the_bridge():
    """Running totals, the final decision on total percentile, and the chart."""
    doc, result = play(started(CUMULATIVE_FORM), ([27, 20], [25, 22]))
    view = result["match"]
    assert (view["decided_by"], view["set_points"], view["end_name"]) == ("total percentile", None, "End")
    assert [r["running"] for r in view["rows"]] == [["27", "20"], ["52", "42"]]
    assert view["result_line"].startswith("Ann won on total percentile (")
    assert "decided" in error(bridge.record_end(doc, None, pair(1, 1)), "state")
    chart = data(bridge.match_chart(doc, 0))
    assert chart["arrows"] == 6 and chart["competitor_a"]["markers"] == [{"label": "T", "score": 52}]


def test_match_chart_matches_the_chart_builder_and_checks_the_index():
    """The command returns build_match_chart_data's payload for a match of the series."""
    doc, _ = play(started(), ([28, 20], [25, 27]))
    chart = data(bridge.match_chart(doc, 0))
    assert chart == chart_data.build_match_chart_data(bridge.rebuild_series(doc).current)
    assert [m["label"] for m in chart["competitor_a"]["markers"]] == ["S1", "S2"]
    for bad in (1, -1, "0", None):
        assert "The series has matches 0 to 0" in error(bridge.match_chart(doc, bad), "validation")


def test_exports_of_a_single_match():
    """The CSV and the PDF carry the file names and cover every match."""
    doc = drawn_five_five()
    doc = data(bridge.record_shoot_off(doc, pair(10, 9)))["document"]
    doc = data(bridge.rematch(doc, "same"))["document"]
    csv_export = data(bridge.export(doc, "match_results_csv", NOW))
    assert (csv_export["filename"], csv_export["mime_type"], csv_export["encoding"]) == (
        "match-results_20261004-153012.csv", "text/csv", "utf-8")
    assert csv_export["content"].splitlines()[0] == (
        "Match,Handicap used,Competitor,Set/End,Score,Percentile (%),Set points/Running total,Exported")
    assert "Shoot-off" in csv_export["content"] and "Match handicap" in csv_export["content"]
    pdf_export = data(bridge.export(doc, "match_report_pdf", NOW))
    assert (pdf_export["filename"], pdf_export["encoding"]) == ("match-report_20261004-153012.pdf", "base64")
    reader = pypdf.PdfReader(io.BytesIO(base64.b64decode(pdf_export["content"])))
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert "Series: Ann 1 - 0 Ben" in text and "Match 2:" in text
    assert "now_iso" in error(bridge.export(doc, "match_results_csv", "yesterday"), "validation")
    fresh = data(bridge.new_document("e", NOW, "single_match"))
    assert error(bridge.export(fresh, "match_results_csv", NOW), "state") == bridge.MATCH_NOT_STARTED
    assert error(bridge.export(started(), "results_pdf", NOW), "state") == bridge.NOT_ROUND_ROBIN
    assert error(bridge.export(doc, "match_report_pdf", "yesterday"), "validation").startswith("now_iso")
    assert data(bridge.export(started(), "match_results_csv", NOW))["content"].count("\n") == 1  # header only


def test_every_single_match_command_survives_call_as_json():
    """Through `call` (JSON in and out) each new command returns the same envelope without NaN."""

    def call(command, **payload):
        result = json.loads(bridge.call(command, json.dumps(payload, allow_nan=False)))
        assert result == json.loads(json.dumps(getattr(bridge, command)(**payload), allow_nan=False))
        assert not (result["ok"] is False and result["error"]["code"] == "internal"), result
        return result

    doc = call("new_document", event_id="e1", now_iso=NOW, format="single_match")["data"]
    doc = call("apply_match_setup", doc=doc, form=SETS_FORM)["data"]["document"]
    doc = call("apply_stage2", doc=doc, archers=ROWS, updating={}, seed=0)["data"]["document"]
    for scores in FIVE_FIVE:
        doc = call("record_end", doc=doc, index=None, scores=pair(*scores))["data"]["document"]
    doc = call("record_shoot_off", doc=doc, scores=pair(10, 9), closest=None)["data"]["document"]
    call("single_match", doc=doc)
    doc = call("rematch", doc=doc, mode="updated")["data"]["document"]
    call("series_results", doc=doc)
    call("match_chart", doc=doc, match_index=1)
    for kind in ("match_results_csv", "match_report_pdf"):
        call("export", doc=doc, kind=kind, now_iso=NOW)
    assert call("validate_document", raw=doc)["data"] == doc


# --- validate_document ---------------------------------------------------------------------


def _stages():
    """Single match documents at every stage."""
    fresh = data(bridge.new_document("e1", NOW, "single_match"))
    configured = data(bridge.apply_match_setup(fresh, SETS_FORM))["document"]
    running = started()
    mid, _ = play(started(), ([28, 20], [20, 28]))
    decided, _ = play(started(), ([28, 20], [28, 20], [28, 20]))
    shoot = data(bridge.record_shoot_off(drawn_five_five(), pair(9, 9), 0))["document"]
    rematched = data(bridge.rematch(decided, "updated"))["document"]
    return [fresh, configured, running, mid, decided, shoot, rematched]


def test_validate_document_accepts_single_match_documents_at_every_stage_unchanged():
    """Each stage round-trips, and the input is not mutated."""
    for doc in _stages():
        before = copy.deepcopy(doc)
        assert bridge.validate_document(doc) == {"ok": True, "data": doc}
        assert doc == before


def _set(path, value):
    """A mutation that sets a nested value."""

    def mutate(doc):
        for key in path[:-1]:
            doc = doc[key]
        doc[path[-1]] = value

    return mutate


INVALID = [
    ("no-format", lambda d: d.pop("format"), "is missing format"),
    ("bad-format", _set(("format",), "ladder"), "format must be"),
    ("no-series", lambda d: d.pop("series"), "is missing series"),
    ("stage-3", _set(("setup", "stage"), 3), "setup.stage must be 0, 1 or 2"),
    ("bad-mode", _set(("setup", "setup_mode"), "expert"), "setup.setup_mode must be"),
    ("match-null", _set(("setup", "match"), None), "setup.match must be an object"),
    ("arrows-0", _set(("setup", "match", "arrows_per_end"), 0), "Arrows per set must be a whole number from 1 to 30"),
    ("points-31", _set(("setup", "match", "set_points_to_win"), 31), "Set points to win must be"),
    ("system", _set(("setup", "match", "system"), "x"), "Choose a scoring system"),
    ("n-ends-with-sets", _set(("setup", "match", "n_ends"), 5), "no number of ends"),
    ("bad-round", _set(("setup", "target", "round"), "york"), "york"),
    ("one-archer", lambda d: d["archers"].pop(), "archers must have 2 entries, got 1"),
    ("high-handicap", _set(("archers", 0, "handicap"), 151), "handicap must be a number between"),
    ("empty-series", _set(("series",), []), "series must list at least one match"),
    ("first-mode", _set(("series", 0, "handicap_mode"), "same"), "series[0].handicap_mode must be one of 'start'"),
    ("score-too-high", _set(("series", 0, "ends"), [{"0": 31, "1": 0}]), "Ann's set score must be a whole number from 0 to 30"),
    ("score-text", _set(("series", 0, "ends"), [{"0": "28", "1": 0}]), "must be a whole number"),
    ("score-float", _set(("series", 0, "ends"), [{"0": 28.5, "1": 0}]), "must be a whole number"),
    ("end-missing-key", _set(("series", 0, "ends"), [{"0": 28}]), "is missing 1"),
    ("ends-not-list", _set(("series", 0, "ends"), {}), "series[0].ends must be a list"),
    ("sets-after-decided", _set(("series", 0, "ends"), [{"0": 28, "1": 0}] * 4), "decided, so no more sets"),
    ("shoot-off-not-due", _set(("series", 0, "shoot_off"), {"scores": {"0": 9, "1": 8}, "closest": None}), "No shoot-off is needed"),
    ("bad-closest", _set(("series", 0, "shoot_off"), {"scores": {"0": 9, "1": 8}, "closest": 2}), "closest must be 0, 1 or null"),
    ("status-setup", _set(("status",), "setup"), "status must be 'setup' before Stage 2"),
    ("status-complete", _set(("status",), "complete"), "status must be 'complete' exactly when the latest match is decided"),
]


@pytest.mark.parametrize(("name", "mutate", "message"), INVALID, ids=[case[0] for case in INVALID])
def test_validate_document_rejects_malformed_single_match_documents(name, mutate, message):
    """Each corruption is refused with an 'Invalid event document' message and never an exception."""
    doc = started()
    mutate(doc)
    assert message in error(bridge.validate_document(doc), "validation")
    assert error(bridge.validate_document(doc), "validation").startswith("Invalid event document: ")


def test_validate_document_rejects_stored_state_the_replay_refuses():
    """A tied shoot-off without closest, a rematch of an undecided match, a status that disagrees."""
    tied = drawn_five_five()
    tied["series"][0]["shoot_off"] = {"scores": {"0": 9, "1": 9}, "closest": None}
    assert "tied" in error(bridge.validate_document(tied), "validation").lower()
    undecided = started()
    undecided["series"].append({"handicap_mode": "same", "ends": [], "shoot_off": None})
    assert "not decided yet" in error(bridge.validate_document(undecided), "validation")
    stale = _stages()[4]
    stale["status"] = "running"
    assert "exactly when the latest match is decided" in error(bridge.validate_document(stale), "validation")
    before_start = data(bridge.apply_match_setup(data(bridge.new_document("e1", NOW, "single_match")), SETS_FORM))["document"]
    before_start["series"] = [{"handicap_mode": "start", "ends": [], "shoot_off": None}]
    assert "empty before Stage 2" in error(bridge.validate_document(before_start), "validation")


def test_a_stored_closest_that_did_not_decide_is_normalised_away_by_the_model():
    """The model stores closest only when it decided; the document written by the bridge follows."""
    doc = drawn_five_five()
    new = data(bridge.record_shoot_off(doc, pair(10, 9), 1))["document"]
    assert new["series"][0]["shoot_off"] == {"scores": {"0": 10, "1": 9}, "closest": None}
