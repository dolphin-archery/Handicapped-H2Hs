"""Bridge between the browser UI and the h2h core: the event document and its replay.

UISpec.md section 5. Pure functions only: no Flask, no module-level mutable state, no file or
network access. The UI holds the event document below as the single source of truth and Python
keeps nothing between calls: whenever an `Event` is needed it is rebuilt from the document by
replaying the stored scores (`rebuild_event`). The commands of UISpec.md 5.4 return the
envelope `{"ok": True, "data": ...}` or `{"ok": False, "error": {"code": ..., "message": ...}}`;
`call` is the one entry point the browser uses, taking and returning JSON text. Commands that
change the document return a new one (`data["document"]`) and leave their input untouched; they
never set `revision` or `updated_at`, which belong to the storage layer (decision D12).

Form values (Stage 1, Stage 2, scores, the calculator) are read the way the Flask routes read
their form fields, as text or numbers, so every error message is the existing one. Values for
display (scores, percentiles, handicaps, winners) are returned as the text the Flask templates
showed, so the UI never formats a number itself.

The event document, schema version 4 (JSON, snake_case keys), here a round robin of archers::

    {"schema_version": 4, "format": "round_robin", "id": str, "name": str, "created_at": ISO-8601, "updated_at": ISO-8601,
     "revision": int, "status": "setup" | "running" | "complete",
     "setup": {"stage": 0 to 3 (furthest stage completed), "competitors": "individual" | "team",
               "team_size": int | None, "n_archers": int,
               "total_arrows": int, "n_pass": int, "setup_mode": "simple" | "advanced",
               "shoot_byes": bool, "target": {"round": str} | {"distance_key": str, "face_cm": int},
               "update_handicaps": bool, "n_lookback": int | None, "start_weight": int | None},
     "archers": [{"name": str, "bowstyle": str, "handicap": float,
                  "target": None | {"distance_key": str, "face_cm": int, "face_type": str}}],
     "assignment": [index into "archers" for each schedule position] | None,
     "scores": {"<pass>": {"<match>": {"scores": {"<position>": int}, "closest": int | None}}},
     "current_pass": int}

After the Stage 3 draw the event's archer indices are schedule positions: position `p` is
`archers[assignment[p]]`, and the score keys and `closest` use positions. The schedule is not
stored; `schedule_for` rebuilds it deterministically. Only inputs are stored, never results.

Schema version 2 (Feedback 8) stores a simple-setup target as an archeryutils round codename,
`{"round": "portsmouth"}`. Version 1 stored a distance and a face size; a version 1 document is
read as version 2 with its target unchanged, which version 2 still accepts, so an event set up
before Feedback 8 computes exactly as it did (AISpec.md Assumption 60).

Schema version 3 (Feedback 10) adds `format`, "round_robin" or "single_match" (AISpec.md 5.9); a
version 1 or 2 document is read as a round robin. A single match document is::

    {"schema_version": 4, "format": "single_match", "id": str, "name": str, "created_at": ISO-8601,
     "updated_at": ISO-8601, "revision": int, "status": "setup" | "running" | "complete",
     "setup": {"stage": 0 to 2, "competitors": "individual" | "team", "team_size": int | None,
               "setup_mode": "simple" | "advanced", "target": as above,
               "match": None (before Stage 1) | {"system": "sets" | "cumulative",
               "arrows_per_end": int, "set_points_to_win": int | None, "n_ends": int | None}},
     "archers": [the two competitors, as above] (empty before Stage 2),
     "series": [{"handicap_mode": "start" | "same" | "updated",
                 "ends": [{"0": int, "1": int}],
                 "shoot_off": None | {"scores": {"0": int, "1": int}, "closest": 0 | 1 | None}}]}

`series` is empty before Stage 2 and then holds one entry per match (the first "start"). Stage 2
starts the first match, so `status` is "setup" below stage 2, "complete" while the latest match is
decided and "running" otherwise (a rematch makes it running again). Only inputs are stored: a
rematch's handicaps are derived on replay (`rebuild_series`) from the previous match.

Schema version 4 (Feedback 11, teams; AISpec.md 5.11) adds `setup.competitors` ("individual" or
"team") and `setup.team_size` (2 to 6 for teams, else None) to both formats; a version 1, 2 or 3
document is read as version 4 with `individual` and nothing else changed. A team document has
`teams` in place of `archers`::

    "teams": [{"name": str, "members": [an archer entry as above, `team_size` of them]}]

The competitors at "positions", in the draw, in `assignment`, in the scores, in `closest` and in
the views are then teams, and every view command reports `competitors` ("individual" or "team")
beside its data. In a team round robin `setup.n_archers` is the number of teams and `setup.n_pass`
is the arrows per archer per pass `k`: a team's pass is `team_size * k` arrows and `total_arrows`
counts the whole team's arrows, so `team_size * k` must divide it. A team has no handicap per pass,
to date, per end or per match, and no handicap updating (Assumption 77), so team views and
exports leave those fields out.
"""

from __future__ import annotations

import base64
import copy
import json
import math
import random
from dataclasses import asdict
from datetime import datetime

from . import chart_data, exports, match_outputs, outputs, stats
from .draw import draw_assignment
from .models import (
    ADVANCED_FACE_SIZES_CM,
    DEFAULT_CALCULATOR_ROUND,
    DEFAULT_FACE_TYPE,
    DEFAULT_N_LOOKBACK,
    DEFAULT_SIMPLE_ROUND,
    DEFAULT_TARGET_SETUP,
    DEFAULT_TEAM_SIZE,
    FACE_TYPES,
    INDOOR,
    MAX_HANDICAP,
    MAX_TEAM_SIZE,
    MIN_HANDICAP,
    MIN_TEAM_SIZE,
    OUTDOOR,
    STANDARD_FACE_SIZES_CM,
    Archer,
    Bowstyle,
    Event,
    RoundSetup,
    TargetSetup,
    Team,
    calculator_round,
    calculator_rounds,
    default_team_arrows,
    distance_option_groups,
    nearest_team_arrows,
    simple_round_arrows,
    simple_round_groups,
    team_arrow_options,
)
from .rotation import Rotation, build_schedule, build_sit_out_schedule
from .single_match import (
    CUMULATIVE,
    DEFAULT_ARROWS_PER_END,
    DEFAULT_N_ENDS,
    DEFAULT_SET_POINTS_TO_WIN,
    MAX_MATCH_LENGTH,
    MIN_MATCH_LENGTH,
    REMATCH_MODES,
    SAME,
    SETS,
    SHOOT_OFF_TIE_MESSAGE,
    START,
    TEAM_DEFAULT_ARROWS_PER_END,
    TEAM_DEFAULT_N_ENDS,
    TEAM_DEFAULT_SET_POINTS_TO_WIN,
    TEAM_SHOOT_OFF_TIE_MESSAGE,
    MatchSettings,
    MatchStateError,
    Series,
)

SCHEMA_VERSION = 4
# The versions `validate_document` reads (and migrates to `SCHEMA_VERSION`).
READABLE_SCHEMA_VERSIONS = (1, 2, 3, 4)

# Who competes (AISpec.md 5.11). A document before version 4 has no such setting and is individual.
INDIVIDUAL = "individual"
TEAM = "team"
COMPETITOR_KINDS = (INDIVIDUAL, TEAM)

# Event formats (AISpec.md 5.9). A version 1 or 2 document has none and is a round robin.
ROUND_ROBIN = "round_robin"
SINGLE_MATCH = "single_match"
FORMATS = (ROUND_ROBIN, SINGLE_MATCH)

# Stage 1 defaults, as the Flask app's form and `SessionState` start.
DEFAULT_N_ARCHERS = 4
DEFAULT_TOTAL_ARROWS = 60
DEFAULT_N_PASS = 12
DEFAULT_EVENT_NAME = "New event"

# Event status values (UISpec.md section 5.2, decision D11).
SETUP = "setup"
RUNNING = "running"
COMPLETE = "complete"

# Setup modes, as `h2h.state` names them (the bridge does not import the Flask-era state).
SIMPLE = "simple"
ADVANCED = "advanced"

# Export kinds of a single match event (the others belong to a round robin).
MATCH_EXPORT_KINDS = ("match_results_csv", "match_report_pdf")

# Error codes of the envelope (UISpec.md section 5.1).
VALIDATION = "validation"
TIEBREAK_REQUIRED = "tiebreak_required"
STATE = "state"
INTERNAL = "internal"

# Messages for actions the current state does not allow (the first three are SessionState's).
STAGE1_FIRST = "Stage 1 must be completed before Stage 2."
STAGE2_FIRST = "Stage 2 must be completed before pairings can be drawn."
STAGE1_BEFORE_START = "Stage 1 must be completed before the event can start."
ALREADY_STARTED = "The event has started, so its setup can no longer be changed."
NOT_STARTED = "The event has not started yet: confirm the pairings at Stage 3 first."
NOT_ROUND_ROBIN = "This action is only for round robin events."
NOT_SINGLE_MATCH = "This action is only for single match events."
MATCH_NOT_STARTED = "The match has not started yet: enter the competitors at Stage 2 first."
# The Flask match page's message when a save is refused for a tie.
TIEBREAK_MESSAGE = (
    "Percentile and score are tied. Tick which archer's arrow was closest "
    "to the middle, then save again."
)
TEAM_TIEBREAK_MESSAGE = (
    "Percentile and score are tied. Tick which team's arrow was closest "
    "to the middle, then save again."
)

_SETUP_KEYS = (
    "stage",
    "n_archers",
    "total_arrows",
    "n_pass",
    "setup_mode",
    "shoot_byes",
    "target",
    "update_handicaps",
    "n_lookback",
    "start_weight",
)
_COMPETITOR_KEYS = ("competitors", "team_size")  # the setup keys added in version 4
_MATCH_SETUP_KEYS = ("stage", "setup_mode", "target", "match")
# The document keys other than the competitors' list, which is "archers" or "teams" (`_entry_key`).
_MATCH_DOCUMENT_KEYS = (
    "schema_version",
    "format",
    "id",
    "name",
    "created_at",
    "updated_at",
    "revision",
    "status",
    "setup",
    "series",
)
_DOCUMENT_KEYS = (
    "schema_version",
    "id",
    "name",
    "created_at",
    "updated_at",
    "revision",
    "status",
    "setup",
    "assignment",
    "scores",
    "current_pass",
)


class DocumentError(ValueError):
    """An event document that does not follow the schema."""


def _ok(data: object) -> dict:
    """The success envelope.

    Parameters
    ----------
    data : object
        The JSON-serialisable result.

    Returns
    -------
    dict
        `{"ok": True, "data": data}`.
    """
    return {"ok": True, "data": data}


def _error(code: str, message: str) -> dict:
    """The failure envelope.

    Parameters
    ----------
    code : str
        One of the error codes of UISpec.md section 5.1, e.g. `VALIDATION`.
    message : str
        Text to show the user.

    Returns
    -------
    dict
        `{"ok": False, "error": {"code": code, "message": message}}`.
    """
    return {"ok": False, "error": {"code": code, "message": message}}


def schedule_for(setup: dict) -> list[Rotation]:
    """Rebuild the rotation schedule from a document's setup, as Stage 1 builds it.

    Parameters
    ----------
    setup : dict
        A valid document `setup` (uses `n_archers`, `total_arrows`, `n_pass`, `shoot_byes` and,
        for teams, `team_size`).

    Returns
    -------
    list[h2h.rotation.Rotation]
        `build_sit_out_schedule` for an odd number of archers (teams) who do not shoot byes,
        otherwise `build_schedule`, over `total_arrows // pass_arrows` passes per archer (team),
        a pass being `n_pass` arrows, or `team_size * n_pass` for a team.
    """
    pass_arrows = setup["n_pass"] * (setup["team_size"] if setup.get("competitors") == TEAM else 1)
    passes_per_archer = setup["total_arrows"] // pass_arrows
    if setup["n_archers"] % 2 == 1 and not setup["shoot_byes"]:
        return build_sit_out_schedule(setup["n_archers"], passes_per_archer)
    return build_schedule(setup["n_archers"], passes_per_archer)


def shared_target(target: dict) -> TargetSetup | RoundSetup:
    """The simple-setup target a document's `setup.target` describes.

    Parameters
    ----------
    target : dict
        `{"round": codename}` (schema 2) or `{"distance_key", "face_cm"}` (an event set up
        before Feedback 8, AISpec.md Assumption 60).

    Returns
    -------
    h2h.models.RoundSetup | h2h.models.TargetSetup
        The round, or the legacy distance and face size.

    Raises
    ------
    ValueError
        If the round is not one simple setup offers, or the distance or face size is not a
        standard option (the core's message).
    """
    if "round" in target:
        return RoundSetup(target["round"])
    return TargetSetup.parse(target["distance_key"], target["face_cm"])


def _archer(entry: dict) -> Archer:
    """Build an `Archer` from a document `archers` entry.

    Parameters
    ----------
    entry : dict
        `{"name", "bowstyle", "handicap", "target"}`, `target` being None (simple setup) or
        `{"distance_key", "face_cm", "face_type"}` (advanced setup).

    Returns
    -------
    h2h.models.Archer
        The archer, with their own target setup in advanced setup.
    """
    target = entry["target"]
    target_setup = None
    if target is not None:
        target_setup = TargetSetup.parse_advanced(
            target["distance_key"], target["face_cm"], target["face_type"]
        )
    return Archer(
        name=entry["name"],
        handicap=float(entry["handicap"]),
        bowstyle=Bowstyle(entry["bowstyle"]),
        target_setup=target_setup,
    )


def _team(entry: dict) -> Team:
    """Build a `Team` from a document `teams` entry.

    Parameters
    ----------
    entry : dict
        `{"name", "members": [an `archers` entry, ...]}`.

    Returns
    -------
    h2h.models.Team
        The team.
    """
    return Team(entry["name"], [_archer(member) for member in entry["members"]])


def _entry_key(setup: dict) -> str:
    """str: the document key that holds the competitors: "teams" for teams, else "archers"."""
    return "teams" if setup.get("competitors") == TEAM else "archers"


def _entered(doc: dict) -> list[Archer] | list[Team]:
    """The competitors of a document, in entry order, as model objects (archers or teams)."""
    build = _team if _kind(doc) == TEAM else _archer
    return [build(entry) for entry in doc[_entry_key(doc["setup"])]]


def _with_entries(doc: dict, entries: list) -> dict:
    """A copy of a document whose `archers`/`teams` key (named by its setup) holds `entries`, in the
    same position in the document (a document keeps its key order when the competitors change)."""
    key = _entry_key(doc["setup"])
    renamed = {key if name in ("archers", "teams") else name: value for name, value in doc.items()}
    renamed[key] = entries
    return renamed


def _kind(doc: dict) -> str:
    """str: "individual" or "team", what a document's competitors are (reported by every view)."""
    return doc["setup"].get("competitors", INDIVIDUAL)


def _with_kind(doc: dict, data: dict) -> dict:
    """A command's data with `competitors` (see `_kind`) added first, as every view command reports it."""
    return {"competitors": _kind(doc), **data}


def rebuild_event(doc: dict) -> Event:
    """Build the `Event` a document describes by replaying its stored scores (UISpec.md 5.3).

    The schedule and the event are built from `setup`, `archers` and `assignment`; then each
    pass from the first to `current_pass` has its stored matches recorded in match order, and
    the event advances past every pass before the current one. This reproduces the event the
    scores were entered into, because a pass's handicaps depend only on earlier passes.

    Parameters
    ----------
    doc : dict
        A valid event document (see the module docstring) whose Stage 2 is complete. In a team
        event the `Event` holds teams and `n_pass` is the arrows per archer.

    Returns
    -------
    h2h.models.Event
        The event at `current_pass`, with every stored score recorded.

    Raises
    ------
    ValueError
        If Stage 2 has not been completed (there is no assignment yet), or the core rejects a
        stored score or an advance (the core's own message; `h2h.stats.TieBreakRequired` for
        a tie stored without a closest archer).
    """
    if doc["assignment"] is None:
        msg = "Stage 2 must be completed before the event can be built."
        raise ValueError(msg)
    setup = doc["setup"]
    entered = _entered(doc)
    shared_setup = None if setup["setup_mode"] == ADVANCED else shared_target(setup["target"])
    event = Event(
        [entered[i] for i in doc["assignment"]],
        setup["n_pass"],
        shared_setup,
        schedule_for(setup),
        update_handicaps=setup["update_handicaps"],
        n_lookback=setup["n_lookback"],
        start_weight=setup["start_weight"],
    )
    for pass_index in range(doc["current_pass"] + 1):
        stored = doc["scores"].get(str(pass_index), {})
        for match_key in sorted(stored, key=int):
            match = stored[match_key]
            scores = {int(position): score for position, score in match["scores"].items()}
            event.record_match(scores, closest=match["closest"])
        if pass_index < doc["current_pass"]:
            event.advance()
    return event


def rebuild_series(doc: dict) -> Series:
    """Build the `Series` a single match document describes by replaying its stored scores.

    The first match uses the archers' own handicaps; each later match is started with
    `Series.rematch` in its stored mode, so a rematch's handicaps are derived from the previous
    match, never stored. Then each match's sets or ends and shoot-off are recorded in order.

    Parameters
    ----------
    doc : dict
        A valid single match document whose Stage 2 is complete.

    Returns
    -------
    h2h.single_match.Series
        The series with every stored score recorded.

    Raises
    ------
    ValueError
        If Stage 2 has not been completed, or the core rejects a stored score, a rematch or a
        shoot-off (the core's own message; `h2h.stats.TieBreakRequired` for a tied shoot-off
        stored without `closest`).
    """
    setup = doc["setup"]
    if setup["stage"] < 2:
        msg = "Stage 2 must be completed before the match can be built."
        raise ValueError(msg)
    entered = _entered(doc)
    shared_setup = None if setup["setup_mode"] == ADVANCED else shared_target(setup["target"])
    series = Series(MatchSettings(**setup["match"]), entered, shared_setup)
    for k, stored in enumerate(doc["series"]):
        if k > 0:
            series.rematch(stored["handicap_mode"])
        match = series.current
        for end in stored["ends"]:
            match.record_end([end["0"], end["1"]])
        shoot_off = stored["shoot_off"]
        if shoot_off is not None:
            match.record_shoot_off([shoot_off["scores"]["0"], shoot_off["scores"]["1"]], shoot_off["closest"])
    return series


# --- Validation (UISpec.md 5.4 `validate_document`, section 6 rules 7 and 9) -----------------


def _fields(value: object, where: str, keys: tuple[str, ...]) -> dict:
    """Check a value is an object with every one of `keys`.

    Parameters
    ----------
    value : object
        The value to check.
    where : str
        Its name for messages, e.g. "setup".
    keys : tuple[str, ...]
        The keys it must have (others are ignored).

    Returns
    -------
    dict
        `value`, unchanged.

    Raises
    ------
    DocumentError
        If it is not a dict or a key is missing.
    """
    if not isinstance(value, dict):
        msg = f"{where} must be an object."
        raise DocumentError(msg)
    missing = [key for key in keys if key not in value]
    if missing:
        msg = f"{where} is missing {', '.join(missing)}."
        raise DocumentError(msg)
    return value


def _whole(value: object, where: str, minimum: int) -> int:
    """Check a value is a whole number (a JSON integer, not a boolean) of at least `minimum`.

    Parameters
    ----------
    value : object
        The value to check.
    where : str
        Its name for messages, e.g. "setup.n_pass".
    minimum : int
        The smallest allowed value.

    Returns
    -------
    int
        `value`, unchanged.

    Raises
    ------
    DocumentError
        If it is not an int, or is below `minimum`.
    """
    if type(value) is not int or value < minimum:
        msg = f"{where} must be a whole number of at least {minimum}."
        raise DocumentError(msg)
    return value


def _flag(value: object, where: str) -> bool:
    """Check a value is a boolean.

    Parameters
    ----------
    value : object
        The value to check.
    where : str
        Its name for messages.

    Returns
    -------
    bool
        `value`, unchanged.

    Raises
    ------
    DocumentError
        If it is not a bool.
    """
    if type(value) is not bool:
        msg = f"{where} must be true or false."
        raise DocumentError(msg)
    return value


def _text(value: object, where: str, allow_blank: bool = False) -> str:
    """Check a value is a string (and not blank, unless allowed).

    Parameters
    ----------
    value : object
        The value to check.
    where : str
        Its name for messages.
    allow_blank : bool, default=False
        Whether an empty or all-whitespace string is accepted.

    Returns
    -------
    str
        `value`, unchanged.

    Raises
    ------
    DocumentError
        If it is not a str, or is blank when that is not allowed.
    """
    if not isinstance(value, str) or (not allow_blank and not value.strip()):
        msg = f"{where} must be {'text' if allow_blank else 'non-empty text'}."
        raise DocumentError(msg)
    return value


def _timestamp(value: object, where: str) -> str:
    """Check a value is an ISO-8601 date and time.

    Parameters
    ----------
    value : object
        The value to check, e.g. "2026-10-04T15:30:12.345Z".
    where : str
        Its name for messages.

    Returns
    -------
    str
        `value`, unchanged.

    Raises
    ------
    DocumentError
        If it is not a string `datetime.fromisoformat` accepts.
    """
    try:
        datetime.fromisoformat(_text(value, where))
    except ValueError:
        msg = f"{where} must be an ISO-8601 date and time."
        raise DocumentError(msg) from None
    return value


def _index_key(key: object, where: str) -> int:
    """Check an object key is a whole number written plainly ("0", "12"; not "01" or "-1").

    Parameters
    ----------
    key : object
        The key.
    where : str
        Where it was found, for messages.

    Returns
    -------
    int
        The number.

    Raises
    ------
    DocumentError
        If it is not such a string.
    """
    if not (isinstance(key, str) and key.isdecimal() and key.isascii() and str(int(key)) == key):
        msg = f"{where} has a key {key!r} that is not a whole number."
        raise DocumentError(msg)
    return int(key)


def _checked_target(raw: object) -> dict:
    """Validate a document's simple-setup target and return a clean copy.

    Parameters
    ----------
    raw : object
        The untrusted `setup.target`: `{"round": codename}` or `{"distance_key", "face_cm"}`.

    Returns
    -------
    dict
        The target with exactly its keys.

    Raises
    ------
    DocumentError
        If a field is missing or of the wrong type.
    ValueError
        If the round, distance or face size is not an offered option (the core's message).
    """
    if isinstance(raw, dict) and "round" in raw:
        target = {"round": _text(raw["round"], "setup.target.round")}
    else:
        found = _fields(raw, "setup.target", ("distance_key", "face_cm"))
        target = {
            "distance_key": _text(found["distance_key"], "setup.target.distance_key"),
            "face_cm": _whole(found["face_cm"], "setup.target.face_cm", 1),
        }
    shared_target(target)
    return target


def _checked_competitors(raw: dict, version: int, where: str = "setup") -> tuple[str, int | None]:
    """Validate who competes (`competitors` and `team_size`) and return them.

    Parameters
    ----------
    raw : dict
        The untrusted setup object.
    version : int
        The document's schema version; before 4 the keys do not exist and the setup is individual.
    where : str, default="setup"
        Its name for messages.

    Returns
    -------
    tuple[str, int | None]
        `("individual", None)` or `("team", size)`.

    Raises
    ------
    DocumentError
        If `competitors` is not "individual" or "team", a team size is not a whole number from 2 to
        6, or an individual setup has a team size.
    """
    if version < 4:
        return INDIVIDUAL, None
    found = _fields(raw, where, _COMPETITOR_KEYS)
    if found["competitors"] not in COMPETITOR_KINDS:
        msg = f"{where}.competitors must be 'individual' or 'team'."
        raise DocumentError(msg)
    if found["competitors"] == INDIVIDUAL:
        if found["team_size"] is not None:
            msg = f"{where}.team_size must be null for individuals."
            raise DocumentError(msg)
        return INDIVIDUAL, None
    size = _whole(found["team_size"], f"{where}.team_size", MIN_TEAM_SIZE)
    if size > MAX_TEAM_SIZE:
        msg = f"{where}.team_size must be from {MIN_TEAM_SIZE} to {MAX_TEAM_SIZE}."
        raise DocumentError(msg)
    return TEAM, size


def _checked_setup(raw: object, version: int = SCHEMA_VERSION) -> dict:
    """Validate a document's `setup` and return a clean copy.

    Parameters
    ----------
    raw : object
        The untrusted `setup` value.
    version : int, default=4
        The document's schema version (before 4 there is no `competitors`: individual).

    Returns
    -------
    dict
        The setup with exactly the schema's keys, in schema order.

    Raises
    ------
    DocumentError
        If any field is missing, of the wrong type, or inconsistent (for example arrows per
        pass not dividing total arrows, a team pass not dividing it, or handicap updating
        outside advanced setup or for teams).
    ValueError
        If the shared target is not one of the offered rounds or standard options (the core's
        message).
    """
    setup = _fields(raw, "setup", _SETUP_KEYS)
    stage = _whole(setup["stage"], "setup.stage", 0)
    if stage > 3:
        msg = "setup.stage must be 0, 1, 2 or 3."
        raise DocumentError(msg)
    competitors, team_size = _checked_competitors(raw, version)
    n_pass = _whole(setup["n_pass"], "setup.n_pass", 1)
    total_arrows = _whole(setup["total_arrows"], "setup.total_arrows", 1)
    if total_arrows % n_pass != 0:
        msg = f"setup.n_pass ({n_pass}) must evenly divide setup.total_arrows ({total_arrows})."
        raise DocumentError(msg)
    if competitors == TEAM and total_arrows % (team_size * n_pass) != 0:
        msg = (
            f"setup.team_size * setup.n_pass ({team_size} * {n_pass}) must evenly divide "
            f"setup.total_arrows ({total_arrows})."
        )
        raise DocumentError(msg)
    if setup["setup_mode"] not in (SIMPLE, ADVANCED):
        msg = "setup.setup_mode must be 'simple' or 'advanced'."
        raise DocumentError(msg)
    target = _checked_target(setup["target"])
    updating = _flag(setup["update_handicaps"], "setup.update_handicaps")
    if updating and (setup["setup_mode"] != ADVANCED or stage < 2):
        msg = "setup.update_handicaps can only be true in advanced setup once Stage 2 is complete."
        raise DocumentError(msg)
    if updating and competitors == TEAM:
        msg = "setup.update_handicaps must be false for teams."
        raise DocumentError(msg)
    for key in ("n_lookback", "start_weight"):
        if updating:
            _whole(setup[key], f"setup.{key}", 1)
        elif setup[key] is not None:
            msg = f"setup.{key} must be null when handicaps are not updated."
            raise DocumentError(msg)
    return {
        "stage": stage,
        "competitors": competitors,
        "team_size": team_size,
        "n_archers": _whole(setup["n_archers"], "setup.n_archers", 2),
        "total_arrows": total_arrows,
        "n_pass": n_pass,
        "setup_mode": setup["setup_mode"],
        "shoot_byes": _flag(setup["shoot_byes"], "setup.shoot_byes"),
        "target": target,
        "update_handicaps": updating,
        "n_lookback": setup["n_lookback"],
        "start_weight": setup["start_weight"],
    }


def _checked_archer(raw: object, where: str, advanced: bool) -> dict:
    """Validate one document `archers` entry and return a clean copy.

    Parameters
    ----------
    raw : object
        The untrusted entry.
    where : str
        Its name for messages, e.g. "archers[2]".
    advanced : bool
        Whether the event uses advanced setup (each archer then needs their own target).

    Returns
    -------
    dict
        `{"name", "bowstyle", "handicap" (as a float), "target"}`.

    Raises
    ------
    DocumentError
        If a field is missing or invalid.
    ValueError
        If an advanced target is not one of the offered options (the core's message).
    """
    entry = _fields(raw, where, ("name", "bowstyle", "handicap", "target"))
    if entry["bowstyle"] not in {b.value for b in Bowstyle}:
        msg = f"{where}.bowstyle must be one of {', '.join(b.value for b in Bowstyle)}."
        raise DocumentError(msg)
    handicap = entry["handicap"]
    if (
        type(handicap) not in (int, float)
        or not math.isfinite(handicap)
        or not MIN_HANDICAP <= handicap <= MAX_HANDICAP
    ):
        msg = f"{where}.handicap must be a number between {MIN_HANDICAP} and {MAX_HANDICAP}."
        raise DocumentError(msg)
    target = None
    if advanced:
        found = _fields(entry["target"], f"{where}.target", ("distance_key", "face_cm", "face_type"))
        target = {
            "distance_key": _text(found["distance_key"], f"{where}.target.distance_key"),
            "face_cm": _whole(found["face_cm"], f"{where}.target.face_cm", 1),
            "face_type": _text(found["face_type"], f"{where}.target.face_type"),
        }
        TargetSetup.parse_advanced(target["distance_key"], target["face_cm"], target["face_type"])
    elif entry["target"] is not None:
        msg = f"{where}.target must be null in simple setup."
        raise DocumentError(msg)
    return {
        "name": _text(entry["name"], f"{where}.name"),
        "bowstyle": entry["bowstyle"],
        "handicap": float(handicap),
        "target": target,
    }


def _checked_team(raw: object, where: str, advanced: bool, team_size: int) -> dict:
    """Validate one document `teams` entry and return a clean copy.

    Parameters
    ----------
    raw : object
        The untrusted entry.
    where : str
        Its name for messages, e.g. "teams[1]".
    advanced : bool
        Whether the event uses advanced setup (each member then needs their own target).
    team_size : int
        The members every team must have.

    Returns
    -------
    dict
        `{"name", "members": [archer entries as `_checked_archer` returns them]}`.

    Raises
    ------
    DocumentError
        If a field is missing or invalid, or the team does not have `team_size` members.
    """
    entry = _fields(raw, where, ("name", "members"))
    members = entry["members"]
    if not isinstance(members, list) or len(members) != team_size:
        msg = f"{where}.members must have {team_size} entries."
        raise DocumentError(msg)
    return {
        "name": _text(entry["name"], f"{where}.name"),
        "members": [_checked_archer(m, f"{where}.members[{j}]", advanced) for j, m in enumerate(members)],
    }


def _checked_competitors_list(doc: dict, setup: dict, expected: int, advanced: bool) -> list[dict]:
    """Validate a document's `archers` or `teams` list once Stage 2 is complete.

    Parameters
    ----------
    doc : dict
        The untrusted document (it must have the list `_entry_key(setup)` names).
    setup : dict
        The document's clean setup.
    expected : int
        How many competitors it must have.
    advanced : bool
        Whether the event uses advanced setup.

    Returns
    -------
    list[dict]
        Clean `archers` or `teams` entries.

    Raises
    ------
    DocumentError
        If the list is missing, of the wrong length or malformed.
    """
    key = _entry_key(setup)
    found = _fields(doc, "The document", (key,))[key]
    if not isinstance(found, list):
        msg = f"{key} must be a list."
        raise DocumentError(msg)
    if len(found) != expected:
        msg = f"{key} must have {expected} entries, got {len(found)}."
        raise DocumentError(msg)
    if setup["competitors"] == TEAM:
        return [_checked_team(t, f"teams[{i}]", advanced, setup["team_size"]) for i, t in enumerate(found)]
    return [_checked_archer(a, f"archers[{i}]", advanced) for i, a in enumerate(found)]


def _checked_scores(raw: object, schedule: list[Rotation], current_pass: int) -> dict:
    """Validate a document's `scores` structure against the schedule and return a clean copy.

    Only the structure is checked here (which passes, matches and archers); the score values
    themselves are checked by replaying them through the core (`rebuild_event`).

    Parameters
    ----------
    raw : object
        The untrusted `scores` value.
    schedule : list[h2h.rotation.Rotation]
        The event's schedule.
    current_pass : int
        The pass being shot; no later pass may have scores.

    Returns
    -------
    dict
        The scores with keys in numeric order.

    Raises
    ------
    DocumentError
        If a pass or match does not exist (yet), a match's scores are not for exactly that
        match's archers, a score is not a number, or `closest` is not one of a pair's archers.
    """
    if not isinstance(raw, dict):
        msg = "scores must be an object."
        raise DocumentError(msg)
    clean = {}
    for pass_key in sorted(raw, key=lambda k: _index_key(k, "scores")):
        pass_index = int(pass_key)
        if pass_index > current_pass:
            msg = f"scores has pass {pass_index + 1}, after the current pass {current_pass + 1}."
            raise DocumentError(msg)
        matches = raw[pass_key]
        if not isinstance(matches, dict):
            msg = f"scores[{pass_key}] must be an object."
            raise DocumentError(msg)
        clean_pass = {}
        for match_key in sorted(matches, key=lambda k: _index_key(k, f"scores[{pass_key}]")):
            where = f"scores[{pass_key}][{match_key}]"
            schedule_matches = schedule[pass_index].matches
            if int(match_key) >= len(schedule_matches):
                msg = f"{where} is not a match of pass {pass_index + 1}."
                raise DocumentError(msg)
            entry = _fields(matches[match_key], where, ("scores", "closest"))
            match_archers = [p for p in schedule_matches[int(match_key)] if p is not None]
            scores = _fields(entry["scores"], f"{where}.scores", ())
            if sorted(_index_key(k, f"{where}.scores") for k in scores) != sorted(match_archers):
                msg = f"{where}.scores must be for archers {sorted(match_archers)} exactly."
                raise DocumentError(msg)
            for key, score in scores.items():
                if type(score) not in (int, float):
                    msg = f"{where}.scores[{key}] must be a number."
                    raise DocumentError(msg)
            closest = entry["closest"]
            if closest is not None and (
                len(match_archers) < 2 or type(closest) is not int or closest not in match_archers
            ):
                msg = f"{where}.closest must be null or one of the two archers in the match."
                raise DocumentError(msg)
            clean_pass[match_key] = {
                "scores": {key: scores[key] for key in sorted(scores, key=int)},
                "closest": closest,
            }
        clean[pass_key] = clean_pass
    return clean


def _checked_document(raw: object) -> dict:
    """Validate the structure of an untrusted event document and return a clean copy.

    Parameters
    ----------
    raw : object
        The decoded JSON value (from storage or an imported backup).

    Returns
    -------
    dict
        A new document with exactly the schema's keys; unknown keys are dropped. The stored
        scores are not yet replayed.

    Raises
    ------
    DocumentError
        If the document is not a schema version 1 to 4 document or its parts are inconsistent.
        A version 1 or 2 document is returned as version 4 with `format` "round_robin", and a
        version 1 to 3 document with `competitors` "individual" (nothing else changes).
    ValueError
        If a target is not one of the offered options (the core's message).
    """
    doc = _fields(raw, "The document", ("schema_version",))
    version = doc["schema_version"]
    if version not in READABLE_SCHEMA_VERSIONS or type(version) is not int:
        msg = f"schema version {version!r} is not supported (this app reads versions 1 to {SCHEMA_VERSION})."
        raise DocumentError(msg)
    if version >= 3:
        document_format = _fields(doc, "The document", ("format",))["format"]
        if document_format not in FORMATS:
            msg = f"format must be 'round_robin' or 'single_match', got {document_format!r}."
            raise DocumentError(msg)
        if document_format == SINGLE_MATCH:
            return _checked_match_document(doc)
    _fields(doc, "The document", _DOCUMENT_KEYS)
    setup = _checked_setup(doc["setup"], version)
    if version == 1 and "round" in setup["target"]:
        msg = "setup.target.round needs schema version 2."
        raise DocumentError(msg)
    stage = setup["stage"]

    status = doc["status"]
    if status not in (SETUP, RUNNING, COMPLETE):
        msg = "status must be 'setup', 'running' or 'complete'."
        raise DocumentError(msg)
    if (status == SETUP) != (stage < 3):
        msg = "status must be 'setup' before Stage 3 is confirmed, and not after."
        raise DocumentError(msg)

    key = _entry_key(setup)
    archers = _fields(doc, "The document", (key,))[key]
    assignment = doc["assignment"]
    if not isinstance(archers, list):
        msg = f"{key} must be a list."
        raise DocumentError(msg)
    if stage < 2:
        if archers or assignment is not None:
            msg = f"{key} must be empty and assignment null before Stage 2 is complete."
            raise DocumentError(msg)
    else:
        archers = _checked_competitors_list(doc, setup, setup["n_archers"], setup["setup_mode"] == ADVANCED)
        if (
            not isinstance(assignment, list)
            or any(type(i) is not int for i in assignment)
            or sorted(assignment) != list(range(setup["n_archers"]))
        ):
            msg = f"assignment must list each of 0 to {setup['n_archers'] - 1} once."
            raise DocumentError(msg)
        assignment = list(assignment)

    current_pass = _whole(doc["current_pass"], "current_pass", 0)
    if status == SETUP:
        if current_pass != 0 or doc["scores"] != {}:
            msg = "scores must be empty and current_pass 0 before the event starts."
            raise DocumentError(msg)
        scores = {}
    else:
        schedule = schedule_for(setup)
        if current_pass >= len(schedule):
            msg = f"current_pass must be below the number of passes ({len(schedule)})."
            raise DocumentError(msg)
        scores = _checked_scores(doc["scores"], schedule, current_pass)

    return {
        "schema_version": SCHEMA_VERSION,
        "format": ROUND_ROBIN,
        "id": _text(doc["id"], "id"),
        "name": _text(doc["name"], "name", allow_blank=True),
        "created_at": _timestamp(doc["created_at"], "created_at"),
        "updated_at": _timestamp(doc["updated_at"], "updated_at"),
        "revision": _whole(doc["revision"], "revision", 0),
        "status": status,
        "setup": setup,
        key: archers,
        "assignment": assignment,
        "scores": scores,
        "current_pass": current_pass,
    }


def _checked_pair(raw: object, where: str) -> dict:
    """Validate a pair of whole-number scores keyed "0" and "1" and return a clean copy.

    Parameters
    ----------
    raw : object
        The untrusted `{"0": int, "1": int}`.
    where : str
        Its name for messages.

    Returns
    -------
    dict
        `{"0": int, "1": int}`.

    Raises
    ------
    DocumentError
        If a key is missing or a value is not a whole number of at least 0.
    """
    found = _fields(raw, where, ("0", "1"))
    return {key: _whole(found[key], f"{where}.{key}", 0) for key in ("0", "1")}


def _checked_series(raw: object) -> list[dict]:
    """Validate a single match document's `series` and return a clean copy.

    Parameters
    ----------
    raw : object
        The untrusted list, one entry per match.

    Returns
    -------
    list[dict]
        The entries with exactly their keys. The first has mode "start" and every later one
        "same" or "updated". The scores are not yet replayed.

    Raises
    ------
    DocumentError
        If the list is empty or an entry is malformed.
    """
    if not isinstance(raw, list) or not raw:
        msg = "series must list at least one match once Stage 2 is complete."
        raise DocumentError(msg)
    checked = []
    for k, entry in enumerate(raw):
        where = f"series[{k}]"
        entry = _fields(entry, where, ("handicap_mode", "ends", "shoot_off"))
        allowed = (START,) if k == 0 else REMATCH_MODES
        if entry["handicap_mode"] not in allowed:
            msg = f"{where}.handicap_mode must be one of {', '.join(repr(m) for m in allowed)}."
            raise DocumentError(msg)
        if not isinstance(entry["ends"], list):
            msg = f"{where}.ends must be a list."
            raise DocumentError(msg)
        shoot_off = entry["shoot_off"]
        if shoot_off is not None:
            found = _fields(shoot_off, f"{where}.shoot_off", ("scores", "closest"))
            closest = found["closest"]
            if closest is not None and (type(closest) is not int or closest not in (0, 1)):
                msg = f"{where}.shoot_off.closest must be 0, 1 or null."
                raise DocumentError(msg)
            shoot_off = {"scores": _checked_pair(found["scores"], f"{where}.shoot_off.scores"), "closest": closest}
        checked.append(
            {
                "handicap_mode": entry["handicap_mode"],
                "ends": [_checked_pair(e, f"{where}.ends[{j}]") for j, e in enumerate(entry["ends"])],
                "shoot_off": shoot_off,
            }
        )
    return checked


def _checked_match_document(doc: dict) -> dict:
    """Validate the structure of a schema version 3 single match document and return a clean copy.

    Parameters
    ----------
    doc : dict
        The decoded document, already known to be version 3 with `format` "single_match".

    Returns
    -------
    dict
        A new document with exactly the single match schema's keys. The stored scores are not
        yet replayed (`validate_document` does that).

    Raises
    ------
    DocumentError
        If a part is missing, of the wrong type or inconsistent with the stage.
    ValueError
        If the target or the match settings are not valid (the core's message).
    """
    _fields(doc, "The document", _MATCH_DOCUMENT_KEYS)
    found = _fields(doc["setup"], "setup", _MATCH_SETUP_KEYS)
    competitors, team_size = _checked_competitors(found, doc["schema_version"])
    stage = _whole(found["stage"], "setup.stage", 0)
    if stage > 2:
        msg = "setup.stage must be 0, 1 or 2 for a single match."
        raise DocumentError(msg)
    if found["setup_mode"] not in (SIMPLE, ADVANCED):
        msg = "setup.setup_mode must be 'simple' or 'advanced'."
        raise DocumentError(msg)
    if stage == 0:
        if found["match"] is not None:
            msg = "setup.match must be null before Stage 1 is complete."
            raise DocumentError(msg)
        match = None
    else:
        keys = ("system", "arrows_per_end", "set_points_to_win", "n_ends")
        values = _fields(found["match"], "setup.match", keys)
        match = MatchSettings(*(values[key] for key in keys)).as_dict()
    setup = {
        "stage": stage,
        "competitors": competitors,
        "team_size": team_size,
        "setup_mode": found["setup_mode"],
        "target": _checked_target(found["target"]),
        "match": match,
    }

    key = _entry_key(setup)
    archers = _fields(doc, "The document", (key,))[key]
    if not isinstance(archers, list):
        msg = f"{key} must be a list."
        raise DocumentError(msg)
    if stage < 2:
        if archers or doc["series"] != []:
            msg = f"{key} and series must be empty before Stage 2 is complete."
            raise DocumentError(msg)
        series = []
    else:
        archers = _checked_competitors_list(doc, setup, 2, setup["setup_mode"] == ADVANCED)
        series = _checked_series(doc["series"])

    status = doc["status"]
    if status not in (SETUP, RUNNING, COMPLETE):
        msg = "status must be 'setup', 'running' or 'complete'."
        raise DocumentError(msg)
    if (status == SETUP) != (stage < 2):
        msg = "status must be 'setup' before Stage 2 is complete, and not after."
        raise DocumentError(msg)
    return {
        "schema_version": SCHEMA_VERSION,
        "format": SINGLE_MATCH,
        "id": _text(doc["id"], "id"),
        "name": _text(doc["name"], "name", allow_blank=True),
        "created_at": _timestamp(doc["created_at"], "created_at"),
        "updated_at": _timestamp(doc["updated_at"], "updated_at"),
        "revision": _whole(doc["revision"], "revision", 0),
        "status": status,
        "setup": setup,
        key: archers,
        "series": series,
    }


def validate_document(raw: object) -> dict:
    """Check an untrusted event document (stored, or from an imported backup) and clean it.

    Never trusts its input: the structure, types and ranges are checked, then the stored scores
    are replayed through the core (`rebuild_event`), so a score the app would refuse, a tie
    without a closest archer, or an earlier pass left unscored is rejected with the core's own
    message, and `status` must say "complete" exactly when the event is complete (decision
    D11; for a single match, when the latest match is decided). Schema migrations live here
    (UISpec.md section 6, rule 9): a version 1 document is returned as version 2 with nothing else
    changed (version 2 added round targets), a version 1 or 2 document as version 3 with
    `format` "round_robin" (version 3 added the event format), and a version 1 to 3 document as
    version 4 with `competitors` "individual" and `team_size` None (version 4 added teams).

    Parameters
    ----------
    raw : object
        The decoded JSON value.

    Returns
    -------
    dict
        `{"ok": True, "data": document}` with a clean copy (unknown keys dropped, handicaps as
        floats, scores as integers, score keys in numeric order), or `{"ok": False, "error":
        {"code": "validation", "message": "Invalid event document: ..."}}`.
    """
    try:
        doc = _checked_document(raw)
        if doc["format"] == SINGLE_MATCH:
            if doc["status"] != SETUP:
                series = rebuild_series(doc)
                if (doc["status"] == COMPLETE) != series.current.is_decided:
                    msg = "status must be 'complete' exactly when the latest match is decided."
                    raise DocumentError(msg)
        elif doc["status"] != SETUP:
            event = rebuild_event(doc)
            if (doc["status"] == COMPLETE) != event.is_complete:
                msg = "status must be 'complete' exactly when every pass is scored."
                raise DocumentError(msg)
            for matches in doc["scores"].values():
                for match in matches.values():
                    match["scores"] = {key: int(score) for key, score in match["scores"].items()}
    except ValueError as exc:  # DocumentError, and the core's own checks during the replay
        return _error(VALIDATION, f"Invalid event document: {exc}")
    return _ok(doc)


# --- Form values, read as the Flask routes read them ------------------------------------------


def _form_int(value: object) -> int:
    """A whole number from a form value, as the Flask routes read one (`int(text)`).

    Parameters
    ----------
    value : object
        Text or a number from the form; JSON numbers are read through their text, so 12.0
        is refused as the text "12.0" was.

    Returns
    -------
    int
        The number.

    Raises
    ------
    ValueError
        Python's own message, e.g. "invalid literal for int() with base 10: 'abc'".
    """
    return int(str(value))


def _form_text(row: dict, key: str, strip: bool = True) -> str:
    """A form field as text ("" when it is missing or null).

    Parameters
    ----------
    row : dict
        The form values.
    key : str
        The field.
    strip : bool, default=True
        Whether to remove surrounding whitespace (the Flask route stripped the name, bowstyle
        and handicap, but not the target dropdowns).

    Returns
    -------
    str
        The text.
    """
    value = row.get(key)
    text = "" if value is None else str(value)
    return text.strip() if strip else text


def _whole_number(raw: object, label: str) -> int:
    """A handicap-updating parameter: a whole number of at least 1 (as the Flask route reads it).

    Parameters
    ----------
    raw : object
        The text or number from the form.
    label : str
        What the number is, for the message ("Lookback" or "Start weight").

    Returns
    -------
    int
        The number.

    Raises
    ------
    ValueError
        "<label> must be a whole number of at least 1." if it is not one.
    """
    try:
        value = int(str(raw).strip())
    except ValueError:
        value = 0
    if value < 1:
        msg = f"{label} must be a whole number of at least 1."
        raise ValueError(msg)
    return value


def _one_place(value: float | None) -> str:
    """A derived handicap for display, as the Flask templates showed it.

    Parameters
    ----------
    value : float | None
        The handicap, or None when there is none (e.g. for a score of 0).

    Returns
    -------
    str
        One decimal place, or "-".
    """
    return "-" if value is None else f"{value:.1f}"


def _seed_error(seed: object) -> dict | None:
    """Check a draw seed.

    Parameters
    ----------
    seed : object
        The seed supplied by the caller.

    Returns
    -------
    dict | None
        A `validation` error envelope if the seed is not a whole number (an int, not a bool),
        otherwise None.
    """
    if type(seed) is not int:
        return _error(VALIDATION, "The draw needs a whole-number seed.")
    return None


# --- Commands (UISpec.md 5.4) ----------------------------------------------------------------


def options() -> dict:
    """The static lists and defaults the forms need.

    Returns
    -------
    dict
        Envelope whose data has `rounds` (simple setup's rounds, `[{"group": e.g. "AGB
        indoor", "items": [{"value": codename, "label": round name}, ...]}]`), `round_arrows`
        (`{codename: arrows in the round}`), `distance_groups` (`[{"group": "Metric" |
        "Imperial", "items": [{"value": "18m", "label": "18 m"}, ...]}]`), `face_sizes` and
        `advanced_face_sizes` (cm), `face_types` (`[{"value", "label"}]`), `bowstyles`,
        `min_handicap`, `max_handicap`, `defaults` (Stage 1 and Stage 2 defaults), `formats`,
        `competitors` (["individual", "team"]), `teams` (`min_size`, `max_size`, `default_size`
        and `default_arrows`, `{team size as text: default arrows per archer per pass}`),
        `match` (single match: `systems`, `min_length`, `max_length`, `defaults` of the
        match length for individuals and `team_defaults` for teams) and `calculator` (`{"kinds", "rounds": {kind: [{"value", "label"}]}, "defaults": {kind:
        codename}}`).
    """
    return _ok(
        {
            "rounds": [
                {"group": group, "items": [{"value": v, "label": label} for v, label in items]}
                for group, items in simple_round_groups().items()
            ],
            "round_arrows": simple_round_arrows(),
            "distance_groups": [
                {"group": group, "items": [{"value": v, "label": label} for v, label in items]}
                for group, items in distance_option_groups().items()
            ],
            "face_sizes": list(STANDARD_FACE_SIZES_CM),
            "advanced_face_sizes": list(ADVANCED_FACE_SIZES_CM),
            "face_types": [{"value": key, "label": label} for key, label in FACE_TYPES.items()],
            "bowstyles": [b.value for b in Bowstyle],
            "min_handicap": MIN_HANDICAP,
            "max_handicap": MAX_HANDICAP,
            "defaults": {
                "n_archers": DEFAULT_N_ARCHERS,
                "total_arrows": DEFAULT_TOTAL_ARROWS,
                "n_pass": DEFAULT_N_PASS,
                "setup_mode": SIMPLE,
                "shoot_byes": True,
                "round": DEFAULT_SIMPLE_ROUND,
                "distance_key": DEFAULT_TARGET_SETUP.distance_key,
                "face_cm": DEFAULT_TARGET_SETUP.face_cm,
                "face_type": DEFAULT_FACE_TYPE,
                "n_lookback": DEFAULT_N_LOOKBACK,
            },
            "formats": [ROUND_ROBIN, SINGLE_MATCH],
            "competitors": list(COMPETITOR_KINDS),
            "teams": {
                "min_size": MIN_TEAM_SIZE,
                "max_size": MAX_TEAM_SIZE,
                "default_size": DEFAULT_TEAM_SIZE,
                "default_arrows": {str(n): default_team_arrows(n) for n in range(MIN_TEAM_SIZE, MAX_TEAM_SIZE + 1)},
            },
            "match": {
                "systems": [SETS, CUMULATIVE],
                "min_length": MIN_MATCH_LENGTH,
                "max_length": MAX_MATCH_LENGTH,
                "defaults": {
                    "arrows_per_end": DEFAULT_ARROWS_PER_END,
                    "set_points_to_win": DEFAULT_SET_POINTS_TO_WIN,
                    "n_ends": DEFAULT_N_ENDS,
                },
                "team_defaults": {
                    "arrows_per_end": TEAM_DEFAULT_ARROWS_PER_END,
                    "set_points_to_win": TEAM_DEFAULT_SET_POINTS_TO_WIN,
                    "n_ends": TEAM_DEFAULT_N_ENDS,
                },
            },
            "calculator": {
                "kinds": [INDOOR, OUTDOOR],
                "rounds": {
                    kind: [{"value": code, "label": rnd.name} for code, rnd in calculator_rounds(kind).items()]
                    for kind in (INDOOR, OUTDOOR)
                },
                "defaults": dict(DEFAULT_CALCULATOR_ROUND),
            },
        }
    )


def new_document(event_id: str, now_iso: str, format: str = ROUND_ROBIN) -> dict:  # noqa: A002
    """A fresh event document with the defaults (nothing submitted yet).

    Parameters
    ----------
    event_id : str
        The new event's id (a UUID made by the UI).
    now_iso : str
        The creation time, ISO-8601.
    format : str, default="round_robin"
        "round_robin" or "single_match" (AISpec.md 5.9). The UI always passes the user's choice
        (there is no default for the user); the default keeps earlier callers working.

    Returns
    -------
    dict
        Envelope whose data is the document: status "setup", stage 0, revision 0, `created_at`
        and `updated_at` both `now_iso`; for a round robin the Stage 1 defaults, for a single
        match `setup.match` None, an empty `archers` and `series` (see the module docstring).
        A `validation` error for an unknown format.
    """
    if not isinstance(event_id, str) or not event_id.strip():
        return _error(VALIDATION, "An event needs a non-empty id.")
    try:
        datetime.fromisoformat(now_iso)
    except (TypeError, ValueError):
        return _error(VALIDATION, "now_iso must be an ISO-8601 date and time.")
    if format not in FORMATS:
        return _error(VALIDATION, "Choose a format: round robin or single match.")
    if format == SINGLE_MATCH:
        return _ok(
            {
                "schema_version": SCHEMA_VERSION,
                "format": SINGLE_MATCH,
                "id": event_id,
                "name": DEFAULT_EVENT_NAME,
                "created_at": now_iso,
                "updated_at": now_iso,
                "revision": 0,
                "status": SETUP,
                "setup": {
                    "stage": 0,
                    "competitors": INDIVIDUAL,
                    "team_size": None,
                    "setup_mode": SIMPLE,
                    "target": {"round": DEFAULT_SIMPLE_ROUND},
                    "match": None,
                },
                "archers": [],
                "series": [],
            }
        )
    return _ok(
        {
            "schema_version": SCHEMA_VERSION,
            "format": ROUND_ROBIN,
            "id": event_id,
            "name": DEFAULT_EVENT_NAME,
            "created_at": now_iso,
            "updated_at": now_iso,
            "revision": 0,
            "status": SETUP,
            "setup": {
                "stage": 0,
                "competitors": INDIVIDUAL,
                "team_size": None,
                "n_archers": DEFAULT_N_ARCHERS,
                "total_arrows": DEFAULT_TOTAL_ARROWS,
                "n_pass": DEFAULT_N_PASS,
                "setup_mode": SIMPLE,
                "shoot_byes": True,
                "target": {"round": DEFAULT_SIMPLE_ROUND},
                "update_handicaps": False,
                "n_lookback": None,
                "start_weight": None,
            },
            "archers": [],
            "assignment": None,
            "scores": {},
            "current_pass": 0,
        }
    )


def apply_stage1(doc: dict, form: dict) -> dict:
    """Submit Stage 1: validate the event configuration, store it and clear the later stages.

    Reads the form as the Flask route `stage1_submit` did and applies the checks of
    `SessionState.start_stage1`, so the messages are the same. In advanced setup the shared
    target is not read (each archer brings their own at Stage 2) and the last simple choice is
    kept.

    Parameters
    ----------
    doc : dict
        The event document; its status must be "setup".
    form : dict
        `{"n_archers", "total_arrows", "n_pass"}` (text or numbers), `"setup_mode"` ("simple"
        or "advanced"), `"round"` (an archeryutils codename from `options()["rounds"]`,
        simple setup), and
        `"shoot_byes"` (bool, or "yes"/"no"; default yes). Feedback 11 adds `"competitors"`
        ("individual", the default, or "team") and, for teams, `"team_size"` (2 to 6, default
        2): then `"n_archers"` is the number of teams and `"n_pass"` the arrows per archer per
        pass `k`, with `team_size * k` dividing `total_arrows` (see `team_arrows`).

    Returns
    -------
    dict
        Envelope whose data is `{"competitors", "document": new document at stage 1,
        "passes_per_archer": int, "n_passes": int}` (passes in the schedule, more than passes per
        archer when byes are sat out; per team for teams) and, for teams,
        `"valid_arrows_per_archer"` (every `k` the total allows), or a `validation` error, or a
        `state` error once the event has started.
    """
    if (refusal := _format_error(doc, ROUND_ROBIN)) is not None:
        return refusal
    if doc["status"] != SETUP:
        return _error(STATE, ALREADY_STARTED)
    setup_mode = form.get("setup_mode", SIMPLE)
    try:
        competitors = _competitors_form(form)
        team = competitors == TEAM
        team_size = _team_size_form(form) if team else None
        n_archers = _form_int(form.get("n_archers", ""))
        total_arrows = _form_int(form.get("total_arrows", ""))
        n_pass = _form_int(form.get("n_pass", ""))
        if setup_mode == ADVANCED:
            target = dict(doc["setup"]["target"])  # keep the last simple choice
        else:
            codename = str(form.get("round") or "").strip()
            if not codename:
                msg = "Choose a round."
                raise ValueError(msg)
            target = {"round": RoundSetup(codename).codename}
        shoot_byes = form.get("shoot_byes", True) not in (False, "no")
        if setup_mode not in (SIMPLE, ADVANCED):
            msg = f"Setup mode must be Simple or Advanced, got {setup_mode!r}."
            raise ValueError(msg)
        if n_archers < 2:
            msg = f"Need at least 2 {'teams' if team else 'archers'}, got {n_archers}."
            raise ValueError(msg)
        if team:
            _check_team_arrows(total_arrows, team_size, n_pass)
        elif total_arrows <= 0 or n_pass <= 0 or total_arrows % n_pass != 0:
            msg = f"Arrows per pass ({n_pass}) must evenly divide total arrows ({total_arrows})."
            raise ValueError(msg)
    except ValueError as exc:
        return _error(VALIDATION, str(exc) or "Invalid input.")

    new = copy.deepcopy(doc)
    new["schema_version"] = SCHEMA_VERSION  # a version 1 event re-set up may now hold a round
    new["setup"] = {
        "stage": 1,
        "competitors": competitors,
        "team_size": team_size,
        "n_archers": n_archers,
        "total_arrows": total_arrows,
        "n_pass": n_pass,
        "setup_mode": setup_mode,
        "shoot_byes": shoot_byes,
        "target": target,
        "update_handicaps": False,
        "n_lookback": None,
        "start_weight": None,
    }
    new = _with_entries(new, [])
    new.update(assignment=None, scores={}, current_pass=0)
    pass_arrows = n_pass * (team_size if team else 1)
    data = {
        "competitors": competitors,
        "document": new,
        "passes_per_archer": total_arrows // pass_arrows,
        "n_passes": len(schedule_for(new["setup"])),
    }
    if team:
        data["valid_arrows_per_archer"] = team_arrow_options(total_arrows, team_size)
    return _ok(data)


def _competitors_form(form: dict) -> str:
    """Read the `competitors` of a Stage 1 form ("individual" when missing).

    Parameters
    ----------
    form : dict
        The Stage 1 form.

    Returns
    -------
    str
        "individual" or "team".

    Raises
    ------
    ValueError
        "Competitors must be Individuals or Teams, got ..." for anything else.
    """
    value = form.get("competitors", INDIVIDUAL)
    if value not in COMPETITOR_KINDS:
        msg = f"Competitors must be Individuals or Teams, got {value!r}."
        raise ValueError(msg)
    return value


def _team_size_form(form: dict) -> int:
    """Read the `team_size` of a Stage 1 form (the default size when missing).

    Parameters
    ----------
    form : dict
        The Stage 1 form.

    Returns
    -------
    int
        The team size, from `MIN_TEAM_SIZE` to `MAX_TEAM_SIZE`.

    Raises
    ------
    ValueError
        "Team size must be a whole number from 2 to 6, got ..." if it is not one.
    """
    raw = form.get("team_size", DEFAULT_TEAM_SIZE)
    try:
        size = _form_int(raw)
    except ValueError:
        size = 0
    if not MIN_TEAM_SIZE <= size <= MAX_TEAM_SIZE:
        msg = f"Team size must be a whole number from {MIN_TEAM_SIZE} to {MAX_TEAM_SIZE}, got {raw!r}."
        raise ValueError(msg)
    return size


def _check_team_arrows(total_arrows: int, team_size: int, arrows: int) -> None:
    """Check that a team pass divides the total arrows (AISpec.md 5.11, Assumption 75).

    Parameters
    ----------
    total_arrows : int
        Arrows the whole team shoots in the event.
    team_size : int
        Members per team.
    arrows : int
        Arrows per archer per pass `k`.

    Raises
    ------
    ValueError
        If `total_arrows` or `arrows` is not positive, or `team_size * arrows` does not divide
        `total_arrows`; the message lists the `k` that would.
    """
    if total_arrows <= 0:
        msg = f"Total arrows must be a positive whole number, got {total_arrows}."
        raise ValueError(msg)
    if arrows <= 0:
        msg = f"Arrows per archer must be a whole number of at least 1, got {arrows}."
        raise ValueError(msg)
    if total_arrows % (team_size * arrows) != 0:
        valid = team_arrow_options(total_arrows, team_size)
        offered = ", ".join(str(k) for k in valid) if valid else "none"
        msg = (
            f"A team pass of {team_size} x {arrows} = {team_size * arrows} arrows must evenly divide total "
            f"arrows ({total_arrows}). Arrows per archer that fit: {offered}."
        )
        raise ValueError(msg)


def team_arrows(total_arrows: object, team_size: object) -> dict:
    """The arrows per archer per pass a team event can use (AISpec.md 5.11; nothing is stored).

    The control offers only the values of `k` with `team_size * k` dividing `total_arrows`, and
    snaps to the nearest valid value when the total or the team size changes.

    Parameters
    ----------
    total_arrows : object
        Arrows the whole team shoots in the event (text or a number).
    team_size : object
        Members per team, 2 to 6 (text or a number).

    Returns
    -------
    dict
        Envelope whose data is `{"valid": [k, ...] ascending (empty if none fits), "default":
        the valid k nearest the default for this team size (3 for a pair, else 2; the larger of
        two equally near), or None if none is valid, "default_wanted": that default, "passes":
        {k as text: passes per team}}`, or a `validation` error for a total that is not a
        positive whole number or a team size outside 2 to 6.
    """
    try:
        total = _form_int(total_arrows)
        if total <= 0:
            msg = f"Total arrows must be a positive whole number, got {total_arrows!r}."
            raise ValueError(msg)
        size = _team_size_form({"team_size": team_size})
    except ValueError as exc:
        return _error(VALIDATION, str(exc) or "Invalid input.")
    wanted = default_team_arrows(size)
    valid = team_arrow_options(total, size)
    return _ok(
        {
            "valid": valid,
            "default": nearest_team_arrows(total, size, wanted),
            "default_wanted": wanted,
            "passes": {str(k): total // (size * k) for k in valid},
        }
    )


_NO_MEMBER = object()  # `_row_error`'s default: an individual's row has no `member`


def _row_error(row: int | None, field: str, message: str, member: object = _NO_MEMBER) -> dict:
    """A Stage 2 validation error that also names the offending row and field.

    Parameters
    ----------
    row : int | None
        0-based index of the archer row, or of the team (None for the event-wide updating
        parameters).
    field : str
        The form field: "name", "bowstyle", "handicap", "distance", "face_cm", "face_type",
        "n_lookback", "start_weight" or, for teams, "update_handicaps".
    message : str
        The existing row-numbered message (rows are 1-based in the text).
    member : int | None, optional
        Teams only: the 0-based index of the member in the team, or None when the error is about
        the team itself (its name). Left out of the error for individuals.

    Returns
    -------
    dict
        `{"ok": False, "error": {"code": "validation", "message", "row", "field"}}`, plus
        `"member"` for a team.
    """
    envelope = _error(VALIDATION, message)
    envelope["error"].update(row=row, field=field)
    if member is not _NO_MEMBER:
        envelope["error"]["member"] = member
    return envelope


# Which advanced-target field a `TargetSetup.parse_advanced` message is about.
_TARGET_FIELDS = (
    ("standard distances", "distance"),
    ("standard face sizes", "face_cm"),
    ("target face types", "face_type"),
)


def stage2_info(doc: dict) -> dict:
    """The values the Stage 2 page shows from Stage 1 (read-only; owner decision after UI-9).

    The Flask page received these from its route: the shared target in simple setup and the
    default start weight, which is the number of passes per archer.

    Parameters
    ----------
    doc : dict
        The event document; Stage 1 must be complete (it may have started, for the read-only
        summary).

    Returns
    -------
    dict
        Envelope whose data is `{"competitors": "individual" | "team", "team_size": int | None
        (teams), "n_archers": int (the number of teams for teams), "setup_mode": "simple" | "advanced",
        "target": {"round_name": str | None, "compound_round_name": str | None,
        "distance_label": e.g. "20 yd", "face_cm": int, "indoor": bool},
        "default_start_weight": int (passes per archer or team), "default_n_lookback": int}`, or a
        `state` error before Stage 1. `round_name` is the simple-setup round's name and
        `compound_round_name` the name of the compound version Compound archers shoot (None if
        the round has none); both are None for a target set up before Feedback 8, a distance
        and face size on which indoor Compound archers score the reduced 10.
    """
    if (refusal := _format_error(doc, ROUND_ROBIN)) is not None:
        return refusal
    setup = doc["setup"]
    if setup["stage"] < 1:
        return _error(STATE, STAGE1_FIRST)
    target = shared_target(setup["target"])
    if isinstance(target, RoundSetup):
        twin = target.compound_round
        names = {"round_name": target.round.name, "compound_round_name": None if twin is None else twin.name}
    else:
        names = {"round_name": None, "compound_round_name": None}
    pass_arrows = setup["n_pass"] * (setup["team_size"] if _kind(doc) == TEAM else 1)
    return _ok(
        {
            "competitors": _kind(doc),
            "team_size": setup.get("team_size"),
            "n_archers": setup["n_archers"],
            "setup_mode": setup["setup_mode"],
            "target": {
                **names,
                "distance_label": target.distance_label,
                "face_cm": target.face_cm,
                "indoor": target.indoor,
            },
            "default_start_weight": setup["total_arrows"] // pass_arrows,
            "default_n_lookback": DEFAULT_N_LOOKBACK,
        }
    )


def _read_archer_row(row: dict, advanced: bool, prefix: str, fail) -> tuple[dict | None, dict | None]:
    """Read one archer's Stage 2 fields as the Flask route `stage2_submit` did.

    Parameters
    ----------
    row : dict
        The form values `{"name", "bowstyle", "handicap"}`, plus `{"distance", "face_cm",
        "face_type"}` in advanced setup (text or numbers).
    advanced : bool
        Whether the event uses advanced setup (each archer then needs their own target).
    prefix : str
        What the messages call the row: "Row 2" for an individual, "Team 1, member 2" for a team
        member.
    fail : Callable[[str, str], dict]
        Builds the error envelope from a field and a message (`_row_error` with the row, and for
        teams the member, filled in).

    Returns
    -------
    tuple[dict | None, dict | None]
        `(entry, None)` with `{"name", "bowstyle", "handicap" (float), "target"}`, or `(None,
        error)` for the first problem found.
    """
    values = {key: _form_text(row, key) for key in ("name", "bowstyle", "handicap")}
    missing = [key for key in ("name", "handicap", "bowstyle") if not values[key]]
    if missing:
        return None, fail(missing[0], f"{prefix}: name, handicap, and bowstyle are all required.")
    if values["bowstyle"] not in {b.value for b in Bowstyle}:
        return None, fail("bowstyle", f"{prefix}: '{values['bowstyle']}' is not a valid bowstyle.")
    try:
        handicap = float(values["handicap"])
    except ValueError:
        return None, fail("handicap", f"{prefix}: handicap must be a number.")
    if not MIN_HANDICAP <= handicap <= MAX_HANDICAP:  # also rejects nan
        return None, fail(
            "handicap",
            f"{prefix}: handicap must be between {MIN_HANDICAP} and {MAX_HANDICAP}, got {values['handicap']}.",
        )
    target = None
    if advanced:
        try:
            parsed = TargetSetup.parse_advanced(
                *(_form_text(row, key, strip=False) for key in ("distance", "face_cm", "face_type"))
            )
        except ValueError as exc:
            field = next(f for phrase, f in _TARGET_FIELDS if phrase in str(exc))
            return None, fail(field, f"{prefix}: {exc}")
        target = {
            "distance_key": parsed.distance_key,
            "face_cm": parsed.face_cm,
            "face_type": parsed.face_type,
        }
    return {"name": values["name"], "bowstyle": values["bowstyle"], "handicap": handicap, "target": target}, None


def apply_stage2(doc: dict, archers: list, updating: dict, seed: int) -> dict:
    """Submit Stage 2: validate and store the archers, then draw their first assignment.

    Reads each row as the Flask route `stage2_submit` did, with the same row-numbered
    messages; the first problem found is reported, with its row and field. Once every row is
    valid, two names that are equal ignoring case and outer spaces are refused, naming both rows
    and reporting the later one (Feedback 8, AISpec.md Assumption 61). Handicap updating
    applies only in advanced setup. The draw is `h2h.draw.draw_assignment` with
    `random.Random(seed)`. For a single match event (Feedback 10) there are exactly two rows, no
    updating and no draw: `updating` and `seed` are ignored and submitting starts the first
    match (`_start_match`).

    For teams (Feedback 11, AISpec.md 5.11) each row is a team, `{"name": team name, "members":
    [member rows as above]}` with `team_size` members, and the errors read "Team 2, member 1: ..."
    and carry `row` (the team), `member` (0-based, None for the team name) and `field`. Team
    names must differ, then every member's name must differ across the whole event (ignoring case
    and outer spaces; Assumption 78), each error naming both places. Handicap updating is
    refused for teams (Assumption 77).

    Parameters
    ----------
    doc : dict
        The event document; Stage 1 must be complete and the event not started.
    archers : list[dict]
        One row per archer (or team) in entry order: `{"name", "bowstyle", "handicap"}`, plus
        `{"distance", "face_cm", "face_type"}` in advanced setup (text or numbers). Missing
        rows count as empty; extra rows are ignored.
    updating : dict
        `{"update_handicaps": bool (or "yes"/"no"), "n_lookback", "start_weight"}`.
    seed : int
        Seed of the draw (from `crypto.getRandomValues` in the browser).

    Returns
    -------
    dict
        Envelope whose data is `{"document": new document at stage 2}` (for a single match,
        also status "running" and one match in `series`), or a `validation` error with `row`
        (0-based, None for the updating parameters), `field` and for teams `member`, or a `state`
        error.
    """
    if doc["status"] != SETUP:
        return _error(STATE, ALREADY_STARTED)
    if doc["setup"]["stage"] < 1:
        return _error(STATE, STAGE1_FIRST)
    single_match = doc.get("format", ROUND_ROBIN) == SINGLE_MATCH
    if not single_match and (refusal := _seed_error(seed)) is not None:
        return refusal
    setup = doc["setup"]
    advanced = setup["setup_mode"] == ADVANCED
    team = _kind(doc) == TEAM
    rows = archers if isinstance(archers, list) else []
    entries = []
    for i in range(2 if single_match else setup["n_archers"]):
        row = rows[i] if i < len(rows) and isinstance(rows[i], dict) else {}
        if not team:
            entry, failure = _read_archer_row(row, advanced, f"Row {i + 1}", lambda f, m, i=i: _row_error(i, f, m))
            if failure is not None:
                return failure
            entries.append(entry)
            continue
        team_name = _form_text(row, "name")
        if not team_name:
            return _row_error(i, "name", f"Team {i + 1}: a team name is required.", None)
        member_rows = row.get("members") if isinstance(row.get("members"), list) else []
        members = []
        for j in range(setup["team_size"]):
            member_row = member_rows[j] if j < len(member_rows) and isinstance(member_rows[j], dict) else {}
            entry, failure = _read_archer_row(
                member_row,
                advanced,
                f"Team {i + 1}, member {j + 1}",
                lambda f, m, i=i, j=j: _row_error(i, f, m, j),
            )
            if failure is not None:
                return failure
            members.append(entry)
        entries.append({"name": team_name, "members": members})

    if (refusal := (_repeated_team_error(entries) if team else _repeated_name_error(entries))) is not None:
        return refusal

    if single_match:
        return _start_match(doc, entries)

    updating = updating if isinstance(updating, dict) else {}
    update = advanced and updating.get("update_handicaps") in (True, "yes")
    if team and updating.get("update_handicaps") in (True, "yes"):
        return _row_error(None, "update_handicaps", "Handicaps cannot be updated in a team event.")
    n_lookback = start_weight = None
    if update:
        try:
            n_lookback = _whole_number(updating.get("n_lookback", ""), "Lookback")
        except ValueError as exc:
            return _row_error(None, "n_lookback", str(exc))
        try:
            start_weight = _whole_number(updating.get("start_weight", ""), "Start weight")
        except ValueError as exc:
            return _row_error(None, "start_weight", str(exc))

    new = copy.deepcopy(doc)
    new["setup"].update(stage=2, update_handicaps=update, n_lookback=n_lookback, start_weight=start_weight)
    new[_entry_key(setup)] = entries
    new["assignment"] = draw_assignment(schedule_for(setup), len(entries), random.Random(seed))
    new.update(scores={}, current_pass=0)
    return _ok({"document": new})


def _repeated_team_error(teams: list[dict]) -> dict | None:
    """The Stage 2 error for the first team or member name that repeats an earlier one, if any.

    Parameters
    ----------
    teams : list[dict]
        The checked teams in row order, `{"name", "members": [{"name", ...}]}`.

    Returns
    -------
    dict | None
        A `validation` error for the later team (row, member None, field "name") if two team
        names are equal ignoring case; else for the later member (row, member, field "name") if
        two member names are equal anywhere in the event, naming both places (1-based); else None.
    """
    first_team: dict[str, int] = {}
    for i, team in enumerate(teams):
        key = team["name"].casefold()
        if key in first_team:
            j = first_team[key]
            return _row_error(
                i,
                "name",
                f"Teams {j + 1} and {i + 1} have the same name ('{team['name']}'). Use names that "
                "tell the teams apart, e.g. 'Reds A' and 'Reds B'.",
                None,
            )
        first_team[key] = i
    first_member: dict[str, tuple[int, int]] = {}
    for i, team in enumerate(teams):
        for j, member in enumerate(team["members"]):
            key = member["name"].casefold()
            if key in first_member:
                a, b = first_member[key]
                return _row_error(
                    i,
                    "name",
                    f"Team {a + 1}, member {b + 1} and Team {i + 1}, member {j + 1} have the same name "
                    f"('{member['name']}'). Every archer in the event needs a different name, e.g. "
                    "'Alex W' and 'Alex T'.",
                    j,
                )
            first_member[key] = (i, j)
    return None


def _repeated_name_error(entries: list[dict]) -> dict | None:
    """The Stage 2 error for the first name that repeats an earlier row's, if any.

    Parameters
    ----------
    entries : list[dict]
        The checked archers in row order, each with a stripped `name`.

    Returns
    -------
    dict | None
        A `validation` error naming both rows (1-based) and asking for names that tell the
        archers apart, with the later row (0-based) and field "name"; or None if every name
        differs once case is ignored.
    """
    first_row: dict[str, int] = {}
    for i, entry in enumerate(entries):
        key = entry["name"].casefold()
        if key in first_row:
            j = first_row[key]
            return _row_error(
                i,
                "name",
                f"Rows {j + 1} and {i + 1} have the same name ('{entry['name']}'). Use names that "
                "tell the archers apart, e.g. 'Alex W' and 'Alex T'.",
            )
        first_row[key] = i
    return None


def redraw(doc: dict, seed: int) -> dict:
    """Draw the pairings again, preferring a draw whose pairings differ from the current ones.

    Parameters
    ----------
    doc : dict
        The event document; Stage 2 must be complete and the event not started.
    seed : int
        Seed of the draw.

    Returns
    -------
    dict
        Envelope whose data is `{"document": new document with the new assignment}`, or a
        `state` error.
    """
    if (refusal := _format_error(doc, ROUND_ROBIN)) is not None:
        return refusal
    if doc["status"] != SETUP:
        return _error(STATE, ALREADY_STARTED)
    if doc["setup"]["stage"] < 2:
        return _error(STATE, STAGE2_FIRST)
    if (refusal := _seed_error(seed)) is not None:
        return refusal
    new = copy.deepcopy(doc)
    new["assignment"] = draw_assignment(
        schedule_for(doc["setup"]), len(doc[_entry_key(doc["setup"])]), random.Random(seed), doc["assignment"]
    )
    return _ok({"document": new})


def pairings(doc: dict) -> dict:
    """Every pass's pairings for the current draw (Stage 3, and its read-only summary later).

    Parameters
    ----------
    doc : dict
        The event document; Stage 2 must be complete.

    Returns
    -------
    dict
        Envelope whose data is `{"competitors", "passes": [{"pass_number": int, "matches": [{"a":
        name, "b": name | None (a bye: shoots alone)}], "sitting_out": [names]}], "started": bool,
        "members": [...]}` (names are team names for teams; `members` is present for teams only:
        per schedule position, `[{"name", "handicap" (text)}]` of that team), or a `state` error.
    """
    if (refusal := _format_error(doc, ROUND_ROBIN)) is not None:
        return refusal
    if doc["setup"]["stage"] < 2:
        return _error(STATE, STAGE2_FIRST)
    entries = doc[_entry_key(doc["setup"])]
    names = [entries[i]["name"] for i in doc["assignment"]]
    members = (
        {
            "members": [
                [{"name": m["name"], "handicap": f"{m['handicap']:g}"} for m in entries[i]["members"]]
                for i in doc["assignment"]
            ]
        }
        if _kind(doc) == TEAM
        else {}
    )
    return _ok(
        {
            "competitors": _kind(doc),
            **members,
            "passes": [
                {
                    "pass_number": i + 1,
                    "matches": [
                        {"a": names[a], "b": None if b is None else names[b]} for a, b in rotation.matches
                    ],
                    "sitting_out": [names[p] for p in rotation.sitting_out],
                }
                for i, rotation in enumerate(schedule_for(doc["setup"]))
            ],
            "started": doc["status"] != SETUP,
        }
    )


def start_event(doc: dict) -> dict:
    """Confirm the Stage 3 draw and start the event.

    Parameters
    ----------
    doc : dict
        The event document; Stage 2 must be complete and the event not started.

    Returns
    -------
    dict
        Envelope whose data is `{"document": new document, status "running", stage 3}`, or a
        `state` error.
    """
    if (refusal := _format_error(doc, ROUND_ROBIN)) is not None:
        return refusal
    if doc["status"] != SETUP:
        return _error(STATE, ALREADY_STARTED)
    if doc["setup"]["stage"] < 1:
        return _error(STATE, STAGE1_BEFORE_START)
    if doc["setup"]["stage"] < 2:
        return _error(STATE, STAGE2_FIRST)
    new = copy.deepcopy(doc)
    new["status"] = RUNNING
    new["setup"]["stage"] = 3
    return _ok({"document": new})


def _not_started(doc: dict, expected: str = ROUND_ROBIN) -> dict | None:
    """Check that the event is of the expected format and has started.

    Parameters
    ----------
    doc : dict
        The event document.
    expected : str, default="round_robin"
        The format the command is for (`ROUND_ROBIN` or `SINGLE_MATCH`); started means Stage 3
        confirmed for a round robin and Stage 2 submitted for a single match.

    Returns
    -------
    dict | None
        A `state` error envelope if the format differs or the status is "setup", otherwise None.
    """
    if (refusal := _format_error(doc, expected)) is not None:
        return refusal
    if doc["status"] != SETUP:
        return None
    return _error(STATE, MATCH_NOT_STARTED if doc.get("format") == SINGLE_MATCH else NOT_STARTED)


def _format_error(doc: dict, expected: str) -> dict | None:
    """Check that a document is of the format a command is for.

    Parameters
    ----------
    doc : dict
        The event document (one without `format` is a round robin).
    expected : str
        `ROUND_ROBIN` or `SINGLE_MATCH`.

    Returns
    -------
    dict | None
        A `state` error envelope if the format differs, otherwise None.
    """
    if doc.get("format", ROUND_ROBIN) == expected:
        return None
    return _error(STATE, NOT_SINGLE_MATCH if expected == SINGLE_MATCH else NOT_ROUND_ROBIN)


def _match_index_error(event: Event, match_index: object) -> dict | None:
    """Check a match index against the current pass.

    Parameters
    ----------
    event : h2h.models.Event
        The rebuilt event.
    match_index : object
        The index supplied by the caller.

    Returns
    -------
    dict | None
        A `validation` error envelope if it is not an int from 0 to the number of matches in
        the current pass minus one, otherwise None.
    """
    count = len(event.matches(event.current_rotation_index))
    if type(match_index) is not int or not 0 <= match_index < count:
        pass_number = event.current_rotation_index + 1
        return _error(VALIDATION, f"Pass {pass_number} has matches 0 to {count - 1}, not {match_index!r}.")
    return None


def overview(doc: dict) -> dict:
    """The current pass: every match with its status and results, as the overview shows them.

    Parameters
    ----------
    doc : dict
        The event document; the event must have started.

    Returns
    -------
    dict
        Envelope whose data has `competitors`, `pass_index`, `pass_number`, `n_passes`, `n_pass`
        (arrows per pass: a team's whole pass for teams, with `team_size` and `arrows_per_archer`
        added), `matches` (per match: `index`, `names` (one for a bye), `bye`, `scored`, and the
        text `score` ("100 - 98"), `percentiles` ("52.1% - 48.0%") and `winner` (a name),
        each "-" while unscored; `winner` is "-" for a bye), `sitting_out` (names),
        `scored_count`, `match_count`, `pass_complete`, `is_last` and `event_complete`; or a
        `state` error.
    """
    if (refusal := _not_started(doc)) is not None:
        return refusal
    event = rebuild_event(doc)
    idx = event.current_rotation_index
    matches = []
    for i, (a, b) in enumerate(event.matches(idx)):
        results = event.match_results(idx, (a, b))
        rows = outputs.pass_table_rows(event, results)
        scored = bool(results)
        winner = "-"
        if scored and b is not None:
            winner = event.archers[a if results[0].won else b].name
        matches.append(
            {
                "index": i,
                "names": [event.archers[p].name for p in (a, b) if p is not None],
                "bye": b is None,
                "scored": scored,
                "score": " - ".join(row.score for row in rows) if scored else "-",
                "percentiles": " - ".join(row.percentile for row in rows) if scored else "-",
                "winner": winner,
            }
        )
    team_sizes = (
        {"team_size": event.team_size, "arrows_per_archer": event.n_pass} if event.is_team_event else {}
    )
    return _ok(
        {
            "competitors": _kind(doc),
            "pass_index": idx,
            "pass_number": idx + 1,
            "n_passes": len(event.schedule),
            "n_pass": event.pass_arrows,
            **team_sizes,
            "matches": matches,
            "sitting_out": [event.archers[p].name for p in event.schedule[idx].sitting_out],
            "scored_count": sum(m["scored"] for m in matches),
            "match_count": len(matches),
            "pass_complete": event.is_rotation_complete(idx),
            "is_last": idx == len(event.schedule) - 1,
            "event_complete": event.is_complete,
        }
    )


def _members_view(event: Event, position: int) -> dict:
    """A team's members for a view: `{"members": [{"name", "handicap" (text, as entered)}]}`; empty for an archer."""
    if not event.is_team_event:
        return {}
    return {
        "members": [
            {"name": m.name, "handicap": f"{m.handicap:g}"} for m in event.archers[position].members
        ]
    }


def _match_view(event: Event, match_index: int) -> dict:
    """One match of the current pass, as the match page shows it.

    Parameters
    ----------
    event : h2h.models.Event
        The rebuilt event.
    match_index : int
        A valid match index of the current pass.

    Returns
    -------
    dict
        `pass_index`, `pass_number`, `n_passes`, `match_index`, `bye`, `archers` (per archer
        or team in match order: `position`, `name`, `max_score`, saved `score` or None, and for
        a team `members`, `[{"name", "handicap" (text)}]`), `scored`,
        `rows` (the "This pass" table: `outputs.PassTableRow` fields as text; a team's rows have
        no handicap fields),
        `show_start_handicap` (handicaps are updated), `decided_by_closest` (the saved result
        was decided by the tie-break, so the control stays shown), `closest` (the position it
        was decided for, or None), `next_unscored_match` (the next unscored match after this
        one, wrapping round, or None), `pass_complete` and `event_complete`.
    """
    idx = event.current_rotation_index
    matches = event.matches(idx)
    a, b = matches[match_index]
    results = event.match_results(idx, (a, b))
    saved = {r.archer_index: r.score for r in results}
    later_first = [*range(match_index + 1, len(matches)), *range(match_index)]
    return {
        "pass_index": idx,
        "pass_number": idx + 1,
        "n_passes": len(event.schedule),
        "match_index": match_index,
        "bye": b is None,
        "archers": [
            {
                "position": p,
                "name": event.archers[p].name,
                "max_score": event.max_score_for(p),
                "score": saved.get(p),
                **_members_view(event, p),
            }
            for p in (a, b)
            if p is not None
        ],
        "scored": bool(results),
        "rows": [asdict(row) for row in outputs.pass_table_rows(event, results)],
        "show_start_handicap": event.update_handicaps,
        "decided_by_closest": any(r.decided_by == "closest" for r in results),
        "closest": next((r.archer_index for r in results if r.won and r.decided_by == "closest"), None),
        "next_unscored_match": next((i for i in later_first if not event.is_match_scored(idx, i)), None),
        "pass_complete": event.is_rotation_complete(idx),
        "event_complete": event.is_complete,
    }


def match(doc: dict, match_index: int) -> dict:
    """One match of the current pass (see `_match_view` for the data).

    Parameters
    ----------
    doc : dict
        The event document; the event must have started.
    match_index : int
        The match's position in the current pass (pairs first, then any bye match).

    Returns
    -------
    dict
        Envelope whose data is the match view with `competitors` first, or a `state` or
        `validation` error.
    """
    if (refusal := _not_started(doc)) is not None:
        return refusal
    event = rebuild_event(doc)
    if (refusal := _match_index_error(event, match_index)) is not None:
        return refusal
    return _ok(_with_kind(doc, _match_view(event, match_index)))


def record_match(doc: dict, match_index: int, scores: dict, closest: int | None = None) -> dict:
    """Save one match of the current pass, replacing any scores saved for it before.

    Reads the scores as the Flask route `event_match_submit` did (same messages). The status
    becomes "complete" when the event is complete, and stays so when a final-pass match is
    saved again (decision D11). Nothing is changed when the save is refused.

    Parameters
    ----------
    doc : dict
        The event document; the event must have started.
    match_index : int
        The match's position in the current pass.
    scores : dict
        Schedule position (as text, the JSON key) -> score (text or number), for each archer
        in the match.
    closest : int | None, default=None
        The position of the archer whose arrow was closest to the middle; used only when the
        percentile and the score are both tied, and stored only then.

    Returns
    -------
    dict
        Envelope whose data is `{"competitors", "document": new document, "match": the match
        view}`; or a
        `tiebreak_required` error (the scores tie and `closest` is None); or a `validation`
        error (a score that is not a number or out of range, or `closest` not in the match);
        or a `state` error.
    """
    if (refusal := _not_started(doc)) is not None:
        return refusal
    event = rebuild_event(doc)
    if (refusal := _match_index_error(event, match_index)) is not None:
        return refusal
    idx = event.current_rotation_index
    archers = [p for p in event.matches(idx)[match_index] if p is not None]
    scores = scores if isinstance(scores, dict) else {}
    try:
        chosen = None
        if len(archers) == 2 and closest is not None:
            if closest not in archers or type(closest) is not int:
                what = "team" if event.is_team_event else "archer"
                msg = f"The {what} closest to the middle must be one of the two in this match."
                raise ValueError(msg)
            chosen = closest
        values = {}
        for p in archers:
            try:
                values[p] = float(str(scores.get(str(p), "")))
            except ValueError:
                msg = f"{event.archers[p].name}'s score must be a number."
                raise ValueError(msg) from None
        results = event.record_match(values, closest=chosen)
    except stats.TieBreakRequired:
        return _error(TIEBREAK_REQUIRED, TEAM_TIEBREAK_MESSAGE if event.is_team_event else TIEBREAK_MESSAGE)
    except ValueError as exc:
        return _error(VALIDATION, str(exc))

    new = copy.deepcopy(doc)
    new["scores"].setdefault(str(idx), {})[str(match_index)] = {
        "scores": {str(r.archer_index): r.score for r in results},
        "closest": chosen if results[0].decided_by == "closest" else None,
    }
    new["status"] = COMPLETE if event.is_complete else RUNNING
    return _ok({"competitors": _kind(doc), "document": new, "match": _match_view(event, match_index)})


def advance(doc: dict) -> dict:
    """Move on to the next pass, once every match in the current one is scored.

    Parameters
    ----------
    doc : dict
        The event document; the event must have started.

    Returns
    -------
    dict
        Envelope whose data is `{"document": new document on the next pass}`, or a `state`
        error (the event has not started, the pass has unscored matches, or it is the final
        pass; the last two with the core's message).
    """
    if (refusal := _not_started(doc)) is not None:
        return refusal
    event = rebuild_event(doc)
    try:
        event.advance()
    except ValueError as exc:
        return _error(STATE, str(exc))
    new = copy.deepcopy(doc)
    new["current_pass"] = event.current_rotation_index
    return _ok({"document": new})


def _leaderboard_view(row: outputs.LeaderboardRow | outputs.TeamLeaderboardRow) -> dict:
    """One leaderboard row as the text to show (a team's has no handicap fields).

    Parameters
    ----------
    row : h2h.outputs.LeaderboardRow | h2h.outputs.TeamLeaderboardRow
        The row.

    Returns
    -------
    dict
        `archer_index`, `rank`, `name`, `points`, `passes_decided` and, for an archer,
        `starting_handicap` and `to_date_handicap`.
    """
    view = {
        "archer_index": row.archer_index,
        "rank": str(row.rank),
        "name": row.name,
        "points": str(row.points),
        "passes_decided": str(row.passes_decided),
    }
    if isinstance(row, outputs.LeaderboardRow):
        view["starting_handicap"] = f"{row.starting_handicap:g}"
        view["to_date_handicap"] = _one_place(row.to_date_handicap)
    return view


def results(doc: dict) -> dict:
    """The Results view: leaderboard, pairwise results and the per-pass tables.

    Parameters
    ----------
    doc : dict
        The event document; the event must have started.

    Returns
    -------
    dict
        Envelope whose data has `competitors`, `leaderboard` (per row: `archer_index` and the text
        `rank`, `name`, `points`, `passes_decided`, `starting_handicap` (as entered),
        `to_date_handicap` (one place or "-"); a team's rows have no handicap fields), `pairwise` (per pair: `archer_a`, `archer_b`,
        `name_a`, `name_b`, text `wins_a`, `wins_b`, `draw` and `result` ("Draw" or
        "<name> wins")), `passes` (each pass with any scored match: `pass_index`,
        `pass_number`, `groups`, one list of pass-table rows per scored match), and
        `completed_passes`, `n_passes`, `current_pass_number`, `event_complete`,
        `show_start_handicap`; or a `state` error.
    """
    if (refusal := _not_started(doc)) is not None:
        return refusal
    event = rebuild_event(doc)
    pairwise = []
    for pr in event.all_pairwise_results():
        draw = pr.outcome == "draw"
        pairwise.append(
            {
                "archer_a": pr.archer_a,
                "archer_b": pr.archer_b,
                "name_a": event.archers[pr.archer_a].name,
                "name_b": event.archers[pr.archer_b].name,
                "wins_a": str(pr.wins_a),
                "wins_b": str(pr.wins_b),
                "draw": draw,
                "result": "Draw" if draw else f"{event.archers[pr.outcome].name} wins",
            }
        )
    passes = []
    for idx in range(len(event.schedule)):
        groups = [
            [asdict(row) for row in outputs.pass_table_rows(event, found)]
            for found in (event.match_results(idx, m) for m in event.matches(idx))
            if found
        ]
        if groups:
            passes.append({"pass_index": idx, "pass_number": idx + 1, "groups": groups})
    return _ok(
        {
            "competitors": _kind(doc),
            "leaderboard": [_leaderboard_view(row) for row in outputs.leaderboard(event)],
            "pairwise": pairwise,
            "passes": passes,
            "completed_passes": len(event.completed_passes),
            "n_passes": len(event.schedule),
            "current_pass_number": event.current_rotation_index + 1,
            "event_complete": event.is_complete,
            "show_start_handicap": event.update_handicaps,
        }
    )


def archer_results(doc: dict) -> dict:
    """Every archer's section of the Archer results, over the completed passes.

    Parameters
    ----------
    doc : dict
        The event document; the event must have started.

    Returns
    -------
    dict
        Envelope whose data has `competitors`, `sections` (per archer: `archer_index`, `name`, and
        the text `total_score`, `starting_handicap`, `to_date_handicap`, `rows` (`pass_number`,
        `opponent` ("bye" for a bye), `score`, `percentile` ("59.8%"), `start_handicap`,
        `handicap`) and `average` (`score`, `percentile`, `start_handicap`, `handicap`, or None
        with no rows)), and `completed_passes`, `n_passes`, `show_start_handicap`; or a `state`
        error. A team's section (the team results) has `archer_index`, `name`, `members`
        (`[{"name", "handicap" (as entered)}]`), `total_score`, `arrows_shot`, `rows` and
        `average` without any handicap fields.
    """
    if (refusal := _not_started(doc)) is not None:
        return refusal
    event = rebuild_event(doc)
    sections = []
    for section in outputs.archer_results(event):
        averages = section.averages
        if event.is_team_event:
            sections.append(
                {
                    "archer_index": section.archer_index,
                    "name": section.name,
                    "members": [{"name": name, "handicap": f"{handicap:g}"} for name, handicap in section.members],
                    "total_score": str(section.total_score),
                    "arrows_shot": str(section.arrows_shot),
                    "rows": [
                        {
                            "pass_number": str(row.pass_number),
                            "opponent": row.opponent,
                            "score": str(row.score),
                            "percentile": f"{row.percentile * 100:.1f}%",
                        }
                        for row in section.rows
                    ],
                    "average": None
                    if averages is None
                    else {"score": f"{averages.score:.1f}", "percentile": f"{averages.percentile * 100:.1f}%"},
                }
            )
            continue
        sections.append(
            {
                "archer_index": section.archer_index,
                "name": section.name,
                "total_score": str(section.total_score),
                "starting_handicap": f"{section.handicap:g}",
                "to_date_handicap": _one_place(section.to_date_handicap),
                "rows": [
                    {
                        "pass_number": str(row.pass_number),
                        "opponent": row.opponent,
                        "score": str(row.score),
                        "percentile": f"{row.percentile * 100:.1f}%",
                        "start_handicap": f"{row.start_handicap:.1f}",
                        "handicap": _one_place(row.handicap),
                    }
                    for row in section.rows
                ],
                "average": None
                if averages is None
                else {
                    "score": f"{averages.score:.1f}",
                    "percentile": f"{averages.percentile * 100:.1f}%",
                    "start_handicap": f"{averages.start_handicap:.1f}",
                    "handicap": _one_place(averages.handicap),
                },
            }
        )
    return _ok(
        {
            "competitors": _kind(doc),
            "sections": sections,
            "completed_passes": len(event.completed_passes),
            "n_passes": len(event.schedule),
            "show_start_handicap": event.update_handicaps,
        }
    )


def pair_chart(doc: dict, a: int, b: int) -> dict:
    """The distribution chart payload for two archers (`chart_data.build_pair_chart_data`).

    Parameters
    ----------
    doc : dict
        The event document; the event must have started.
    a, b : int
        Two different schedule positions. They need not have met yet (the match view charts
        the pair before their first scored pass).

    Returns
    -------
    dict
        Envelope whose data is the chart payload, or a `validation` or `state` error.
    """
    if (refusal := _not_started(doc)) is not None:
        return refusal
    event = rebuild_event(doc)
    n = len(event.archers)
    if type(a) is not int or type(b) is not int or not (0 <= a < n and 0 <= b < n) or a == b:
        what = "teams" if event.is_team_event else "archers"
        return _error(VALIDATION, f"Choose two different {what} from 0 to {n - 1}.")
    return _ok(chart_data.build_pair_chart_data(event, a, b))


def export(doc: dict, kind: str, now_iso: str) -> dict:
    """A file download: the leaderboard CSV, the archer results CSV or the full PDF report.

    Single match events (Feedback 10) export the match results CSV and the match report PDF.

    Parameters
    ----------
    doc : dict
        The event document; the event must have started.
    kind : str
        "leaderboard_csv", "archer_results_csv" or "results_pdf" (round robin);
        "match_results_csv" or "match_report_pdf" (single match; file names
        "match-results_<stamp>.csv" and "match-report_<stamp>.pdf").
    now_iso : str
        The export time from the browser, ISO-8601 in the user's local time. Its clock time is
        used as written (any UTC offset is dropped, not converted), since the exports show
        local time.

    Returns
    -------
    dict
        Envelope whose data is `{"filename", "mime_type", "encoding": "utf-8" | "base64",
        "content"}` (CSV text, or the PDF bytes in base64), with the Flask app's file names
        (e.g. "leaderboard_20261004-153012.csv"; "team-results_<stamp>.csv" for the team results
        CSV, kind "archer_results_csv"); or a `validation` or `state` error (a state error
        too for an export kind of the other format).
    """
    expected = SINGLE_MATCH if kind in MATCH_EXPORT_KINDS else ROUND_ROBIN
    if (refusal := _not_started(doc, expected)) is not None:
        return refusal
    try:
        now = datetime.fromisoformat(now_iso).replace(tzinfo=None)
    except (TypeError, ValueError):
        return _error(VALIDATION, "now_iso must be an ISO-8601 date and time.")
    stamp = exports.filename_stamp(now)
    if expected == SINGLE_MATCH:
        series = rebuild_series(doc)
        if kind == "match_results_csv":
            content = match_outputs.match_results_csv(series, now)
            return _ok(
                {"filename": f"match-results_{stamp}.csv", "mime_type": "text/csv", "encoding": "utf-8", "content": content}
            )
        pdf = match_outputs.match_report_pdf(series, now)
        return _ok(
            {
                "filename": f"match-report_{stamp}.pdf",
                "mime_type": "application/pdf",
                "encoding": "base64",
                "content": base64.b64encode(pdf).decode("ascii"),
            }
        )
    event = rebuild_event(doc)
    if kind == "leaderboard_csv":
        name, mime, content = f"leaderboard_{stamp}.csv", "text/csv", exports.leaderboard_csv(event, now)
    elif kind == "archer_results_csv":
        prefix = "team-results" if event.is_team_event else "archer-results"
        name, mime, content = f"{prefix}_{stamp}.csv", "text/csv", exports.archer_results_csv(event, now)
    elif kind == "results_pdf":
        pdf = exports.results_pdf(event, now)
        return _ok(
            {
                "filename": f"results_{stamp}.pdf",
                "mime_type": "application/pdf",
                "encoding": "base64",
                "content": base64.b64encode(pdf).decode("ascii"),
            }
        )
    else:
        return _error(
            VALIDATION, f"Unknown export {kind!r}: choose leaderboard_csv, archer_results_csv or results_pdf."
        )
    return _ok({"filename": name, "mime_type": mime, "encoding": "utf-8", "content": content})


def calculator(kind: str, round_codename: str, compound: bool, score: object) -> dict:
    """The score-to-handicap calculator (nothing is stored).

    Reads the choice as the Flask route `handicap_calculator_submit` did, with the same
    messages.

    Parameters
    ----------
    kind : str
        "indoor" or "outdoor".
    round_codename : str
        The archeryutils codename of one of that kind's rounds (from `options`).
    compound : bool
        Shot with a compound bow (true or "yes"; only changes indoor rounds that have a
        compound variant).
    score : object
        The full-round score, as text or a number.

    Returns
    -------
    dict
        Envelope whose data is `{"handicap": float rounded to 1 decimal place, "text": the
        handicap as the page showed it}`, or a `validation` error.
    """
    try:
        rnd = calculator_round(kind, round_codename, compound=compound in (True, "yes"))
    except ValueError as exc:
        return _error(VALIDATION, str(exc))
    try:
        value = float(str(score))
        if not math.isfinite(value):  # "nan" and "inf" parse as floats but are not scores
            raise ValueError(score)
        handicap = stats.handicap_for_round_score(value, rnd)
    except ValueError:
        return _error(VALIDATION, "Enter a valid score for the chosen round.")
    rounded = round(handicap, 1)
    return _ok({"handicap": rounded, "text": str(rounded)})


def _demo_handicap(value: object, label: str) -> float | dict:
    """Check one handicap given to `maths_demo`.

    Parameters
    ----------
    value : object
        The handicap: a JSON number (not a boolean).
    label : str
        "first" or "second", for the message.

    Returns
    -------
    float | dict
        The handicap, or a `validation` error envelope.
    """
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not MIN_HANDICAP <= value <= MAX_HANDICAP
    ):
        return _error(
            VALIDATION,
            f"The {label} handicap must be a number from {MIN_HANDICAP} to {MAX_HANDICAP}.",
        )
    return float(value)


def _demo_archer(
    handicap: float, score: int | None, target: object, n_arrows: int
) -> tuple[dict[float, float], float | None]:
    """One archer's pass distribution and, if a score was given, its percentile.

    Parameters
    ----------
    handicap : float
        The handicap.
    score : int | None
        The pass score, or None.
    target : archeryutils.targets.Target
        The round's target.
    n_arrows : int
        Arrows in the pass.

    Returns
    -------
    tuple[dict[float, float], float | None]
        The distribution (`stats.n_pass_score_distribution`) and `stats.percentile` of the
        score, or None without a score.
    """
    distribution = stats.n_pass_score_distribution(stats.per_arrow_pmf(handicap, target), n_arrows)
    return distribution, None if score is None else stats.percentile(distribution, score)


def maths_demo(
    round_codename: str,
    handicap_a: object,
    handicap_b: object,
    n_arrows: object,
    score_a: object = None,
    score_b: object = None,
) -> dict:
    """The live demo of the How it works page (Feedback 9): two handicaps on one round.

    Nothing is stored. Both archers shoot the round's own target (as in simple setup, without the
    compound variant). Uses the engine's own functions, so the numbers are those of an event.

    Parameters
    ----------
    round_codename : str
        A round from `options()["rounds"]`.
    handicap_a, handicap_b : object
        The two handicaps, JSON numbers from 0 to 150.
    n_arrows : object
        Arrows in the pass, a whole number from 1 to the number of arrows in the round.
    score_a, score_b : object, default=None
        Optional pass scores, whole numbers from 0 to the most the pass can score. The percentile
        and the winner are given only when both are present; a single score gives just its
        percentile.

    Returns
    -------
    dict
        Envelope whose data has `round` (name), `n_arrows`, `max_score`, `x_min`, `x_max`, `y_max`
        (the plot's ranges, covering both curves and any score) and, for `a` and `b`: `handicap`,
        `mean`, `mean_text` (one decimal place), `distribution` (`[{"x": score, "y":
        probability}]` for each whole score in the range), `score`, `percentile` (a fraction) and
        `percentile_text` (a percentage, both archers' told apart, `outputs.percentile_pair_text`),
        the last three None without a score. Also `winner` ("a", "b", "tie" or None) and `summary`
        (a sentence, e.g. "B wins on percentile.", or None). A `validation` error otherwise.
    """
    try:
        setup = RoundSetup(round_codename)
    except (ValueError, TypeError):
        return _error(VALIDATION, "Choose one of the listed rounds.")
    round_arrows = int(setup.round.n_arrows)
    if type(n_arrows) is not int or not 1 <= n_arrows <= round_arrows:
        return _error(VALIDATION, f"Arrows in the pass must be a whole number from 1 to {round_arrows}.")
    handicaps = []
    for value, label in ((handicap_a, "first"), (handicap_b, "second")):
        checked = _demo_handicap(value, label)
        if isinstance(checked, dict):
            return checked
        handicaps.append(checked)
    target = setup.target
    max_score = int(max(target.face_spec.values())) * n_arrows
    scores = []
    for value, label in ((score_a, "first"), (score_b, "second")):
        if value is not None and (type(value) is not int or not 0 <= value <= max_score):
            return _error(VALIDATION, f"The {label} score must be a whole number from 0 to {max_score}.")
        scores.append(value)

    dists, pcts = zip(
        *(_demo_archer(h, sc, target, n_arrows) for h, sc in zip(handicaps, scores, strict=True)),
        strict=True,
    )
    x_min, x_max = chart_data._display_range(dists[0], dists[1], max_score)  # noqa: SLF001
    shot = [sc for sc in scores if sc is not None]
    if shot:
        x_min = max(0, min(x_min, min(shot) - 1))
        x_max = min(max_score, max(x_max, max(shot) + 1))
    if all(p is not None for p in pcts):
        texts = outputs.percentile_pair_text(pcts[0], pcts[1])
    else:
        texts = tuple(None if p is None else f"{p * 100:.1f}%" for p in pcts)

    def archer(i: int) -> dict:
        mean = sum(score * p for score, p in dists[i].items())
        return {
            "handicap": handicaps[i],
            "mean": mean,
            "mean_text": f"{mean:.1f}",
            "distribution": [
                {"x": x, "y": dists[i].get(float(x), 0.0)} for x in range(x_min, x_max + 1)
            ],
            "score": scores[i],
            "percentile": pcts[i],
            "percentile_text": texts[i],
        }

    winner = summary = None
    if all(p is not None for p in pcts):
        try:
            decision = stats.decide_pass_winner(pcts[0], scores[0], pcts[1], scores[1])
        except stats.TieBreakRequired:
            winner = "tie"
            summary = (
                "Tied on percentile and score: the archer whose arrow is closest to the middle "
                "would win."
            )
        else:
            winner = decision.winner
            reason = {"percentile": "percentile", "score": "raw score"}[decision.decided_by]
            summary = f"{winner.upper()} wins on {reason}."
    return _ok(
        {
            "round": setup.round.name,
            "n_arrows": n_arrows,
            "max_score": max_score,
            "x_min": x_min,
            "x_max": x_max,
            "y_max": max(max(d.values()) for d in dists) * 1.15,
            "a": archer(0),
            "b": archer(1),
            "winner": winner,
            "summary": summary,
        }
    )


# --- Single match commands (Feedback 10; UISpec.md 5.4) --------------------------------------


def _match_number(raw: object, label: str) -> int:
    """A match length setting from a form, as a whole number.

    Parameters
    ----------
    raw : object
        The text or number from the form.
    label : str
        What it is, for the message (for example "Arrows per set").

    Returns
    -------
    int
        The number (its range is checked by `MatchSettings`).

    Raises
    ------
    ValueError
        "<label> must be a whole number from 1 to 30, got <value>." if it is not a whole number.
    """
    try:
        return int(str(raw).strip())
    except ValueError:
        msg = f"{label} must be a whole number from {MIN_MATCH_LENGTH} to {MAX_MATCH_LENGTH}, got {raw!r}."
        raise ValueError(msg) from None


def apply_match_setup(doc: dict, form: dict) -> dict:
    """Submit Stage 1 of a single match: the scoring system, match length and target.

    Parameters
    ----------
    doc : dict
        A single match document that has not started (status "setup").
    form : dict
        `{"system": "sets" | "cumulative", "arrows_per_end", "set_points_to_win" (set system),
        "n_ends" (cumulative)}` (text or numbers, each 1 to 30), `"setup_mode"` ("simple" or
        "advanced"; default simple) and `"round"` (an archeryutils codename from
        `options()["rounds"]`, simple setup). Fields of the other system are ignored. In advanced
        setup the shared target is not read and the last simple choice is kept. Feedback 11 adds
        `"competitors"` ("individual", the default, or "team") and, for teams, `"team_size"` (2 to
        6, default 2); `"arrows_per_end"` is then per archer (`options()["match"]["team_defaults"]`).

    Returns
    -------
    dict
        Envelope whose data is `{"competitors", "document": new document at stage 1}` (competitors
        and series cleared), or a `validation` error (the first problem found, with the core's message), or a
        `state` error for a round robin document or once the match has started.
    """
    if (refusal := _format_error(doc, SINGLE_MATCH)) is not None:
        return refusal
    if doc["status"] != SETUP:
        return _error(STATE, ALREADY_STARTED)
    setup_mode = form.get("setup_mode", SIMPLE)
    try:
        competitors = _competitors_form(form)
        team_size = _team_size_form(form) if competitors == TEAM else None
        system = form.get("system")
        if system not in (SETS, CUMULATIVE):
            msg = "Choose a scoring system: the set system or the cumulative system."
            raise ValueError(msg)
        end_label = "Arrows per set" if system == SETS else "Arrows per end"
        arrows = _match_number(form.get("arrows_per_end", ""), end_label)
        if system == SETS:
            settings = MatchSettings(
                system, arrows, set_points_to_win=_match_number(form.get("set_points_to_win", ""), "Set points to win")
            )
        else:
            settings = MatchSettings(system, arrows, n_ends=_match_number(form.get("n_ends", ""), "Number of ends"))
        if setup_mode not in (SIMPLE, ADVANCED):
            msg = f"Setup mode must be Simple or Advanced, got {setup_mode!r}."
            raise ValueError(msg)
        if setup_mode == ADVANCED:
            target = dict(doc["setup"]["target"])  # keep the last simple choice
        else:
            codename = str(form.get("round") or "").strip()
            if not codename:
                msg = "Choose a round."
                raise ValueError(msg)
            target = {"round": RoundSetup(codename).codename}
    except ValueError as exc:
        return _error(VALIDATION, str(exc) or "Invalid input.")
    new = copy.deepcopy(doc)
    new["setup"] = {
        "stage": 1,
        "competitors": competitors,
        "team_size": team_size,
        "setup_mode": setup_mode,
        "target": target,
        "match": settings.as_dict(),
    }
    new = _with_entries(new, [])
    new["series"] = []
    return _ok({"competitors": competitors, "document": new})


def _start_match(doc: dict, entries: list[dict]) -> dict:
    """Submit Stage 2 of a single match: store the two competitors and start the first match.

    Parameters
    ----------
    doc : dict
        A single match document at stage 1 (status "setup").
    entries : list[dict]
        The two checked competitors, as `apply_stage2` builds them.

    Returns
    -------
    dict
        Envelope whose data is `{"document": new document}` at stage 2, status "running", with
        one empty match (`handicap_mode` "start") in `series`, or a `validation` error if the
        core refuses the competitors.
    """
    new = copy.deepcopy(doc)
    new["setup"]["stage"] = 2
    new[_entry_key(doc["setup"])] = entries
    new["series"] = [{"handicap_mode": START, "ends": [], "shoot_off": None}]
    new["status"] = RUNNING
    try:
        rebuild_series(new)
    except ValueError as exc:
        return _error(VALIDATION, str(exc))
    return _ok({"document": new})


def _entry_of(match, mode: str) -> dict:
    """The document `series` entry for a match.

    Parameters
    ----------
    match : h2h.single_match.SingleMatch
        The match.
    mode : str
        Its `handicap_mode`.

    Returns
    -------
    dict
        `{"handicap_mode", "ends": [{"0", "1"}], "shoot_off": None | {"scores", "closest"}}`.
    """
    shoot_off = None
    if match.shoot_off is not None:
        scores = match.shoot_off.scores
        shoot_off = {"scores": {"0": scores[0], "1": scores[1]}, "closest": match.shoot_off.closest}
    return {
        "handicap_mode": mode,
        "ends": [{"0": a, "1": b} for a, b in match.ends],
        "shoot_off": shoot_off,
    }


def _tally_view(series: Series) -> dict:
    """The series tally: `{"wins": [int, int], "text": "Ann 2 - 1 Ben"}`."""
    return {"wins": list(series.tally()), "text": match_outputs.tally_text(series)}


def _rematch_view(series: Series) -> dict:
    """What a rematch would do, for the page after a match.

    Parameters
    ----------
    series : h2h.single_match.Series
        The series.

    Returns
    -------
    dict
        `{"available": bool (the latest match is decided), "modes": ["same", "updated"] or [],
        "handicaps": {"same": [text, text], "updated": [text, text]} or None}`: the handicaps
        each mode would give, as shown (`handicap_used_text`). "updated" is offered to
        individuals only: for teams `modes` is ["same"] and `handicaps` is None (no handicaps are
        shown for teams, AISpec.md 5.11).
    """
    match = series.current
    if not match.is_decided:
        return {"available": False, "modes": [], "handicaps": None}
    if match.is_team:
        return {"available": True, "modes": [SAME], "handicaps": None}
    return {
        "available": True,
        "modes": list(REMATCH_MODES),
        "handicaps": {
            "same": [match_outputs.handicap_used_text(h) for h in match.handicaps],
            "updated": [match_outputs.handicap_used_text(h) for h in match.updated_handicaps()],
        },
    }


def _single_match_view(series: Series, match_index: int) -> dict:
    """One match of the series, as the match page and the series results show it.

    Parameters
    ----------
    series : h2h.single_match.Series
        The rebuilt series.
    match_index : int
        0-based index into `series.matches`.

    Returns
    -------
    dict
        `match_index`, `match_number`, `n_matches`, `is_current` (the latest, the only one that
        can be changed), `handicap_mode`, `settings` (`system`, `arrows_per_end`,
        `set_points_to_win`, `n_ends`), `end_name` ("Set" or "End"), `competitors` (per
        competitor: `position`, `name`, `handicap` as shown, `max_end_score`, `max_shoot_off_score`;
        a team has `members` (`[{"name", "handicap"}]`) instead of `handicap`),
        `rows` (`h2h.match_outputs.MatchRow` fields as text: `number`, `label`, `scores`,
        `percentiles`, `running` (set points or running totals), `points`, `winner`,
        `decided_by`), `set_points` ([int, int] in the set system, else None), `next_entry`
        (`{"index", "label"}` of the set or end to enter next, or None), `correctable_index` (the
        index of the latest set or end, which can be corrected, or None), `shoot_off_due`,
        `shoot_off` (`ShootOffRow` fields, or None), `shoot_off_correctable`, `decided`,
        `winner` (0, 1 or None), `decided_by` ("sets", "total percentile", "total score" or
        "shoot-off"), `result_line` and `match_handicaps` (text, "-" for none; None for teams).
    """
    match = series.matches[match_index]
    state = match.state()
    latest = match_index == len(series.matches) - 1
    count = len(match.ends)
    shoot_off = match_outputs.shoot_off_row(match)
    settings = series.settings
    return {
        "match_index": match_index,
        "match_number": match_index + 1,
        "n_matches": len(series.matches),
        "is_current": latest,
        "handicap_mode": series.modes[match_index],
        "settings": settings.as_dict(),
        "end_name": settings.end_name,
        "competitors": [
            {
                "position": i,
                "name": match.archers[i].name,
                **(
                    {"members": [{"name": m.name, "handicap": f"{m.handicap:g}"} for m in match.archers[i].members]}
                    if match.is_team
                    else {"handicap": match_outputs.handicap_used_text(match.handicaps[i])}
                ),
                "max_end_score": match.max_end_score(i),
                "max_shoot_off_score": match.max_arrow(i),
            }
            for i in (0, 1)
        ],
        "rows": [asdict(row) for row in match_outputs.match_rows(match)],
        "set_points": None if state.points is None else list(state.points),
        "next_entry": (
            {"index": count, "label": f"{settings.end_name} {count + 1}"}
            if latest and not state.ends_complete
            else None
        ),
        "correctable_index": count - 1 if latest and count and match.shoot_off is None else None,
        "shoot_off_due": state.shoot_off_due,
        "shoot_off": None if shoot_off is None else asdict(shoot_off),
        "shoot_off_correctable": latest and shoot_off is not None,
        "decided": state.winner is not None,
        "winner": state.winner,
        "decided_by": state.decided_by,
        "result_line": match_outputs.result_line(match),
        "match_handicaps": None if match.is_team else match_outputs.match_handicap_texts(match),
    }


def _series_kind(series: Series) -> str:
    """str: "team" or "individual", what a series' competitors are."""
    return TEAM if series.current.is_team else INDIVIDUAL


def _current_view(series: Series) -> dict:
    """The data the match page needs: the latest match, the series tally and the rematch choice.

    Parameters
    ----------
    series : h2h.single_match.Series
        The rebuilt series.

    Returns
    -------
    dict
        `{"competitors", "match": _single_match_view of the latest match, "tally": _tally_view,
        "rematch": _rematch_view}`.
    """
    return {
        "competitors": _series_kind(series),
        "match": _single_match_view(series, len(series.matches) - 1),
        "tally": _tally_view(series),
        "rematch": _rematch_view(series),
    }


def single_match(doc: dict) -> dict:
    """The current match of a single match event, as the match page shows it.

    Parameters
    ----------
    doc : dict
        A single match document that has started (Stage 2 submitted).

    Returns
    -------
    dict
        Envelope whose data is `{"competitors", "match": see _single_match_view, "tally":
        {"wins", "text"}, "rematch": {"available", "modes", "handicaps"}}`, or a `state` error.
    """
    if (refusal := _not_started(doc, SINGLE_MATCH)) is not None:
        return refusal
    return _ok(_current_view(rebuild_series(doc)))


def _score_pair(series: Series, scores: object, what: str) -> list[float]:
    """Read a pair of scores from a command's payload.

    Parameters
    ----------
    series : h2h.single_match.Series
        The series (for the competitors' names).
    scores : object
        `{"0": score, "1": score}` (text or numbers).
    what : str
        "score" or "shoot-off score", for the message.

    Returns
    -------
    list[float]
        The two scores in competitor order.

    Raises
    ------
    ValueError
        "<name>'s score must be a number." if one is missing or not a number.
    """
    scores = scores if isinstance(scores, dict) else {}
    values = []
    for i in (0, 1):
        try:
            values.append(float(str(scores.get(str(i), ""))))
        except ValueError:
            msg = f"{series.archers[i].name}'s {what} must be a number."
            raise ValueError(msg) from None
    return values


def _saved(doc: dict, series: Series) -> dict:
    """A copy of the document with the latest match's scores and the status brought up to date.

    Parameters
    ----------
    doc : dict
        The document the command received.
    series : h2h.single_match.Series
        The series after the command changed it.

    Returns
    -------
    dict
        The new document: its last `series` entry is rewritten from the model and `status` is
        "complete" while the latest match is decided, else "running".
    """
    new = copy.deepcopy(doc)
    new["series"][-1] = _entry_of(series.current, series.modes[-1])
    new["status"] = COMPLETE if series.current.is_decided else RUNNING
    return new


def record_end(doc: dict, index: int | None, scores: dict) -> dict:
    """Enter the next set or end of the current match, or correct the latest one.

    Parameters
    ----------
    doc : dict
        A started single match document.
    index : int | None
        0-based index of the set or end: the next one (`next_entry["index"]`), or the latest
        entered (`correctable_index`) to correct it. None means the next one.
    scores : dict
        `{"0": score, "1": score}` (competitor position -> text or number), each 0 to that
        competitor's `max_end_score`.

    Returns
    -------
    dict
        Envelope whose data is `{"document": new document, "match", "tally", "rematch"}` (see
        `single_match`); or a `validation` error (a score that is not a whole number in range, a
        bad index); or a `state` error (the match is decided, a shoot-off is due or entered, or
        `index` is not the next or the latest). Nothing is changed when it is refused.
    """
    if (refusal := _not_started(doc, SINGLE_MATCH)) is not None:
        return refusal
    series = rebuild_series(doc)
    try:
        series.current.record_end(_score_pair(series, scores, "score"), index)
    except MatchStateError as exc:
        return _error(STATE, str(exc))
    except ValueError as exc:
        return _error(VALIDATION, str(exc))
    return _ok({"document": _saved(doc, series), **_current_view(series)})


def record_shoot_off(doc: dict, scores: dict, closest: int | None = None) -> dict:
    """Enter (or correct) the shoot-off of the current match.

    Parameters
    ----------
    doc : dict
        A started single match document whose latest match needs a shoot-off.
    scores : dict
        `{"0": score, "1": score}`, each 0 to that competitor's `max_shoot_off_score`.
    closest : int | None, default=None
        The position (0 or 1) of the competitor whose arrow was closest to the middle; used, and
        stored, only when the percentile and score are both tied.

    Returns
    -------
    dict
        Envelope whose data is `{"document", "match", "tally", "rematch"}`; or a
        `tiebreak_required` error (percentile and score tie and `closest` is None; its message
        says "team" for a team match); or a `validation` error; or a `state` error (no
        shoot-off is due).
    """
    if (refusal := _not_started(doc, SINGLE_MATCH)) is not None:
        return refusal
    series = rebuild_series(doc)
    try:
        series.current.record_shoot_off(_score_pair(series, scores, "shoot-off score"), closest)
    except stats.TieBreakRequired:
        message = TEAM_SHOOT_OFF_TIE_MESSAGE if series.current.is_team else SHOOT_OFF_TIE_MESSAGE
        return _error(TIEBREAK_REQUIRED, message)
    except MatchStateError as exc:
        return _error(STATE, str(exc))
    except ValueError as exc:
        return _error(VALIDATION, str(exc))
    return _ok({"document": _saved(doc, series), **_current_view(series)})


def rematch(doc: dict, mode: str) -> dict:
    """Start a rematch once the latest match is decided.

    Parameters
    ----------
    doc : dict
        A started single match document.
    mode : str
        "same" (each archer keeps the handicap used in the match just finished) or "updated"
        (each archer's match handicap of that match, to 1 decimal place, 0 to 150).

    Returns
    -------
    dict
        Envelope whose data is `{"document": new document with one more match, status
        "running", "match", "tally", "rematch"}`; or a `validation` error for an unknown mode; or
        a `state` error if the latest match is not decided.
    """
    if (refusal := _not_started(doc, SINGLE_MATCH)) is not None:
        return refusal
    series = rebuild_series(doc)
    try:
        series.rematch(mode)
    except MatchStateError as exc:
        return _error(STATE, str(exc))
    except ValueError as exc:
        return _error(VALIDATION, str(exc))
    new = copy.deepcopy(doc)
    new["series"].append(_entry_of(series.current, mode))
    new["status"] = RUNNING
    return _ok({"document": new, **_current_view(series)})


def series_results(doc: dict) -> dict:
    """The series tally and every match with its handicaps, result and table.

    Parameters
    ----------
    doc : dict
        A started single match document.

    Returns
    -------
    dict
        Envelope whose data is `{"competitors", "tally": {"wins", "text"}, "matches":
        [_single_match_view of each match, oldest first]}`, or a `state` error.
    """
    if (refusal := _not_started(doc, SINGLE_MATCH)) is not None:
        return refusal
    series = rebuild_series(doc)
    return _ok(
        {
            "competitors": _series_kind(series),
            "tally": _tally_view(series),
            "matches": [_single_match_view(series, k) for k in range(len(series.matches))],
        }
    )


def match_chart(doc: dict, match_index: int) -> dict:
    """The distribution chart payload of one match (`chart_data.build_match_chart_data`).

    Parameters
    ----------
    doc : dict
        A started single match document.
    match_index : int
        0-based index of the match in the series.

    Returns
    -------
    dict
        Envelope whose data is the chart payload, or a `validation` error for a bad index, or a
        `state` error.
    """
    if (refusal := _not_started(doc, SINGLE_MATCH)) is not None:
        return refusal
    series = rebuild_series(doc)
    count = len(series.matches)
    if type(match_index) is not int or not 0 <= match_index < count:
        return _error(VALIDATION, f"The series has matches 0 to {count - 1}, not {match_index!r}.")
    return _ok(chart_data.build_match_chart_data(series.matches[match_index]))


_COMMANDS = {
    "options": options,
    "new_document": new_document,
    "apply_stage1": apply_stage1,
    "stage2_info": stage2_info,
    "apply_stage2": apply_stage2,
    "redraw": redraw,
    "pairings": pairings,
    "start_event": start_event,
    "overview": overview,
    "match": match,
    "record_match": record_match,
    "advance": advance,
    "results": results,
    "archer_results": archer_results,
    "pair_chart": pair_chart,
    "export": export,
    "calculator": calculator,
    "maths_demo": maths_demo,
    "validate_document": validate_document,
    "apply_match_setup": apply_match_setup,
    "single_match": single_match,
    "record_end": record_end,
    "record_shoot_off": record_shoot_off,
    "rematch": rematch,
    "series_results": series_results,
    "match_chart": match_chart,
    "team_arrows": team_arrows,
}


def call(command: str, payload_json: str) -> str:
    """Run one command for the browser: JSON text in, JSON text out (UISpec.md 5.1).

    Parameters
    ----------
    command : str
        A command name, e.g. "record_match".
    payload_json : str
        JSON object of the command's keyword arguments, e.g. `{"doc": {...}, "match_index": 0,
        "scores": {"0": 100, "3": 98}, "closest": null}`.

    Returns
    -------
    str
        The command's envelope as JSON (NaN and infinity refused). Anything unexpected (an
        unknown command, malformed arguments, a bug) becomes an `internal` error rather than
        an exception, so the UI always receives an envelope.
    """
    if command not in _COMMANDS:
        return json.dumps(_error(INTERNAL, f"Unknown command {command!r}."))
    try:
        payload = json.loads(payload_json)
        return json.dumps(_COMMANDS[command](**payload), allow_nan=False)
    except Exception as exc:  # noqa: BLE001 - every failure must reach the UI as an envelope
        return json.dumps(_error(INTERNAL, f"{command} failed: {type(exc).__name__}: {exc}"))
