"""Tests for h2h.exports (CSV and PDF) and the export routes."""

import csv
import io
import re
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path

import pypdf

from h2h import exports, outputs
from h2h.models import Archer, Bowstyle, Event
from h2h.rotation import build_schedule

from .helpers import PORTSMOUTH

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 10, 4, 15, 30, 12)
STAMP = "2026-10-04 15:30:12"
FILE_STAMP = "20261004-153012"

LEADERBOARD_HEADER = [
    "Rank", "Archer", "Points", "Passes decided", "Starting handicap", "To-date handicap", "Exported",
]
ARCHER_RESULTS_HEADER = [
    "Archer", "Starting handicap", "To-date handicap", "Pass", "Opponent", "Score",
    "Percentile (%)", "Handicap of score", "Exported",
]


def ended(header):
    """A header as a complete event's export has it: "End handicap" for "To-date handicap" (Feedback 8)."""
    return ["End handicap" if name == "To-date handicap" else name for name in header]


def make_event(names, rotations=None, n_pass=12, handicap_step=7):
    """An Event of the named archers (distinct handicaps) with a round-robin schedule."""
    archers = [Archer(n, 20 + handicap_step * i, Bowstyle.RECURVE) for i, n in enumerate(names)]
    n = len(names)
    rotations = rotations or (n if n % 2 else n - 1)
    return Event(archers, n_pass, PORTSMOUTH, build_schedule(n, rotations))


def play(event, upto=None, score_fn=lambda archer, i: 70 + 3 * archer + i):
    """Score the first `upto` passes (default all), advancing between them."""
    upto = len(event.schedule) if upto is None else upto
    for i in range(upto):
        for match in event.matches(i):
            event.record_match({p: score_fn(p, i) for p in match if p is not None})
        if i < len(event.schedule) - 1:
            event.advance()


def rows_of(text):
    """Parse CSV text into rows, the way a spreadsheet or pandas would."""
    return list(csv.reader(io.StringIO(text, newline="")))


def pdf_text(data):
    """All the text of a PDF (pages joined) and its page count."""
    reader = pypdf.PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() for page in reader.pages), len(reader.pages)


def to_date_cell(handicap):
    """How a CSV shows a to-date handicap: one decimal place, or empty."""
    return "" if handicap is None else f"{handicap:.1f}"


# --- dependencies ----------------------------------------------------------------------


def test_fpdf2_and_pypdf_are_declared_dependencies_and_import():
    """fpdf2 is a runtime dependency, pypdf a dev one; both import on this Python."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert any(d.startswith("fpdf2") for d in project["project"]["dependencies"])
    assert any(d.startswith("pypdf") for d in project["dependency-groups"]["dev"])
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert 'name = "fpdf2"' in lock and 'name = "pypdf"' in lock
    import fpdf  # noqa: F401


def test_importing_the_bridge_does_not_import_fpdf2():
    """fpdf2 is imported on the first PDF, so the browser can install it lazily (decision D16)."""
    code = "import sys, h2h.bridge; print('fpdf' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"


# --- CSV ---------------------------------------------------------------------------------


def test_leaderboard_csv_has_the_header_the_handicaps_and_the_stamp_on_every_row():
    """The agreed header; each row equals the on-page leaderboard plus both handicaps and the time."""
    event = make_event(["Ann", "Ben", "Cat", "Dan"])
    play(event)
    rows = rows_of(exports.leaderboard_csv(event, NOW))
    assert rows[0] == ended(LEADERBOARD_HEADER)
    expected = [
        [str(r.rank), r.name, str(r.points), str(r.passes_decided), f"{r.starting_handicap:g}",
         to_date_cell(r.to_date_handicap), STAMP]
        for r in outputs.leaderboard(event)
    ]
    assert rows[1:] == expected and len(expected) == 4
    assert all(row[-1] == STAMP for row in rows[1:])


def test_archer_results_csv_is_a_tidy_table_with_both_handicaps_and_the_stamp():
    """One row per archer per completed pass, the two handicaps repeated, no Average rows."""
    event = make_event(["Ann", "Ben", "Cat", "Dan"])
    play(event)
    rows = rows_of(exports.archer_results_csv(event, NOW))
    assert rows[0] == ended(ARCHER_RESULTS_HEADER)
    expected = []
    for section in outputs.archer_results(event):
        for r in section.rows:
            expected.append(
                [section.name, f"{section.handicap:g}", to_date_cell(section.to_date_handicap),
                 str(r.pass_number), r.opponent, str(r.score), f"{r.percentile * 100:.1f}",
                 f"{r.handicap:.1f}", STAMP]
            )
    assert rows[1:] == expected and len(expected) == 12  # 4 archers x 3 passes
    assert not any("Average" in cell for row in rows for cell in row)
    ann = [row for row in rows[1:] if row[0] == "Ann"]
    assert len({(row[1], row[2]) for row in ann}) == 1  # the same two values on each of Ann's rows


def test_the_to_date_handicap_in_the_csv_is_the_equivalent_handicap_of_the_total():
    """After the last pass it is the whole-round handicap of the archer's total (one decimal place)."""
    event = make_event(["Ann", "Ben", "Cat", "Dan"])
    play(event)
    rows = rows_of(exports.archer_results_csv(event, NOW))[1:]
    for section in outputs.archer_results(event):
        mine = [row for row in rows if row[0] == section.name]
        assert {row[2] for row in mine} == {f"{section.to_date_handicap:.1f}"}
        assert section.arrows_shot == 36


def test_a_name_with_a_comma_and_a_quote_round_trips():
    """Standard CSV quoting keeps awkward names intact."""
    event = make_event(['O"Brien, Sam', "Ben"], rotations=1)
    play(event)
    parsed = rows_of(exports.archer_results_csv(event, NOW))
    assert {row[0] for row in parsed[1:]} == {'O"Brien, Sam', "Ben"}
    assert {row[4] for row in parsed[1:]} == {'O"Brien, Sam', "Ben"}
    board = rows_of(exports.leaderboard_csv(event, NOW))
    assert {row[1] for row in board[1:]} == {'O"Brien, Sam', "Ben"}


def test_a_partly_scored_pass_is_not_in_the_csv_and_an_unscored_event_gives_just_the_header():
    """Only completed passes are exported; no completed pass means an empty to-date handicap."""
    event = make_event(["Ann", "Ben", "Cat", "Dan"])
    assert len(rows_of(exports.archer_results_csv(event, NOW))) == 1
    board = rows_of(exports.leaderboard_csv(event, NOW))[1:]
    assert [r[2] for r in board] == ["0", "0", "0", "0"]
    assert [r[5] for r in board] == ["", "", "", ""]  # no to-date handicap yet

    first, second = event.matches(0)
    event.record_match({p: 80 + p for p in first})
    assert len(rows_of(exports.archer_results_csv(event, NOW))) == 1  # pass 1 is still incomplete
    event.record_match({p: 80 + p for p in second})
    assert len(rows_of(exports.archer_results_csv(event, NOW))) == 1 + 4


def test_csv_is_plain_utf8_without_a_byte_order_mark_and_numbers_are_plain():
    """Clean column names for pandas; percentiles are numbers; a zero score's handicap is empty."""
    event = make_event(["Zoë", "Ben"], rotations=2)
    event.record_match({0: 100, 1: 0})
    event.advance()
    event.record_match({0: 90, 1: 80})
    text = exports.archer_results_csv(event, NOW)
    assert not text.startswith("﻿")
    assert text.encode("utf-8").decode("utf-8") == text
    assert "Zoë" in text
    rows = rows_of(text)[1:]
    for row in rows:
        assert re.fullmatch(r"\d+\.\d", row[6]), row  # 59.8, no % sign
    zero_row = next(row for row in rows if row[0] == "Ben" and row[5] == "0")
    assert zero_row[7] == ""
    assert next(row for row in rows if row[5] == "90")[7] != ""


def test_a_zero_total_leaves_the_to_date_cell_empty():
    """A total of 0 has no handicap: empty, not 'None' or '-'."""
    event = make_event(["Ann", "Ben"], rotations=1)
    event.record_match({0: 0, 1: 5})
    rows = rows_of(exports.archer_results_csv(event, NOW))[1:]
    assert next(r for r in rows if r[0] == "Ann")[2] == ""
    assert next(r for r in rows if r[0] == "Ben")[2] != ""


def test_the_default_export_time_is_now():
    """Without a clock argument the stamp is the current local time (to the second)."""
    event = make_event(["Ann", "Ben"], rotations=1)
    before = datetime.now().replace(microsecond=0)
    stamp = rows_of(exports.leaderboard_csv(event))[1][-1]
    after = datetime.now()
    assert before <= datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S") <= after


def test_stamp_helpers_format_the_time_for_a_file_and_for_a_filename():
    """2026-10-04 15:30:12 and 20261004-153012."""
    assert exports.timestamp_text(NOW) == STAMP
    assert exports.filename_stamp(NOW) == FILE_STAMP


# --- PDF ---------------------------------------------------------------------------------


def test_pdf_is_a_valid_pdf_with_the_stamp_the_handicaps_and_every_archer():
    """pypdf reads it and finds the title, the stamp, both handicap headings and each archer's heading."""
    event = make_event(["Ann", "Ben", "Cat", "Dan"])
    play(event)
    data = exports.results_pdf(event, NOW)
    assert data.startswith(b"%PDF-")
    text, pages = pdf_text(data)
    assert pages >= 1
    assert "Handicapped H2H results" in text
    assert f"Exported {STAMP}" in text
    assert "3 of 3 passes completed" in text
    flat = " ".join(text.split())  # a long column heading may wrap inside its cell
    for heading in ("Rank", "Archer", "Points", "Passes decided", "Starting handicap", "End handicap",
                    "Pass", "Opponent", "Score", "Percentile"):
        assert heading in flat, heading
    for section in outputs.archer_results(event):
        heading = (
            f"{section.name} - total score {section.total_score} - starting handicap "
            f"{section.handicap:g} - end handicap {section.to_date_handicap:.1f}"
        )
        assert heading in " ".join(text.split())
    assert text.count("Average") == 4
    assert "to-date" not in flat.lower()


def test_a_running_event_says_to_date_and_a_complete_one_says_end():
    """Feedback 8 (Assumption 62): the CSV headers and the PDF name the handicap over every arrow so far
    "to-date" until the last pass is completed, then "end"; the values do not change."""
    running = make_event(["Ann", "Ben", "Cat", "Dan"])
    play(running, upto=2)
    assert not running.is_complete
    assert rows_of(exports.leaderboard_csv(running, NOW))[0] == LEADERBOARD_HEADER
    assert rows_of(exports.archer_results_csv(running, NOW))[0] == ARCHER_RESULTS_HEADER
    flat = " ".join(pdf_text(exports.results_pdf(running, NOW))[0].split())
    assert "To-date handicap" in flat and "to-date handicap" in flat and "End handicap" not in flat

    complete = make_event(["Ann", "Ben", "Cat", "Dan"])
    play(complete)
    assert complete.is_complete
    for text in (exports.leaderboard_csv(complete, NOW), exports.archer_results_csv(complete, NOW)):
        assert "End handicap" in rows_of(text)[0] and "To-date" not in text
    flat = " ".join(pdf_text(exports.results_pdf(complete, NOW))[0].split())
    assert "End handicap" in flat and "end handicap" in flat and "to-date" not in flat.lower()
    assert [row[5] for row in rows_of(exports.leaderboard_csv(complete, NOW))[1:]] == [
        to_date_cell(r.to_date_handicap) for r in outputs.leaderboard(complete)
    ]


def test_a_long_pdf_flows_onto_further_pages_with_each_archer_listed_once():
    """Eight archers over seven passes: more than one page, one heading per archer."""
    names = [f"Archer{i}" for i in range(8)]
    event = make_event(names)
    play(event)
    text, pages = pdf_text(exports.results_pdf(event, NOW))
    assert pages > 1
    for name in names:
        assert len(re.findall(rf"{name} - total score", text)) == 1


def test_a_name_outside_latin1_does_not_raise_and_shows_a_question_mark():
    """The built-in font covers Latin-1 only; other characters become '?'."""
    event = make_event(["Łukasz", "Zoë"], rotations=1)
    play(event)
    text, _ = pdf_text(exports.results_pdf(event, NOW))
    assert "?ukasz - total score" in text
    assert "Łukasz" not in text


def test_pdf_for_an_event_with_nothing_scored_still_builds_with_a_dash_for_to_date():
    """Headings and an empty state rather than an error."""
    event = make_event(["Ann", "Ben", "Cat", "Dan"])
    text, _ = pdf_text(exports.results_pdf(event, NOW))
    assert "0 of 3 passes completed" in text
    assert text.count("No completed pass yet.") == 4
    assert "to-date handicap -" in " ".join(text.split())


# --- Feedback 7: Pass starting handicap in the archer-results CSV and the PDF ---------------------


def make_updating_event(update=True, rotations=3):
    """Four archers over a round robin, handicap updating on (lookback 1, start weight 2) or off."""
    archers = [Archer(n, 20 + 7 * i, Bowstyle.RECURVE) for i, n in enumerate(["Ann", "Ben", "Cat", "Dan"])]
    event = Event(
        archers, 12, PORTSMOUTH, build_schedule(4, rotations), update_handicaps=update,
        n_lookback=1 if update else None, start_weight=2 if update else None,
    )
    for i in range(rotations):
        for match in event.matches(i):
            event.record_match({p: 80 + 8 * i + 3 * p for p in match})
        if i < rotations - 1:
            event.advance()
    return event


UPDATING_ARCHER_HEADER = [  # a complete event's, so "End handicap"
    "Archer", "Starting handicap", "End handicap", "Pass", "Opponent", "Score",
    "Percentile (%)", "Pass starting handicap", "Handicap of score", "Exported",
]


def test_the_archer_results_csv_gains_the_pass_starting_handicap_column_when_updating():
    """The agreed ten columns, each row's value equal to the model's one-decimal text."""
    event = make_updating_event()
    rows = rows_of(exports.archer_results_csv(event, NOW))
    assert rows[0] == UPDATING_ARCHER_HEADER
    for section in outputs.archer_results(event):
        mine = [row for row in rows[1:] if row[0] == section.name]
        assert [row[7] for row in mine] == [f"{r.start_handicap:.1f}" for r in section.rows]
        assert mine[0][7] == f"{event.archers[section.archer_index].handicap:.1f}"  # pass 1: as entered
        assert mine[1][7] != mine[0][7]  # the handicap moved
        assert {row[-1] for row in mine} == {STAMP}
        assert [row[8] for row in mine] == [f"{r.handicap:.1f}" for r in section.rows]  # Handicap of score


def test_with_updating_off_the_archer_results_csv_is_exactly_the_previous_nine_columns():
    """Header and rows unchanged."""
    event = make_updating_event(update=False)
    rows = rows_of(exports.archer_results_csv(event, NOW))
    assert rows[0] == ended(ARCHER_RESULTS_HEADER) and all(len(row) == 9 for row in rows)
    assert "Pass starting handicap" not in exports.archer_results_csv(event, NOW)


def test_the_leaderboard_csv_is_unchanged_by_updating():
    """Only the per-pass tables gain the column."""
    event = make_updating_event()
    assert rows_of(exports.leaderboard_csv(event, NOW))[0] == ended(LEADERBOARD_HEADER)


def test_the_pdf_has_the_pass_starting_handicap_in_the_archer_tables_only_when_updating():
    """Heading and averages with updating on; none of that text with it off."""
    on = pdf_text(exports.results_pdf(make_updating_event(), NOW))[0]
    flat = " ".join(on.split())
    assert flat.count("Pass starting handicap") == 4  # one table per archer
    off = pdf_text(exports.results_pdf(make_updating_event(update=False), NOW))[0]
    assert "Pass starting handicap" not in " ".join(off.split())


def test_the_pdf_average_row_includes_the_mean_pass_starting_handicap():
    """Each archer's Average row ends with the mean start handicap, then the mean handicap."""
    event = make_updating_event()
    text = pdf_text(exports.results_pdf(event, NOW))[0]
    for section in outputs.archer_results(event):
        average = section.averages
        expected = (
            f"Average {average.score:.1f} {average.percentile * 100:.1f}% "
            f"{average.start_handicap:.1f} {average.handicap:.1f}"
        )
        assert expected in " ".join(text.split())
