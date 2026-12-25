"""Tests for team outputs, exports and chart data (Feedback 11, AISpec.md 5.11)."""

import csv
import dataclasses
import io
from datetime import datetime

import pypdf

from h2h import chart_data, exports, outputs
from h2h.models import Archer, Bowstyle, Event, Team
from h2h.rotation import build_schedule

from .helpers import PORTSMOUTH

NOW = datetime(2026, 10, 4, 15, 30, 12)
STAMP = "2026-10-04 15:30:12"

# A 3-team event of pairs, byes shot, three passes of 3 arrows each per archer.
TEAMS = [
    Team("Archers A", [Archer("Ann", 30, Bowstyle.RECURVE), Archer("Abe", 45, Bowstyle.COMPOUND)]),
    Team("Bowmen B", [Archer("Bea", 25, Bowstyle.RECURVE), Archer("Bob", 50, Bowstyle.BAREBOW)]),
    Team("Cadets C", [Archer("Cal", 60, Bowstyle.LONGBOW), Archer("Cy", 70, Bowstyle.RECURVE)]),
]
SCORES = {0: [52, 50, 48], 1: [45, 40, 44], 2: [30, 28, 32]}


def played_event(passes=3):
    """The 3-team event with the first `passes` passes scored (advancing between them)."""
    event = Event([Team(t.name, list(t.members)) for t in TEAMS], 3, PORTSMOUTH, build_schedule(3, 3))
    for i in range(passes):
        for match in event.matches(i):
            players = [p for p in match if p is not None]
            event.record_match({p: SCORES[p][i] for p in players}, closest=players[0] if len(players) == 2 else None)
        if i < 2:
            event.advance()
    return event


def rows_of(text):
    """Parse CSV text into rows."""
    return list(csv.reader(io.StringIO(text, newline="")))


def pdf_text(pdf_bytes):
    """All the text of a PDF, page by page, joined."""
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() for page in reader.pages)


def test_the_team_leaderboard_has_no_handicap_fields():
    """Rows hold rank, name, points and passes decided only, ranked as for archers."""
    event = played_event()
    rows = outputs.leaderboard(event)
    assert [f.name for f in dataclasses.fields(rows[0])] == ["rank", "archer_index", "name", "points", "passes_decided"]
    assert [(r.rank, r.name) for r in rows] == [(1, "Archers A"), (2, "Cadets C"), (3, "Bowmen B")]
    assert [(r.points, r.passes_decided) for r in rows] == [(2, 2), (1, 2), (0, 2)]  # one pass each is a bye


def test_team_results_hold_the_members_and_a_per_pass_table_without_handicaps():
    """A team section names the members with starting handicaps; its rows and average have no handicaps."""
    event = played_event()
    sections = outputs.archer_results(event)
    assert [s.name for s in sections] == ["Archers A", "Bowmen B", "Cadets C"]
    first = sections[0]
    assert first.members == [("Ann", 30.0), ("Abe", 45.0)]
    assert len(first.rows) == 3 and first.arrows_shot == 3 * 6  # three 6-arrow team passes
    assert [f.name for f in dataclasses.fields(first.rows[0])] == ["pass_number", "opponent", "score", "percentile"]
    assert [f.name for f in dataclasses.fields(first.averages)] == ["score", "percentile"]
    assert first.total_score == sum(row.score for row in first.rows)
    assert first.averages.score == first.total_score / len(first.rows)
    assert sorted(row.opponent for row in first.rows) == ["Bowmen B", "Cadets C", "bye"]


def test_team_pass_table_rows_have_no_handicaps():
    """The pass table has team, score, percentile and winner only."""
    event = played_event(1)
    match = event.matches(0)[0]
    rows = outputs.pass_table_rows(event, event.match_results(0, match))
    assert [f.name for f in dataclasses.fields(rows[0])] == ["archer", "score", "percentile", "winner"]
    assert {r.winner for r in rows} == {"Yes", "No"}


def test_team_csv_headers_say_team_and_have_no_handicap_columns():
    """Both CSVs use Team and leave out every handicap column."""
    event = played_event()
    board = rows_of(exports.leaderboard_csv(event, NOW))
    assert board[0] == ["Rank", "Team", "Members", "Points", "Passes decided", "Exported"]
    assert board[1] == ["1", "Archers A", "Ann; Abe", "2", "2", STAMP]
    results = rows_of(exports.archer_results_csv(event, NOW))
    assert results[0] == ["Team", "Members", "Pass", "Opponent", "Score", "Percentile (%)", "Exported"]
    assert results[1][:2] == ["Archers A", "Ann; Abe"]
    assert len(results) == 1 + 3 * 3  # a row per team per pass, byes included
    assert all(len(r) == 7 for r in results)
    assert not any("andicap" in cell for row in board + results for cell in row)


def test_the_individual_csv_headers_are_unchanged():
    """An event of archers still exports the Archer headers with handicap columns."""
    archers = [Archer("A", 30, Bowstyle.RECURVE), Archer("B", 40, Bowstyle.RECURVE)]
    event = Event(archers, 12, PORTSMOUTH, build_schedule(2, 1))
    assert rows_of(exports.leaderboard_csv(event, NOW))[0][1] == "Archer"
    assert "Starting handicap" in rows_of(exports.archer_results_csv(event, NOW))[0]


def test_the_team_pdf_lists_each_teams_members_with_handicaps():
    """The PDF says Team, lists members and their starting handicaps, and has no handicap columns."""
    text = pdf_text(exports.results_pdf(played_event(), NOW))
    assert "3 teams of 2, 3 arrows per archer per pass (6 per team)." in text.replace("\n", " ")
    for line in ("Members: Ann (handicap 30), Abe (handicap 45)", "Members: Bea (handicap 25), Bob (handicap 50)",
                 "Members: Cal (handicap 60), Cy (handicap 70)"):
        assert line in text.replace("\n", " ")
    assert "Rank Team Points" in text.replace("\n", " ") and "Archer " not in text.replace("Archers A", "")
    assert "To-date" not in text and "End handicap" not in text


def test_the_team_chart_legend_names_the_members_handicaps():
    """The legend reads 'Archers A (handicaps 30, 45)'; the curves are the teams' distributions."""
    event = played_event(1)
    data = chart_data.build_pair_chart_data(event, 0, 1)
    assert data["archer_a"]["legend"] == "Archers A (handicaps 30, 45)"
    assert data["archer_b"]["legend"] == "Bowmen B (handicaps 25, 50)"
    assert abs(sum(p["y"] for p in data["distribution_a"]) - 1) < 0.5
    assert data["x_max"] <= event.max_score_for(0)
