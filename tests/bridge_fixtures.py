"""Golden bridge fixtures for the parity tests (UISpec.md section 8, task UI-5).

Each scenario drives an event through `h2h.bridge.call` exactly as the browser will (JSON text in
and out), with a fixed draw seed and a fixed export time, and records every step as
`{"command", "payload", "result"}`. `tests/test_bridge_fixtures.py` regenerates them and
compares them with the committed files in `tests/fixtures/bridge/`; the Pyodide parity tests
(UI-7), the calculator view (UI-10) and the exports (UI-18) replay the same payloads and compare
their results with these.

One normalisation applies to results, wherever they are compared: a successful `export` of kind
`results_pdf` or `match_report_pdf` has its `content` (base64 PDF bytes, which carry fpdf2's creation time and depend
on the zlib build) replaced by `pdf_summary` of those bytes: `{"header", "pages", "text"}`,
where `text` lists every string the PDF draws with `Tj`, in order.

Regenerate the files from the repository root with `uv run python -m tests.bridge_fixtures`.
"""

from __future__ import annotations

import base64
import json
import re
import zlib
from pathlib import Path

from h2h import bridge

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "bridge"
NOW = "2026-10-04T15:30:12"  # the fixed creation and export time
SEED = 4  # the fixed draw seed; a redraw uses SEED + 1

_STREAM = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
_SHOWN_TEXT = re.compile(rb"\(((?:\\.|[^\\)])*)\)\s*Tj")
_ESCAPE = re.compile(rb"\\([()\\r])")

PDF_KINDS = ("results_pdf", "match_report_pdf")  # the exports whose `content` is summarised

NO_UPDATING = {"update_handicaps": False}
SIMPLE_ROWS = [
    {"name": "Ann", "bowstyle": "Recurve", "handicap": "35"},
    {"name": "Ben", "bowstyle": "Compound", "handicap": "20"},
    {"name": "Cat", "bowstyle": "Barebow", "handicap": "50"},
    {"name": "Dan", "bowstyle": "Recurve", "handicap": "35"},
]
EVE = {"name": "Eve", "bowstyle": "Longbow", "handicap": "80"}
ADVANCED_ROWS = [
    {"name": "Ann", "bowstyle": "Recurve", "handicap": "40", "distance": "70m", "face_cm": "122", "face_type": "10_zone"},
    {"name": "Ben", "bowstyle": "Compound", "handicap": "25", "distance": "50m", "face_cm": "80",
     "face_type": "10_zone_6_ring"},
    {"name": "Cat", "bowstyle": "Longbow", "handicap": "70", "distance": "60yd", "face_cm": "122", "face_type": "5_zone"},
    {"name": "Dan", "bowstyle": "Barebow", "handicap": "55", "distance": "20yd", "face_cm": "40", "face_type": "Worcester"},
]
# Scores per pass by archer name: 12-arrow passes on the 20 yd simple setup ...
SIMPLE_SCORES = {
    "Ann": [100, 95, 104, 98, 91],
    "Ben": [110, 112, 108, 113, 115],
    "Cat": [85, 90, 80, 0, 70],
    "Dan": [100, 95, 104, 98, 91],
    "Eve": [60, 72, 55, 64, 70, 58],
}
# ... and 6-arrow passes on the advanced targets (maxima 60, 60, 54 and 30).
ADVANCED_SCORES = {
    "Ann": [44, 40, 47, 38, 45],
    "Ben": [52, 55, 50, 56, 53],
    "Cat": [30, 33, 28, 35, 31],
    "Dan": [21, 0, 19, 25, 22],
}


def pdf_summary(pdf: bytes) -> dict:
    """Summarise a PDF so that runs at different times and on different builds compare equal.

    Parameters
    ----------
    pdf : bytes
        The PDF file.

    Returns
    -------
    dict
        `{"header": the first 8 bytes as text, "pages": the page count, "text": every string
        drawn with the `Tj` operator, in file order, unescaped and decoded as Latin-1}`.
    """
    text = []
    for stream in _STREAM.findall(pdf):
        try:
            content = zlib.decompress(stream)
        except zlib.error:
            content = stream  # an uncompressed stream
        for shown in _SHOWN_TEXT.findall(content):
            unescaped = _ESCAPE.sub(lambda m: b"\r" if m.group(1) == b"r" else m.group(1), shown)
            text.append(unescaped.decode("latin-1"))
    return {
        "header": pdf[:8].decode("latin-1"),
        "pages": len(re.findall(rb"/Type\s*/Page\b", pdf)),
        "text": text,
    }


def normalise_result(command: str, payload: dict, result: dict) -> dict:
    """Apply the fixtures' one normalisation (see the module docstring) to a command's result.

    Parameters
    ----------
    command : str
        The command name.
    payload : dict
        Its arguments.
    result : dict
        The decoded envelope it returned.

    Returns
    -------
    dict
        `result`, with a PDF export's `content` replaced by its `pdf_summary`; otherwise
        unchanged.
    """
    if command == "export" and payload.get("kind") in PDF_KINDS and result["ok"]:
        data = dict(result["data"])
        data["content"] = pdf_summary(base64.b64decode(data["content"]))
        return {**result, "data": data}
    return result


class _Recorder:
    """Calls bridge commands through `bridge.call` and records each step."""

    def __init__(self) -> None:
        """Start with no steps."""
        self.steps: list[dict] = []

    def __call__(self, command: str, **payload: object) -> dict:
        """Run and record one command.

        Parameters
        ----------
        command : str
            The command name.
        **payload : object
            Its keyword arguments.

        Returns
        -------
        dict
            The decoded envelope (before normalisation).

        Raises
        ------
        AssertionError
            If the command failed with an `internal` error (a bug, never a scripted outcome).
        """
        result = json.loads(bridge.call(command, json.dumps(payload, allow_nan=False)))
        if not result["ok"] and result["error"]["code"] == bridge.INTERNAL:
            raise AssertionError(f"{command} failed: {result['error']['message']}")
        self.steps.append({"command": command, "payload": payload, "result": normalise_result(command, payload, result)})
        return result


def _peek(command: str, **payload: object) -> dict:
    """Run a command without recording it (to look up positions while scripting)."""
    return json.loads(bridge.call(command, json.dumps(payload)))["data"]


def _start(rec: _Recorder, name: str, form: dict, rows: list[dict], updating: dict = NO_UPDATING) -> dict:
    """Record Stages 1 to 3 of an event: new document, both forms (with Stage 2's values), a redraw, the
    pairings and the start.

    Parameters
    ----------
    rec : _Recorder
        The recorder.
    name : str
        The scenario name (the event id is "fixture-<name>").
    form : dict
        The Stage 1 form.
    rows : list[dict]
        The Stage 2 rows.
    updating : dict, default=NO_UPDATING
        The handicap-updating choice.

    Returns
    -------
    dict
        The started event document.
    """
    doc = rec("new_document", event_id=f"fixture-{name}", now_iso=NOW)["data"]
    doc = rec("apply_stage1", doc=doc, form=form)["data"]["document"]
    rec("stage2_info", doc=doc)
    doc = rec("apply_stage2", doc=doc, archers=rows, updating=updating, seed=SEED)["data"]["document"]
    doc = rec("redraw", doc=doc, seed=SEED + 1)["data"]["document"]
    rec("pairings", doc=doc)
    return rec("start_event", doc=doc)["data"]["document"]


def _save(rec: _Recorder, doc: dict, match_index: int, by_name: dict[str, list[int]]) -> dict:
    """Record saving one match with the scripted scores, breaking a tie for the lower position.

    A tie is recorded as the refused save (`tiebreak_required`) followed by the save naming the
    lower position closest to the middle.

    Parameters
    ----------
    rec : _Recorder
        The recorder.
    doc : dict
        A started event document.
    match_index : int
        The match in the current pass.
    by_name : dict[str, list[int]]
        Each archer's score in every pass, by name.

    Returns
    -------
    dict
        The document after the save.
    """
    view = _peek("match", doc=doc, match_index=match_index)
    scores = {str(a["position"]): by_name[a["name"]][view["pass_index"]] for a in view["archers"]}
    result = rec("record_match", doc=doc, match_index=match_index, scores=scores, closest=None)
    if not result["ok"]:
        result = rec("record_match", doc=doc, match_index=match_index, scores=scores,
                     closest=min(a["position"] for a in view["archers"]))
    return result["data"]["document"]


def _play(rec: _Recorder, doc: dict, by_name: dict[str, list[int]]) -> dict:
    """Record a whole event: per pass the overview, one match view, every save, and the advance.

    Parameters
    ----------
    rec : _Recorder
        The recorder.
    doc : dict
        A started event document.
    by_name : dict[str, list[int]]
        Each archer's score in every pass, by name.

    Returns
    -------
    dict
        The document with every pass scored (status "complete").
    """
    while True:
        overview = rec("overview", doc=doc)["data"]
        rec("match", doc=doc, match_index=0)
        for i in range(overview["match_count"]):
            doc = _save(rec, doc, i, by_name)
        if overview["is_last"]:
            rec("overview", doc=doc)
            return doc
        doc = rec("advance", doc=doc)["data"]["document"]


def _outputs(rec: _Recorder, doc: dict, pair: tuple[int, int] = (0, 1)) -> None:
    """Record the results, the archer results, one pair chart and the three exports.

    Parameters
    ----------
    rec : _Recorder
        The recorder.
    doc : dict
        A started event document.
    pair : tuple[int, int], default=(0, 1)
        The two positions charted.
    """
    rec("results", doc=doc)
    rec("archer_results", doc=doc)
    rec("pair_chart", doc=doc, a=pair[0], b=pair[1])
    for kind in ("leaderboard_csv", "archer_results_csv", "results_pdf"):
        rec("export", doc=doc, kind=kind, now_iso=NOW)


def _simple_form(**changes: object) -> dict:
    """The Stage 1 form for 4 archers, 60 arrows in 12-arrow passes at 20 yd on a 60 cm face, with changes."""
    form = {"n_archers": "4", "total_arrows": "60", "n_pass": "12", "setup_mode": "simple",
            "round": "portsmouth", "shoot_byes": True}
    return {**form, **changes}


def simple(rec: _Recorder) -> None:
    """Simple setup: 4 archers, 36 arrows in 12-arrow passes (3 passes), one shared target."""
    doc = _play(rec, _start(rec, "simple", _simple_form(total_arrows="36"), SIMPLE_ROWS), SIMPLE_SCORES)
    _outputs(rec, doc)


def advanced(rec: _Recorder) -> None:
    """Advanced setup: per-archer face types, sizes and distances, 18 arrows in 6-arrow passes, no updating."""
    form = _simple_form(total_arrows="18", n_pass="6", setup_mode="advanced")
    doc = _play(rec, _start(rec, "advanced", form, ADVANCED_ROWS), ADVANCED_SCORES)
    _outputs(rec, doc, (1, 2))


def byes_shot(rec: _Recorder) -> None:
    """Five archers shooting byes: one solo match (no winner) in every pass."""
    form = _simple_form(n_archers="5", total_arrows="24", shoot_byes=True)
    doc = _play(rec, _start(rec, "byes_shot", form, [*SIMPLE_ROWS, EVE]), SIMPLE_SCORES)
    _outputs(rec, doc)


def byes_sat_out(rec: _Recorder) -> None:
    """Five archers sitting out their byes: the sit-out schedule, with its catch-up pass."""
    form = _simple_form(n_archers="5", total_arrows="24", shoot_byes="no")
    doc = _play(rec, _start(rec, "byes_sat_out", form, [*SIMPLE_ROWS, EVE]), SIMPLE_SCORES)
    _outputs(rec, doc)


def handicap_updating(rec: _Recorder) -> None:
    """Advanced setup with handicap updating (lookback 4, start weight 5) over 5 passes, with a score of 0."""
    form = _simple_form(total_arrows="30", n_pass="6", setup_mode="advanced")
    updating = {"update_handicaps": True, "n_lookback": "4", "start_weight": "5"}
    doc = _start(rec, "handicap_updating", form, ADVANCED_ROWS, updating)
    _outputs(rec, _play(rec, doc, ADVANCED_SCORES), (0, 3))


def tie_break(rec: _Recorder) -> None:
    """Two archers with the same handicap: a refused tie, the closest archer, re-saves, an unneeded closest."""
    rows = [{"name": "Ann", "bowstyle": "Recurve", "handicap": "30"}, {"name": "Ben", "bowstyle": "Recurve", "handicap": "30"}]
    doc = _start(rec, "tie_break", _simple_form(n_archers="2", total_arrows="36"), rows)
    tied = {"0": 90, "1": 90}
    rec("record_match", doc=doc, match_index=0, scores=tied, closest=None)  # refused: tiebreak_required
    rec("record_match", doc=doc, match_index=0, scores=tied, closest=7)  # refused: not in the match
    doc = rec("record_match", doc=doc, match_index=0, scores=tied, closest=1)["data"]["document"]
    rec("match", doc=doc, match_index=0)  # the saved tie-break stays shown
    untied = rec("record_match", doc=doc, match_index=0, scores={"0": 91, "1": 90}, closest=1)["data"]["document"]
    rec("match", doc=untied, match_index=0)  # no longer decided by the tie-break
    doc = rec("advance", doc=doc)["data"]["document"]
    doc = rec("record_match", doc=doc, match_index=0, scores={"0": 80, "1": 85}, closest=0)["data"]["document"]
    doc = rec("advance", doc=doc)["data"]["document"]
    doc = rec("record_match", doc=doc, match_index=0, scores={"0": 100, "1": 100}, closest=0)["data"]["document"]
    _outputs(rec, doc)


def complete_event(rec: _Recorder) -> None:
    """A full 5-pass event with refusals along the way, completion, a re-save and a validated document."""
    doc = rec("new_document", event_id="fixture-complete_event", now_iso=NOW)["data"]
    rec("overview", doc=doc)  # refused: not started
    rec("apply_stage1", doc=doc, form=_simple_form(n_pass="7"))  # refused: does not divide
    doc = rec("apply_stage1", doc=doc, form=_simple_form())["data"]["document"]
    bad_rows = [dict(row) for row in SIMPLE_ROWS]
    bad_rows[1]["handicap"] = "151"
    rec("apply_stage2", doc=doc, archers=bad_rows, updating=NO_UPDATING, seed=SEED)  # refused: row 2
    doc = rec("apply_stage2", doc=doc, archers=SIMPLE_ROWS, updating=NO_UPDATING, seed=SEED)["data"]["document"]
    rec("pairings", doc=doc)
    doc = rec("start_event", doc=doc)["data"]["document"]
    rec("advance", doc=doc)  # refused: pass not scored
    view = _peek("match", doc=doc, match_index=0)
    rec("record_match", doc=doc, match_index=0, scores={str(a["position"]): "121" for a in view["archers"]},
        closest=None)  # refused: out of range
    doc = _play(rec, doc, SIMPLE_SCORES)
    rec("advance", doc=doc)  # refused: final pass
    doc = _save(rec, doc, 1, {name: [s - 3 for s in scores] for name, scores in SIMPLE_SCORES.items()})
    rec("validate_document", raw=doc)
    _outputs(rec, doc)


def calculator(rec: _Recorder) -> None:
    """The options, then the calculator indoors, indoors with a compound bow, outdoors, and invalid input."""
    rec("options")
    rec("calculator", kind="indoor", round_codename="portsmouth", compound=False, score="550")
    rec("calculator", kind="indoor", round_codename="portsmouth", compound=True, score="570")
    rec("calculator", kind="outdoor", round_codename="wa720_70", compound=False, score="600")
    rec("calculator", kind="indoor", round_codename="portsmouth", compound=False, score="abc")


def maths_demo(rec: _Recorder) -> None:
    """The How it works demo: two handicaps with no scores, one score, both scores, a tie and invalid input."""
    base = {"round_codename": "wa18", "handicap_a": 30, "handicap_b": 50, "n_arrows": 12}
    rec("maths_demo", **base)
    rec("maths_demo", **base, score_a=108)
    rec("maths_demo", **base, score_a=108, score_b=95)
    rec("maths_demo", **base, score_a=120, score_b=120)
    rec("maths_demo", **{**base, "round_codename": "portsmouth", "handicap_a": 12.5}, score_a=500, score_b=450)
    rec("maths_demo", **{**base, "handicap_a": 200})
    rec("maths_demo", **{**base, "round_codename": "no_such_round"})
    rec("maths_demo", **base, score_a=121)
MATCH_ROWS = [{"name": "Ann", "bowstyle": "Recurve", "handicap": "35"}, {"name": "Ben", "bowstyle": "Recurve", "handicap": "35"}]
MATCH_SETS_FORM = {"system": "sets", "arrows_per_end": "3", "set_points_to_win": "6", "setup_mode": "simple",
                   "round": "portsmouth"}
FIVE_FIVE = [("28", "26"), ("26", "28"), ("27", "27"), ("27", "27"), ("27", "27")]  # sets: A, B, then three draws


def _pair(a: object, b: object) -> dict:
    """A single match score payload: competitor position -> score."""
    return {"0": a, "1": b}


def _match_outputs(rec: _Recorder, doc: dict, matches: int) -> None:
    """Record the single match views, charts, validation and both exports.

    Parameters
    ----------
    rec : _Recorder
        The recorder.
    doc : dict
        A started single match document.
    matches : int
        How many matches the series holds (a chart is recorded for each).
    """
    rec("single_match", doc=doc)
    rec("series_results", doc=doc)
    for k in range(matches):
        rec("match_chart", doc=doc, match_index=k)
    rec("match_chart", doc=doc, match_index=matches)  # refused: no such match
    rec("validate_document", raw=doc)
    for kind in ("match_results_csv", "match_report_pdf"):
        rec("export", doc=doc, kind=kind, now_iso=NOW)


def single_match(rec: _Recorder) -> None:
    """Set system: refusals, 5-5 and a tied shoot-off needing closest, a correction, an updated rematch (with a
    zero total giving 150) and a same-handicap rematch."""
    doc = rec("new_document", event_id="fixture-single_match", now_iso=NOW, format="single_match")["data"]
    rec("options")
    rec("new_document", event_id="fixture-bad", now_iso=NOW, format="ladder")  # refused: unknown format
    rec("single_match", doc=doc)  # refused: not started
    rec("apply_stage1", doc=doc, form=_simple_form())  # refused: round robin command
    rec("apply_match_setup", doc=doc, form={**MATCH_SETS_FORM, "system": None})  # refused: no system
    rec("apply_match_setup", doc=doc, form={**MATCH_SETS_FORM, "arrows_per_end": "31"})  # refused: over 30
    doc = rec("apply_match_setup", doc=doc, form=MATCH_SETS_FORM)["data"]["document"]
    bad_rows = [dict(row) for row in MATCH_ROWS]
    bad_rows[1]["handicap"] = "151"
    rec("apply_stage2", doc=doc, archers=bad_rows, updating=NO_UPDATING, seed=SEED)  # refused: row 2
    doc = rec("apply_stage2", doc=doc, archers=MATCH_ROWS, updating=NO_UPDATING, seed=SEED)["data"]["document"]
    rec("record_end", doc=doc, index=None, scores=_pair("31", "20"))  # refused: over the maximum
    rec("record_end", doc=doc, index=1, scores=_pair("20", "20"))  # refused: not the next set
    for scores in FIVE_FIVE:
        doc = rec("record_end", doc=doc, index=None, scores=_pair(*scores))["data"]["document"]
    doc = rec("record_end", doc=doc, index=4, scores=_pair("27", "27"))["data"]["document"]  # a correction, unchanged
    rec("record_end", doc=doc, index=None, scores=_pair("20", "20"))  # refused: a shoot-off is due
    rec("rematch", doc=doc, mode="same")  # refused: not decided
    rec("record_shoot_off", doc=doc, scores=_pair("9", "9"), closest=None)  # refused: tiebreak_required
    rec("record_shoot_off", doc=doc, scores=_pair("11", "9"), closest=None)  # refused: over the maximum
    doc = rec("record_shoot_off", doc=doc, scores=_pair("9", "9"), closest=1)["data"]["document"]
    doc = rec("record_shoot_off", doc=doc, scores=_pair("10", "9"), closest=None)["data"]["document"]  # corrected
    rec("rematch", doc=doc, mode="fresh")  # refused: unknown mode
    doc = rec("rematch", doc=doc, mode="updated")["data"]["document"]
    for scores in (("28", "0"), ("28", "0"), ("28", "0")):
        doc = rec("record_end", doc=doc, index=None, scores=_pair(*scores))["data"]["document"]
    rec("record_end", doc=doc, index=None, scores=_pair("20", "20"))  # refused: the match is decided
    doc = rec("rematch", doc=doc, mode="updated")["data"]["document"]  # Ben's total was 0: handicap 150
    doc = rec("record_end", doc=doc, index=None, scores=_pair("12", "30"))["data"]["document"]
    doc = rec("record_end", doc=doc, index=0, scores=_pair("30", "12"))["data"]["document"]  # corrected
    _match_outputs(rec, doc, 3)


def single_match_cumulative(rec: _Recorder) -> None:
    """Cumulative system with advanced targets: running totals, a win on total percentile, equal totals leading to
    a shoot-off, a same-handicap rematch, and an export."""
    form = {"system": "cumulative", "arrows_per_end": "3", "n_ends": "2", "setup_mode": "advanced"}
    rows = [
        {"name": "Ann", "bowstyle": "Recurve", "handicap": "40", "distance": "70m", "face_cm": "122",
         "face_type": "10_zone"},
        {"name": "Ben", "bowstyle": "Compound", "handicap": "25", "distance": "50m", "face_cm": "80",
         "face_type": "5_zone"},
    ]
    doc = rec("new_document", event_id="fixture-single_match_cumulative", now_iso=NOW, format="single_match")["data"]
    doc = rec("apply_match_setup", doc=doc, form=form)["data"]["document"]
    doc = rec("apply_stage2", doc=doc, archers=rows, updating=NO_UPDATING, seed=SEED)["data"]["document"]
    doc = rec("record_end", doc=doc, index=None, scores=_pair("24", "20"))["data"]["document"]
    rec("record_end", doc=doc, index=None, scores=_pair("24", "28"))  # refused: Ben's maximum is 27
    doc = rec("record_end", doc=doc, index=None, scores=_pair("25", "22"))["data"]["document"]
    rec("record_end", doc=doc, index=None, scores=_pair("20", "20"))  # refused: all ends entered
    doc = rec("rematch", doc=doc, mode="same")["data"]["document"]
    _match_outputs(rec, doc, 2)


TEAM_ROWS = [
    {"name": "Archers A", "members": [{"name": "Ann", "bowstyle": "Recurve", "handicap": "30"},
                                      {"name": "Abe", "bowstyle": "Compound", "handicap": "45"}]},
    {"name": "Bowmen B", "members": [{"name": "Bea", "bowstyle": "Recurve", "handicap": "25"},
                                     {"name": "Bob", "bowstyle": "Barebow", "handicap": "50"}]},
    {"name": "Cadets C", "members": [{"name": "Cal", "bowstyle": "Longbow", "handicap": "60"},
                                     {"name": "Cy", "bowstyle": "Recurve", "handicap": "70"}]},
]
# Team scores per pass (6-arrow team passes on Portsmouth, maximum 60).
TEAM_SCORES = {
    "Archers A": [52, 50, 48, 51, 49, 53],
    "Bowmen B": [45, 40, 44, 46, 41, 43],
    "Cadets C": [30, 28, 32, 31, 29, 33],
}


def _team_form(**changes: object) -> dict:
    """The Stage 1 form for 3 teams of 2 shooting 3 arrows each per pass: 36 arrows, 6 passes, byes shot."""
    form = {"competitors": "team", "team_size": "2", "n_archers": "3", "total_arrows": "36", "n_pass": "3",
            "setup_mode": "simple", "round": "portsmouth", "shoot_byes": True}
    return {**form, **changes}


def team_round_robin(rec: _Recorder) -> None:
    """Three teams of two, 36 arrows (3 per archer per pass, 6 passes), byes shot: the valid arrows, refused team
    setups and names, the team views without handicaps, and the Team exports."""
    rec("options")
    rec("team_arrows", total_arrows=60, team_size=4)  # valid k: 1, 3, 5, 15 (not 2)
    rec("team_arrows", total_arrows=36, team_size=2)
    rec("team_arrows", total_arrows=36, team_size=7)  # refused: team size
    doc = rec("new_document", event_id="fixture-team_round_robin", now_iso=NOW)["data"]
    rec("apply_stage1", doc=doc, form=_team_form(team_size="7"))  # refused: team size
    rec("apply_stage1", doc=doc, form=_team_form(team_size="4", n_pass="2", total_arrows="60"))  # refused: 8 does not divide 60
    rec("apply_stage1", doc=doc, form=_team_form(n_archers="1"))  # refused: one team
    doc = rec("apply_stage1", doc=doc, form=_team_form())["data"]["document"]
    rec("stage2_info", doc=doc)
    repeated_team = [dict(team) for team in TEAM_ROWS]
    repeated_team[2] = {**repeated_team[2], "name": "archers a"}
    rec("apply_stage2", doc=doc, archers=repeated_team, updating=NO_UPDATING, seed=SEED)  # refused: team name
    repeated_member = [dict(team) for team in TEAM_ROWS]
    repeated_member[1] = {**repeated_member[1], "members": [{**repeated_member[1]["members"][0], "name": " ann "},
                                                            repeated_member[1]["members"][1]]}
    rec("apply_stage2", doc=doc, archers=repeated_member, updating=NO_UPDATING, seed=SEED)  # refused: member name
    rec("apply_stage2", doc=doc, archers=TEAM_ROWS, updating={"update_handicaps": True, "n_lookback": "2",
                                                              "start_weight": "2"}, seed=SEED)  # refused: updating
    doc = rec("apply_stage2", doc=doc, archers=TEAM_ROWS, updating=NO_UPDATING, seed=SEED)["data"]["document"]
    doc = rec("redraw", doc=doc, seed=SEED + 1)["data"]["document"]
    rec("pairings", doc=doc)
    doc = rec("start_event", doc=doc)["data"]["document"]
    view = _peek("match", doc=doc, match_index=0)
    rec("record_match", doc=doc, match_index=0, scores={str(a["position"]): "61" for a in view["archers"]},
        closest=None)  # refused: over the team maximum
    doc = _play(rec, doc, TEAM_SCORES)
    rec("validate_document", raw=doc)
    _outputs(rec, doc)


TEAM_MATCH_FORM = {"competitors": "team", "team_size": "2", "system": "sets", "arrows_per_end": "2",
                   "set_points_to_win": "5", "setup_mode": "simple", "round": "portsmouth"}
SAME_TEAMS = [
    {"name": "Reds", "members": [{"name": "Rae", "bowstyle": "Recurve", "handicap": "30"},
                                 {"name": "Rob", "bowstyle": "Recurve", "handicap": "40"}]},
    {"name": "Blues", "members": [{"name": "Bex", "bowstyle": "Recurve", "handicap": "30"},
                                  {"name": "Bill", "bowstyle": "Recurve", "handicap": "40"}]},
]


def team_single_match(rec: _Recorder) -> None:
    """Two identical teams of two (2 arrows each per set, first to 5): four drawn sets give 4-4 and a team
    shoot-off needing closest, `updated` refused and `same` rematch, and the match outputs without handicaps."""
    doc = rec("new_document", event_id="fixture-team_single_match", now_iso=NOW, format="single_match")["data"]
    rec("apply_match_setup", doc=doc, form={**TEAM_MATCH_FORM, "team_size": "1"})  # refused: team size
    doc = rec("apply_match_setup", doc=doc, form=TEAM_MATCH_FORM)["data"]["document"]
    rec("apply_stage2", doc=doc, archers=[SAME_TEAMS[0], {**SAME_TEAMS[1], "members": SAME_TEAMS[0]["members"]}],
        updating=NO_UPDATING, seed=SEED)  # refused: members repeated across the teams
    doc = rec("apply_stage2", doc=doc, archers=SAME_TEAMS, updating=NO_UPDATING, seed=SEED)["data"]["document"]
    rec("record_end", doc=doc, index=None, scores=_pair("41", "20"))  # refused: over the team maximum (40)
    for _ in range(4):
        doc = rec("record_end", doc=doc, index=None, scores=_pair("30", "30"))["data"]["document"]
    rec("record_end", doc=doc, index=None, scores=_pair("20", "20"))  # refused: a shoot-off is due
    rec("record_shoot_off", doc=doc, scores=_pair("15", "15"), closest=None)  # refused: tiebreak_required
    rec("record_shoot_off", doc=doc, scores=_pair("21", "15"), closest=None)  # refused: over the maximum (20)
    doc = rec("record_shoot_off", doc=doc, scores=_pair("15", "15"), closest=1)["data"]["document"]
    rec("rematch", doc=doc, mode="updated")  # refused: not for teams
    doc = rec("rematch", doc=doc, mode="same")["data"]["document"]
    doc = rec("record_end", doc=doc, index=None, scores=_pair("32", "28"))["data"]["document"]
    _match_outputs(rec, doc, 2)


SCENARIOS = {
    "simple": simple,
    "advanced": advanced,
    "byes_shot": byes_shot,
    "byes_sat_out": byes_sat_out,
    "handicap_updating": handicap_updating,
    "tie_break": tie_break,
    "complete_event": complete_event,
    "calculator": calculator,
    "maths_demo": maths_demo,
    "single_match": single_match,
    "single_match_cumulative": single_match_cumulative,
    "team_round_robin": team_round_robin,
    "team_single_match": team_single_match,
}


def generate(name: str) -> dict:
    """Run one scenario and return its fixture.

    Parameters
    ----------
    name : str
        A key of `SCENARIOS`.

    Returns
    -------
    dict
        `{"scenario", "description", "now_iso", "seed", "steps": [{"command", "payload",
        "result"}]}`, JSON-serialisable.
    """
    rec = _Recorder()
    SCENARIOS[name](rec)
    fixture = {
        "scenario": name,
        "description": SCENARIOS[name].__doc__,
        "now_iso": NOW,
        "seed": SEED,
        "steps": rec.steps,
    }
    return json.loads(json.dumps(fixture, allow_nan=False))  # plain JSON values, as read back from the file


def fixture_text(fixture: dict) -> str:
    """str: a fixture as the file's text (indented JSON with a final newline)."""
    return json.dumps(fixture, indent=1, ensure_ascii=False) + "\n"


REL_TOLERANCE = 1e-9
"""Relative tolerance for non-integer numbers, as in `web/tests/bridgeFixtures.ts` (UISpec.md 8)."""


def compare_json(expected: object, actual: object, where: str = "result") -> list[str]:
    """Compare two decoded JSON values under the fixtures' rules, as `compareJson` in the web tests.

    Integers, strings, booleans and None must be equal; non-integer numbers may differ by
    `REL_TOLERANCE` relative, since the last bits of a float can differ between machines (NumPy
    picks different SIMD code for different CPUs).

    Parameters
    ----------
    expected : object
        The fixture value (dicts, lists, str, int, float, bool or None).
    actual : object
        The value to check, of the same shape.
    where : str
        Path of these values, for the messages.

    Returns
    -------
    list[str]
        One message per mismatch; empty if the values match.
    """
    def is_number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    if is_number(expected) and is_number(actual):
        if isinstance(expected, int) and isinstance(actual, int):
            return [] if expected == actual else [f"{where}: {expected} != {actual}"]
        if expected == actual:
            return []
        relative = abs(expected - actual) / max(abs(expected), abs(actual))
        return [] if relative <= REL_TOLERANCE else [f"{where}: {expected} != {actual} (relative {relative})"]
    if isinstance(expected, list) and isinstance(actual, list):
        mismatches = [] if len(expected) == len(actual) else [f"{where}: length {len(expected)} != {len(actual)}"]
        for i, (e, a) in enumerate(zip(expected, actual)):
            mismatches += compare_json(e, a, f"{where}[{i}]")
        return mismatches
    if isinstance(expected, dict) and isinstance(actual, dict):
        mismatches = []
        for key in expected.keys() | actual.keys():
            if key not in expected or key not in actual:
                mismatches.append(f"{where}.{key}: present on one side only")
            else:
                mismatches += compare_json(expected[key], actual[key], f"{where}.{key}")
        return mismatches
    return [] if expected == actual and type(expected) is type(actual) else [f"{where}: {expected!r} != {actual!r}"]


def write_all() -> list[Path]:
    """(Re)write every fixture file.

    Returns
    -------
    list[pathlib.Path]
        The files written.
    """
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    written = []
    for name in SCENARIOS:
        path = FIXTURE_DIR / f"{name}.json"
        path.write_text(fixture_text(generate(name)), encoding="utf-8", newline="\n")
        written.append(path)
    return written


if __name__ == "__main__":
    for path in write_all():
        print(f"Wrote {path} ({path.stat().st_size} bytes).")
