"""Single match outputs: display rows, result lines, the series tally and the exports.

Flask-free functions that turn a `SingleMatch` or `Series` (`h2h.single_match`) into plain text
rows (AISpec.md section 5.10, Outputs and exports). The bridge shows the rows as they are, and
the CSV and PDF exports use the same rows plus the existing helpers of `h2h.exports` (time stamp,
CSV writer, PDF table). Everything is derived on each call; nothing is stored.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .exports import (
    _add_table,
    _csv_text,
    _csv_to_date,
    _handicap_text,
    _latin1,
    _members_text,
    _percent,
    timestamp_text,
)
from .match_play import BY_SETS, BY_SHOOT_OFF, BY_TOTAL_PERCENTILE
from .models import members_of
from .outputs import percentile_pair_text
from .single_match import SETS, Series, SingleMatch

MATCH_RESULTS_HEADER = [
    "Match",
    "Handicap used",
    "Competitor",
    "Set/End",
    "Score",
    "Percentile (%)",
    "Set points/Running total",
    "Exported",
]
# A team match has no handicap columns or rows (AISpec.md 5.11, Assumption 77).
# The team CSV adds a "Members" column after "Competitor" (Task 87).
TEAM_MATCH_RESULTS_HEADER = [name for name in MATCH_RESULTS_HEADER if name != "Handicap used"]
TEAM_MATCH_RESULTS_HEADER.insert(TEAM_MATCH_RESULTS_HEADER.index("Competitor") + 1, "Members")
SHOOT_OFF = "Shoot-off"
MATCH_HANDICAP = "Match handicap"

# How a shoot-off step reads in a result line.
_SHOOT_OFF_STEP = {
    "percentile": "higher percentile",
    "score": "higher score",
    "closest": "closest to the middle",
}


@dataclass(frozen=True)
class MatchRow:
    """One set or end of a match, as the text to show.

    Attributes
    ----------
    number : int
        1-based set or end number.
    label : str
        "Set 1", "End 2", ...
    scores : list[str]
        Each competitor's score for the set or end.
    percentiles : list[str]
        Set system: the percentile of each set score. Cumulative: the percentile of each running
        total in the distribution of the arrows shot so far (information only). Shown as
        percentages that can be told apart (`h2h.outputs.percentile_pair_text`).
    running : list[str]
        Set system: each competitor's set points so far. Cumulative: each running total.
    points : list[str] | None
        Set system only: the set points each earned in this set, else None.
    winner : int | None
        Set system only: 0 or 1 for the set's winner, None for a drawn set; always None for the
        cumulative system.
    decided_by : str | None
        Set system only: "percentile", "score" or "draw"; else None.
    """

    number: int
    label: str
    scores: list[str]
    percentiles: list[str]
    running: list[str]
    points: list[str] | None
    winner: int | None
    decided_by: str | None


@dataclass(frozen=True)
class ShootOffRow:
    """A recorded shoot-off, as the text to show.

    Attributes
    ----------
    scores : list[str]
        Each competitor's shoot-off score.
    percentiles : list[str]
        Their percentiles in the one-arrow distributions.
    winner : int
        0 or 1.
    decided_by : str
        "percentile", "score" or "closest".
    closest : int | None
        The competitor ticked as closest to the middle when it decided the shoot-off.
    """

    scores: list[str]
    percentiles: list[str]
    winner: int
    decided_by: str
    closest: int | None


def match_rows(match: SingleMatch) -> list[MatchRow]:
    """The table of every set or end entered so far.

    Parameters
    ----------
    match : h2h.single_match.SingleMatch
        The match.

    Returns
    -------
    list[MatchRow]
        One row per set or end, in order.
    """
    name = match.settings.end_name
    decisions = match.set_decisions() if match.settings.system == SETS else None
    rows = []
    points = [0, 0]
    for k, scores in enumerate(match.ends):
        percentiles = percentile_pair_text(*match.end_percentiles(k))
        if decisions is None:
            running = match.running_totals(k)
            earned = winner = decided_by = None
        else:
            decision = decisions[k]
            earned = [decision.points_a, decision.points_b]
            points = [points[0] + earned[0], points[1] + earned[1]]
            running = tuple(points)
            winner = None if decision.winner is None else "ab".index(decision.winner)
            decided_by = decision.decided_by
        rows.append(
            MatchRow(
                number=k + 1,
                label=f"{name} {k + 1}",
                scores=[str(s) for s in scores],
                percentiles=list(percentiles),
                running=[str(r) for r in running],
                points=None if earned is None else [str(p) for p in earned],
                winner=winner,
                decided_by=decided_by,
            )
        )
    return rows


def shoot_off_row(match: SingleMatch) -> ShootOffRow | None:
    """The match's shoot-off as text, or None if there was none.

    Parameters
    ----------
    match : h2h.single_match.SingleMatch
        The match.

    Returns
    -------
    ShootOffRow | None
        The recorded shoot-off.
    """
    shoot = match.shoot_off
    if shoot is None:
        return None
    return ShootOffRow(
        scores=[str(s) for s in shoot.scores],
        percentiles=list(percentile_pair_text(*match.shoot_off_percentiles(shoot.scores))),
        winner=shoot.winner,
        decided_by=shoot.decided_by,
        closest=shoot.closest,
    )


def match_handicap_texts(match: SingleMatch) -> list[str]:
    """Each competitor's match handicap to one decimal place, or "-" if there is none."""
    return [_handicap_text(match.match_handicap(i)) for i in (0, 1)]


def result_line(match: SingleMatch) -> str | None:
    """The sentence that says who won and how (AISpec.md 5.10, Entering and correcting scores).

    Parameters
    ----------
    match : h2h.single_match.SingleMatch
        The match.

    Returns
    -------
    str | None
        For example "Ann won 6-2 on set points.", "Ann won on total percentile (87.3% to
        40.1%).", "Ben won the shoot-off (higher score) after 5-5 on set points."; None until the
        match is decided.
    """
    state = match.state()
    if state.winner is None:
        return None
    names = [a.name for a in match.archers]
    winner = names[state.winner]
    if state.decided_by == BY_SETS:
        won, lost = state.points[state.winner], state.points[1 - state.winner]
        return f"{winner} won {won}-{lost} on set points."
    if state.decided_by == BY_SHOOT_OFF:
        step = _SHOOT_OFF_STEP[match.shoot_off.decided_by]
        after = (
            f"{state.points[0]}-{state.points[1]} on set points"
            if state.points is not None
            else "equal totals"
        )
        return f"{winner} won the shoot-off ({step}) after {after}."
    last = len(match.ends) - 1
    percentiles = percentile_pair_text(*match.end_percentiles(last))
    totals = match.running_totals(last)
    w = state.winner
    if state.decided_by == BY_TOTAL_PERCENTILE:
        return f"{winner} won on total percentile ({percentiles[w]} to {percentiles[1 - w]})."
    return f"{winner} won on total score ({totals[w]} to {totals[1 - w]}); the total percentiles were equal."


def tally_text(series: Series) -> str:
    """The series tally, for example "Alice 2 - 1 Bob" (matches won by each competitor)."""
    wins_a, wins_b = series.tally()
    return f"{series.archers[0].name} {wins_a} - {wins_b} {series.archers[1].name}"


def handicap_used_text(handicap: float) -> str:
    """A handicap used in a match as shown: as entered or computed, without a trailing ".0"."""
    return f"{handicap:g}"


def match_results_csv(series: Series, now: datetime | None = None) -> str:
    """The whole series as one tidy CSV table.

    Columns: `Match,Handicap used,Competitor,Set/End,Score,Percentile (%),Set points/Running
    total,Exported`. Per match: a row per competitor per set or end (percentile as in the match
    table, a plain number such as 59.8; the last column is the running set points or running
    total), then one `Shoot-off` row per competitor if there was a shoot-off (score and one-arrow
    percentile), then one `Match handicap` row per competitor (the value in `Score`, empty for a
    total of 0). Match handicap rows are for individuals. A team series has no
    `Handicap used` column and no `Match handicap` rows, and has a `Members` column (the team's
    member names joined with "; ") right after `Competitor` (AISpec.md 5.11).

    Parameters
    ----------
    series : h2h.single_match.Series
        The series.
    now : datetime.datetime | None, default=None
        The export time; defaults to the current local time.

    Returns
    -------
    str
        CSV text; just the header if no match has a score yet.
    """
    stamp = timestamp_text(now or datetime.now())
    teams = series.current.is_team
    rows = []

    def add(number: int, match: SingleMatch, i: int, *cells: object) -> None:
        """Append a row: match number, the handicap used (individuals only), the competitor, then `cells`."""
        used = [] if teams else [handicap_used_text(match.handicaps[i])]
        members = [_members_text(members_of(match.archers[i]))] if teams else []
        rows.append([number, *used, match.archers[i].name, *members, *cells])

    for number, match in enumerate(series.matches, start=1):
        displayed = match_rows(match)
        for k, row in enumerate(displayed):
            percentiles = match.end_percentiles(k)
            for i in (0, 1):
                add(number, match, i, row.number, row.scores[i], _percent(percentiles[i]), row.running[i], stamp)
        if match.shoot_off is not None:
            percentiles = match.shoot_off_percentiles(match.shoot_off.scores)
            for i in (0, 1):
                add(number, match, i, SHOOT_OFF, match.shoot_off.scores[i], _percent(percentiles[i]), "", stamp)
        if match.ends and not teams:
            for i in (0, 1):
                add(number, match, i, MATCH_HANDICAP, _csv_to_date(match.match_handicap(i)), "", "", stamp)
    return _csv_text(TEAM_MATCH_RESULTS_HEADER if teams else MATCH_RESULTS_HEADER, rows)


def match_report_pdf(series: Series, now: datetime | None = None) -> bytes:
    """The series as an A4 PDF: title, tally, then each match's handicaps, result and table.

    Parameters
    ----------
    series : h2h.single_match.Series
        The series.
    now : datetime.datetime | None, default=None
        The export time shown under the title; defaults to the current local time.

    Returns
    -------
    bytes
        The PDF file. Each match has its handicaps used, the result line (or "Not decided
        yet."), a table of its sets or ends, any shoot-off, and the match handicaps. For teams,
        in place of the handicaps, each team's members with their starting handicaps are listed.

    Notes
    -----
    `fpdf2` is imported on the first call rather than with this module.
    """
    from fpdf import FPDF  # imported here so the browser installs fpdf2 only when needed (D16)

    stamp = timestamp_text(now or datetime.now())
    settings = series.settings
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_title("Handicapped H2H match report")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Handicapped H2H match report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 5, f"Exported {stamp} (local time)", new_x="LMARGIN", new_y="NEXT")
    if settings.system == SETS:
        system = f"set system, first to {settings.set_points_to_win} set points"
    else:
        system = f"cumulative system, {settings.n_ends} ends"
    pdf.multi_cell(
        0, 5, f"{settings.arrows_per_end} arrows per {settings.end_name.lower()}, {system}.",
        new_x="LMARGIN", new_y="NEXT",
    )
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, _latin1(f"Series: {tally_text(series)}"), new_x="LMARGIN", new_y="NEXT")

    for number, match in enumerate(series.matches, start=1):
        if pdf.get_y() > pdf.h - 60:
            pdf.add_page()  # keep a heading together with the start of its table
        names = [a.name for a in match.archers]
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 12)
        if match.is_team:
            heading = f"Match {number}: {names[0]} v {names[1]}"
        else:
            used = [handicap_used_text(h) for h in match.handicaps]
            heading = f"Match {number}: {names[0]} (handicap {used[0]}) v {names[1]} (handicap {used[1]})"
        pdf.cell(0, 8, _latin1(heading), new_x="LMARGIN", new_y="NEXT")
        if match.is_team:
            pdf.set_font("Helvetica", "", 10)
            for team in match.archers:
                members = ", ".join(f"{m.name} (handicap {m.handicap:g})" for m in team.members)
                pdf.multi_cell(0, 5, _latin1(f"{team.name}: {members}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "B", 12)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, _latin1(result_line(match) or "Not decided yet."), new_x="LMARGIN", new_y="NEXT")
        displayed = match_rows(match)
        if displayed:
            if settings.system == SETS:
                header = [settings.end_name, f"{names[0]} score", f"{names[0]} %", f"{names[1]} score",
                          f"{names[1]} %", "Set points (this set)", "Set points (total)"]
                body = [
                    [r.label, r.scores[0], r.percentiles[0], r.scores[1], r.percentiles[1],
                     f"{r.points[0]}-{r.points[1]}", f"{r.running[0]}-{r.running[1]}"]
                    for r in displayed
                ]
            else:
                header = [settings.end_name, f"{names[0]} score", f"{names[0]} total", f"{names[0]} total %",
                          f"{names[1]} score", f"{names[1]} total", f"{names[1]} total %"]
                body = [
                    [r.label, r.scores[0], r.running[0], r.percentiles[0], r.scores[1], r.running[1],
                     r.percentiles[1]]
                    for r in displayed
                ]
            _add_table(pdf, header, body)
        shoot = shoot_off_row(match)
        if shoot is not None:
            pdf.cell(
                0, 6,
                _latin1(
                    f"Shoot-off: {names[0]} {shoot.scores[0]} ({shoot.percentiles[0]}), "
                    f"{names[1]} {shoot.scores[1]} ({shoot.percentiles[1]}); "
                    f"{names[shoot.winner]} won ({_SHOOT_OFF_STEP[shoot.decided_by]})."
                ),
                new_x="LMARGIN", new_y="NEXT",
            )
        if displayed and not match.is_team:
            handicaps = match_handicap_texts(match)
            pdf.cell(
                0, 6,
                _latin1(f"Match handicap: {names[0]} {handicaps[0]}, {names[1]} {handicaps[1]}"),
                new_x="LMARGIN", new_y="NEXT",
            )
    return bytes(pdf.output())
