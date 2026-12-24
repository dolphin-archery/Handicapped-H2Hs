"""Tests of the single match outputs and exports (task 79)."""

import csv
import io
import subprocess
import sys
from datetime import datetime

import pypdf

from h2h import match_outputs as mo
from h2h import outputs, stats
from h2h.models import Archer, Bowstyle, RoundSetup
from h2h.single_match import CUMULATIVE, SAME, SETS, MatchSettings, Series

NOW = datetime(2026, 10, 4, 15, 30, 12)
STAMP = "2026-10-04 15:30:12"
PORTSMOUTH = RoundSetup("portsmouth")


def new_series(settings=None, handicaps=(35.0, 35.0)):
    """A series of two recurve archers on Portsmouth (default: set system, first to 6)."""
    pair = [Archer("Ann", handicaps[0], Bowstyle.RECURVE), Archer("Ben", handicaps[1], Bowstyle.RECURVE)]
    return Series(settings or MatchSettings(SETS, 3, set_points_to_win=6), pair, PORTSMOUTH)


def six_two():
    """A series whose first match Ann wins 6-2 on sets (2-0, 2-0, 0-2, 2-0)."""
    series = new_series()
    for scores in ([28, 20], [28, 20], [20, 28], [28, 20]):
        series.current.record_end(scores)
    return series


def five_five_shoot_off():
    """A series whose first match is level at 5-5 and Ann wins the shoot-off."""
    series = new_series()
    for scores in ([28, 26], [26, 28], [27, 27], [27, 27], [27, 27]):
        series.current.record_end(scores)
    series.current.record_shoot_off([10, 9])
    return series


def cumulative():
    """A series whose first match is a two-end cumulative match that Ann wins on total percentile."""
    series = new_series(MatchSettings(CUMULATIVE, 3, n_ends=2))
    series.current.record_end([27, 20])
    series.current.record_end([25, 22])
    return series


def test_rows_and_result_line_of_a_six_two_set_match():
    """The set table shows scores, percentiles and the running set points; the line says 6-2."""
    match = six_two().current
    rows = mo.match_rows(match)
    assert [r.label for r in rows] == ["Set 1", "Set 2", "Set 3", "Set 4"]
    assert [r.scores for r in rows][0] == ["28", "20"]
    assert [r.running for r in rows] == [["2", "0"], ["4", "0"], ["4", "2"], ["6", "2"]]
    assert [r.points for r in rows] == [["2", "0"], ["2", "0"], ["0", "2"], ["2", "0"]]
    assert [r.winner for r in rows] == [0, 0, 1, 0]
    assert rows[0].decided_by == "percentile"
    assert tuple(rows[0].percentiles) == outputs.percentile_pair_text(*match.end_percentiles(0))
    assert float(rows[0].percentiles[0].rstrip("%")) > float(rows[0].percentiles[1].rstrip("%"))
    assert mo.result_line(match) == "Ann won 6-2 on set points."
    assert mo.shoot_off_row(match) is None
    assert mo.tally_text(six_two()) == "Ann 1 - 0 Ben"


def test_result_line_of_a_match_decided_by_a_shoot_off():
    """Level at 5-5, the shoot-off row and line name the winner and the step."""
    match = five_five_shoot_off().current
    assert mo.result_line(match) == "Ann won the shoot-off (higher percentile) after 5-5 on set points."
    shoot = mo.shoot_off_row(match)
    assert (shoot.scores, shoot.winner, shoot.decided_by, shoot.closest) == (["10", "9"], 0, "percentile", None)
    assert [r.running for r in mo.match_rows(match)][-1] == ["5", "5"]
    assert [r.winner for r in mo.match_rows(match)][2:] == [None, None, None]  # drawn sets


def test_rows_and_result_line_of_a_cumulative_match():
    """Cumulative rows show running totals and running total percentiles; the line gives the percentiles."""
    match = cumulative().current
    rows = mo.match_rows(match)
    assert [r.label for r in rows] == ["End 1", "End 2"]
    assert [r.running for r in rows] == [["27", "20"], ["52", "42"]]
    assert all(r.points is None and r.winner is None for r in rows)
    pair = outputs.percentile_pair_text(*match.end_percentiles(1))
    assert tuple(rows[1].percentiles) == pair
    assert mo.result_line(match) == f"Ann won on total percentile ({pair[0]} to {pair[1]})."


def test_result_line_for_total_score_shoot_off_and_undecided():
    """Equal percentiles go to the higher total; equal totals to a shoot-off; no line before a decision."""
    series = new_series(MatchSettings(CUMULATIVE, 3, n_ends=1))
    assert mo.result_line(series.current) is None
    series.current.record_end([27, 27])
    assert mo.result_line(series.current) is None  # a shoot-off is due
    series.current.record_shoot_off([9, 9], closest=1)
    assert mo.result_line(series.current) == "Ben won the shoot-off (closest to the middle) after equal totals."
    assert mo.result_line(cumulative().current).startswith("Ann won on total percentile")


def test_csv_has_the_header_a_row_per_competitor_per_set_and_handicap_rows_only():
    """Header, rows per set and competitor, no shoot-off rows without a shoot-off, match handicap rows."""
    text = mo.match_results_csv(six_two(), NOW)
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == [
        "Match", "Handicap used", "Competitor", "Set/End", "Score", "Percentile (%)",
        "Set points/Running total", "Exported",
    ]
    assert len(rows) == 1 + 4 * 2 + 2
    assert rows[1][:4] == ["1", "35", "Ann", "1"] and rows[1][4] == "28" and rows[1][6] == "2"
    assert rows[2][2:4] == ["Ben", "1"] and rows[2][6] == "0"
    assert (rows[7][2], rows[7][3], rows[7][4], rows[7][6]) == ("Ann", "4", "28", "6")
    assert all(r[7] == STAMP for r in rows[1:])
    assert not any(r[3] == "Shoot-off" for r in rows)
    handicap_rows = [r for r in rows if r[3] == "Match handicap"]
    assert [r[2] for r in handicap_rows] == ["Ann", "Ben"]
    match = six_two().current
    assert handicap_rows[0][4] == f"{match.match_handicap(0):.1f}"
    assert handicap_rows[0][5:7] == ["", ""]
    assert rows[1][5] == f"{stats.percentile(match.distribution(0, 3), 28) * 100:.1f}"


def test_csv_shoot_off_rows_exist_only_for_a_match_with_one_and_cover_every_match():
    """Shoot-off rows follow the sets; a rematch adds its own rows with its own handicap used."""
    series = five_five_shoot_off()
    series.rematch(SAME)
    series.current.record_end([28, 20])
    rows = list(csv.reader(io.StringIO(mo.match_results_csv(series, NOW))))
    shoot = [r for r in rows if r[3] == "Shoot-off"]
    assert [(r[0], r[2], r[4]) for r in shoot] == [("1", "Ann", "10"), ("1", "Ben", "9")]
    assert shoot[0][6] == ""
    assert {r[0] for r in rows[1:]} == {"1", "2"}
    assert rows.index(shoot[0]) > max(i for i, r in enumerate(rows) if r[3] == "5")
    assert [r for r in rows if r[0] == "2" and r[3] == "1"][0][4] == "28"


def test_csv_of_a_cumulative_match_uses_running_totals():
    """The last column is the running total and the percentile that of the running total."""
    rows = list(csv.reader(io.StringIO(mo.match_results_csv(cumulative(), NOW))))
    assert [r[6] for r in rows[1:5]] == ["27", "20", "52", "42"]
    assert len(rows) == 1 + 4 + 2


def test_csv_of_an_empty_series_is_just_the_header():
    """No score entered yet: header only."""
    assert len(list(csv.reader(io.StringIO(mo.match_results_csv(new_series(), NOW))))) == 1


def pdf_text(data):
    """All the text of a PDF, joined."""
    reader = pypdf.PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() for page in reader.pages)


def test_pdf_opens_and_contains_the_tally_and_every_match():
    """The report has the tally, each match's heading, result and sets, and the shoot-off line."""
    series = five_five_shoot_off()
    series.rematch(SAME)
    for scores in ([28, 20], [28, 20], [28, 20]):
        series.current.record_end(scores)
    data = mo.match_report_pdf(series, NOW)
    assert data.startswith(b"%PDF")
    text = pdf_text(data)
    assert "Series: Ann 2 - 0 Ben" in text
    assert "Match 1: Ann (handicap 35) v Ben (handicap 35)" in text and "Match 2:" in text
    assert "Ann won the shoot-off (higher percentile) after 5-5 on set points." in text
    assert "Ann won 6-0 on set points." in text
    assert "Shoot-off: Ann 10" in text and "Match handicap:" in text
    assert STAMP in text
    cumulative_text = pdf_text(mo.match_report_pdf(cumulative(), NOW))
    assert "cumulative system, 2 ends" in cumulative_text and "End 2" in cumulative_text


def test_pdf_of_an_undecided_match():
    """An undecided match says so."""
    series = new_series()
    series.current.record_end([28, 20])
    assert "Not decided yet." in pdf_text(mo.match_report_pdf(series, NOW))


def test_importing_the_outputs_does_not_import_fpdf2():
    """fpdf2 stays lazy, so the browser installs it only for the first PDF (decision D16)."""
    code = "import sys, h2h.match_outputs; print('fpdf' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"
