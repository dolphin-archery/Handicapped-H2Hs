# AI Specification: Handicapped H2H Scoring Tool

This specification expands `Specification/humanSpec.md` into an implementable design,
using the statistical approach chosen in `Testing/idea_evaluation.md` (built on
`Testing/ideas.md`). It should be read alongside those two documents, which contain
the justification for the underlying maths; this document only restates the maths
needed to build the system, and focuses on scope, architecture, and behaviour.

## 1. Purpose

Provide a small localhost web tool that a scorer can use, during a single round,
to run fair archer-vs-archer (H2H) matches between archers of different skill
levels — without needing to give the weaker archer a flat handicap allowance,
and without collecting arrow-by-arrow data during the match. As of
`Specification/feedback.md` "Feedback 2", this covers a full event of any
number of archers, who rotate through different opponents every `n_pass`
arrows, rather than a fixed pair for the whole round. As of `Specification/
feedback.md` "Feedback 3", the event is driven one pass at a time: the scorer
enters results on a separate page per match and explicitly advances the whole
event to the next pass once every match in the current pass has been scored. As of
`Specification/feedback.md` "Feedback 4", the event is set up in three stages (the
last one lets the scorer draw, and redraw, which archers are paired when), the
shooting distance and target face size are chosen explicitly rather than via an
indoor/outdoor round mode, and the optional statistical views are called "graph
view". As of `Specification/feedback.md` "Feedback 5", a pass always has a winner
(percentile, then score, then the archers' own judgement of whose arrow was closest to
the middle, with no coin flip), the "advanced" setup mode is built (every archer can
shoot a different target face type, face size and distance), results include a live
leaderboard, a per-archer results page and PDF/CSV exports, the graph marks every
score each archer has shot so far, and the standalone calculator covers every
standard indoor and outdoor round. As of `Specification/feedback.md` "Feedback 6", handicaps
are no longer shown beside archers' names while scoring (the pass's own handicap appears in
the results table instead), displayed percentiles are made distinguishable, the tie-break
tick boxes only appear when there is a tie, the per-pass results are shown grouped by match,
exports carry a date and time and both starting and to-date handicaps, and advanced setup can
update each archer's handicap as the event goes on (a weighted moving average). As of
`Specification/feedback.md` "Feedback 7", the chart legend shows each archer's handicap again
(the one the plotted curve is built from), the tables that show a pass's handicap also show the
handicap the pass started from when handicaps are being updated, and the default `n_lookback`
is 4. As of `Specification/feedback.md` "Feedback 8", simple setup chooses a standard
`archeryutils` round instead of a distance and a face size, Stage 2 rejects two archers with the
same name, the to-date handicap is called the end handicap once the event is complete, and the
pair chart on the results page marks every pass the pair shared by default (with web UI polish
recorded in `UISpec.md`).
As of `Specification/feedback.md` "Feedback 10" and "Feedback 11" (specified 2026-12-24),
an event is either the existing round robin or a **single match** between two competitors,
scored with the set system or the cumulative (compound) system and repeatable as a series of
rematches (§5.9, §5.10), and in either format the competitors can be **teams** of 2 to 6
archers, scored by team total (§5.11). Feedback 9 (a maths explanation page) and Feedback 12
(help text) change only presentation and are specified in `UISpec.md`.

## 2. Statistical model (summary — see `Testing/idea_evaluation.md` for full derivation)

- Each archer supplies their current AGB handicap `h` before the round starts. This is
  the only per-archer skill input. (In advanced setup the scorer may choose to update each
  archer's handicap as the event goes on, §5.2c; the handicap used for a pass is then
  the updated one, and everything below applies to it.)
- The AGB 2023 handicap scheme (as implemented in `archeryutils`) defines an angular
  aiming-error standard deviation `sigma_r(h, distance)` for that archer. This
  determines, for a given target face, the probability an arrow lands in each scoring
  ring — i.e. a full per-arrow score probability mass function (PMF), not just its
  mean (which is all `archeryutils` exposes directly today).
- Convolving that per-arrow PMF with itself `n_pass` times gives the exact probability
  distribution of an archer's total score over one `n_pass`-arrow pass.
- To decide the winner of a pass fairly (accounting for each archer's own variance,
  not just their mean), convert each archer's actual pass score into a **percentile**:
  the probability, under their own handicap-implied distribution, of scoring at or
  below what they actually shot. The archer with the higher percentile — i.e. the one
  who over-performed their own expectation by more — wins the pass. If the two
  percentiles are equal, the higher raw score wins; if the scores are equal too, the
  archer whose arrow was closest to the middle of the target wins, as judged by the
  archers and entered by the scorer (§5.3). There is no random tie-break, so a pass
  between two archers never ends without a winner.
- **Explicit exclusion (per `Specification/humanSpec.md`):** the bowstyle-variance
  correction (`γ_B` inflation factor) described in `Testing/idea_evaluation.md`'s
  "Known gap" section is **not** implemented in this version. `sigma_r` itself is
  used as-is, as a pure function of handicap and distance, regardless of bowstyle —
  no statistical widening/narrowing of an archer's distribution based on bowstyle.
- **Not excluded — a different thing:** per `Specification/feedback.md` "Feedback 2",
  when shooting indoors a Compound archer's *scoring rules* differ from Recurve/
  Barebow/Longbow (only the inner X-ring scores 10, versus the whole 10-ring) — this
  is a real competition rule change to which rings score what, not a statistical
  correction to the aiming-error model, so it is in scope and implemented (see §5.2a).
  `archeryutils` already exposes this as a distinct scoring system (`10_zone_compound`
  versus `10_zone`), so an archer's bowstyle determines *which target* their PMF is
  computed against, while `sigma_r` itself remains bowstyle-blind as above. "Indoors"
  is inferred from the chosen shooting distance (§5.1, Assumption 22). (In advanced
  setup mode the scorer instead chooses each archer's target face type directly,
  so the bowstyle no longer picks the scoring system, §5.2a.)

## 3. Scope

- One "event" = a fixed number of archers (`n_archers`) shooting a single round of
  `total_arrows` arrows each (default 60), split into rotations of `n_pass` arrows
  (a rotation is called a "pass" in the UI). At the start of each rotation, archers
  are paired up per a pre-computed rotation schedule (see §5.3), shoot one pass
  (`n_pass` arrows) against that opponent, then rotate to a new opponent for the
  next rotation. This replaces the earlier "one fixed pair for the whole round"
  design. With an odd `n_archers`, one archer per rotation has no opponent: the
  scorer chooses at setup whether that archer shoots anyway or sits the pass out
  (§5.1, §5.3).
- Setup either chooses one shooting distance and one target face size shared by
  every archer in the event ("simple" setup, §5.1), in which case each archer's
  bowstyle only changes the scoring rings used on that shared face (§5.2a); or
  ("advanced" setup) gives each archer their own target face type, face size and
  distance, chosen in Stage 2 (§5.2).
- The rotation schedule is a full round-robin (every archer paired with every other
  archer once, so far as the number of available rotations allows — see §5.3) rather
  than an arbitrary/manual pairing. Which archer fills which position in that
  schedule is drawn at random in Stage 3 and can be redrawn before the event starts
  (§5.2b).
- No arrow-by-arrow entry — only each archer's total score for each pass is entered
  by the scorer, on that match's own page, for every archer shooting in the
  rotation.
- Results are tracked at three levels (see §5.4): each individual pass's winner, an
  aggregated pairwise win/loss/draw result for every pair of archers who shared at
  least one rotation, and an event-wide leaderboard (1 point per pass won). A
  per-archer results page and PDF/CSV exports (§5.4a) report them, live up to the
  last pass in which every match has been scored.
- Besides the round robin above, an event can be a **single match** between two
  competitors (Feedback 10, §5.10), and the competitors in either format can be teams
  (Feedback 11, §5.11).
- Single session, single machine, single user (the scorer) driving score entry for
  the whole event. No accounts, no authentication, no persistence beyond the
  running process (restarting the app clears all event state).

Out of scope for this version (may be revisited later):
- Bowstyle-specific *variance* correction (`γ_B`) — see §2's exclusion note (distinct
  from the in-scope indoor Compound scoring-system difference).
- Day-to-day / within-event handicap drift modelling by Bayesian filtering. (The simpler
  weighted moving average of Feedback 6 *is* in scope for advanced setup, §5.2c.)
- Handicap estimation uncertainty from a single observed score.
- Arrow-by-arrow live data entry.
- Free entry of distances in metres or yards, and of face sizes: advanced setup (§5.2)
  offers dropdowns of standard distances and face sizes only.
- ~~The other "Future Plans" items (a nicer UI, an in-app maths explanation and user
  guide, and publication to a web page) — not implemented.~~ The web UI and publication
  were built (UISpec); the maths explanation page (Feedback 9) and help text (Feedback 12)
  are specified in `UISpec.md`.
- Multi-event history, brackets/elimination, or persistence across sessions.
- User accounts / multi-scorer concurrent access.

## 4. Architecture

- **Language/runtime:** Python (project already targets `>=3.14`, managed via `uv`).
- **Backend:** a lightweight local web server (Flask), started by running `main.py`,
  serving the UI and holding all match state in memory for the process lifetime.
- **Statistics engine:** a standalone Python module (no web dependencies) that:
  - wraps `archeryutils.handicaps.handicap_scheme("AGB")` for `sigma_r`;
  - derives the per-arrow PMF from a target's `face_spec` and `sigma_r` (reusing the
    same ring-probability terms `archeryutils` computes internally for `arrow_score`);
  - convolves the PMF `n_pass` times to get the pass-score distribution (exact
    discrete convolution via `numpy`/`scipy`, not Monte Carlo — `n_pass` values here
    are small enough that this is cheap and exact);
  - computes an archer's percentile for an observed pass score;
  - decides a pass winner (percentile comparison, with tie-break: higher raw score,
    then the archer the scorer says was closest to the middle; no randomness, and an
    exact tie with no closest archer given is reported to the caller rather than
    guessed, §5.3).
  - This module must be independently unit-testable without the web server running.
- **Rotation scheduling** (new, `h2h/rotation.py`): a standalone, Flask- and
  stats-independent module that generates a round-robin rotation schedule (the
  standard "circle method") for `n_archers` archer positions over a requested
  number of rotations, handling an odd `n_archers` via a bye slot. For an odd
  `n_archers` whose bye archers do not shoot (§5.3), a second entry point builds
  the longer schedule that mode needs, in which sitting-out archers are recorded
  per rotation. Operates on plain archer *indices* (`0..n_archers-1`), not
  `Archer` objects — Stage 1 (§5.1) runs before archer identities are known.
- **Event orchestration** (`h2h/models.py`'s `Event`, replacing the old fixed-pair
  `Match`): holds the archers, the rotation schedule, each archer's *own*
  pre-computed score distribution (dependent on their handicap **and** their
  resolved target per §5.2a — no longer a single shared target for a pair),
  which rotation is currently being shot, records scores one *match* at a time,
  advances to the next rotation on request once the current one is fully scored,
  and derives both per-pass results and aggregated pairwise results (§5.4).
- **Target setup** (`h2h/models.py`'s `TargetSetup` and `resolve_target`): a distance
  and face size (shared by everyone in simple setup, per archer in advanced setup,
  with a face type chosen explicitly in advanced setup), the indoor/outdoor
  inference from the distance, and the resolution of that setup plus a bowstyle into
  an `archeryutils` `Target` (§5.2a). Replaces the earlier fixed `RoundMode` enum.
  The highest score an arrow can earn on a target is read from the target's own
  scoring rings, since it differs between face types.
- **Outputs and exports** (new, `h2h/outputs.py` and `h2h/exports.py`): Flask-free
  functions that turn an `Event` into the leaderboard and per-archer results (only
  from passes in which every match is scored, §5.4a), including each archer's
  starting and to-date handicap, and render them as CSV text and a PDF document that
  carry the time they were exported. `h2h/outputs.py` also holds the display rule that
  chooses how many decimal places a pair of percentiles is shown to (§5.3).
- **Frontend:** server-rendered HTML pages (Flask templates) with plain forms/inputs
  and a small amount of JS for sliders, the setup-mode toggle and the graph view
  toggle. No SPA framework required. Setup runs over three pages (§5.1, §5.2,
  §5.2b); the event itself is driven by an overview page (current pass's matches)
  plus one page per match (§5.3).
- **Charting (graph view only):** a single interactive chart per pair
  (`Chart.js`, loaded from a pinned CDN version), fed by a small JSON payload
  built server-side (`h2h/chart_data.py`) and rendered client-side
  (`h2h/static/match_chart.js`). Both archers' distributions are drawn as one
  smoothed, filled curve each on a shared graph, with hover tooltips (per
  Specification/feedback.md "Feedback 1"); see §5.6. The chart appears on each
  match page and on a read-only pair-history page. Besides the curves it marks, as
  labelled vertical lines, the scores the two archers have shot.

## 5. Functional requirements

### 5.1 Stage 1: event setup

(This section and §5.2 to §5.4a describe the **round robin** format. A single match is set
up as §5.10 says. In both formats Stage 1 also chooses **individuals or teams**, §5.11; with
teams, "archer" below reads "team" wherever §5.11 says so.)

A single form, submitted once at the start of an event, collecting only
event-wide settings (no archer identities yet):

- `n_archers`: integer, >= 2.
- If `n_archers` is odd: exactly one archer has no opponent ("has a bye") each
  rotation, so a **"Shoot byes?"** Yes/No option is shown (hidden for an even
  `n_archers`; default Yes). Its meaning (§5.3):
  - **Yes:** every archer shoots in every pass. The archer with the bye shoots a
    "bye match" with no opponent; each archer gets one bye match per full
    round-robin cycle.
  - **No:** the archer with the bye sits that pass out and only matches with an
    opponent are shot. This changes the total number of passes the event takes,
    so that every archer still shoots `total_arrows` arrows.
- `total_arrows`: integer, default 60.
- `n_pass`: integer, default 12; must evenly divide `total_arrows` (the set of
  allowed values is recomputed as the divisors of whatever `total_arrows` is
  entered, not a fixed set — this generalises Feedback 1's fixed
  divisors-of-60 slider).
- **Setup mode** toggle: `Simple` or `Advanced` (default Simple). This replaces the
  earlier Indoor/Outdoor + Portsmouth/WA 18 choice.
  - **Simple:** every archer shoots the same standard **round**, chosen from one
    dropdown shown only in Simple mode (Feedback 8; this replaces Feedback 4's Distance and
    Face size dropdowns):
    - *Round* — every round `archeryutils` defines that is shot at a single distance on a
      single target face (Assumption 56), grouped by the `archeryutils` set it comes from
      (AGB indoor, WA indoor, AGB outdoor metric, WA outdoor, Miscellaneous, WA experimental,
      Archery Australia indoor and outdoor metric, IFAA, WA visually impaired; 86 rounds with
      the pinned `archeryutils`), searchable, shown by its `archeryutils` name (e.g.
      "Portsmouth"). Default Portsmouth.
      Compound versions of a round that differ only in scoring (e.g. "Portsmouth
      Compound") are not listed: Compound archers get them automatically (§5.2a,
      Assumption 57). Triple-face versions are listed as rounds of their own.
    - The round fixes the distance, face size, scoring system and **indoor or outdoor**
      classification, all exactly as `archeryutils` defines them (Assumption 58). Indoor
      or outdoor picks the arrow diameter used in the handicap maths (the AGB scheme's
      indoor 9.3 mm or outdoor 5.5 mm arrow).
    - Choosing a round sets *Total arrows* to the round's number of arrows (Portsmouth:
      60), which can still be changed afterwards (Assumption 59). `n_pass` then snaps to a
      divisor of the new total as it does whenever the total changes.
    - An event saved before Feedback 8 keeps the distance and face size it was set up
      with, and computes exactly as before (Assumption 60).
  - **Advanced:** each archer shoots their own target face type, face size and
    distance, so Stage 1 asks for none of them: selecting Advanced hides the
    round dropdown (before Feedback 8, the distance and face-size dropdowns) and shows a
    note that they are chosen per archer in Stage 2 (§5.2). Everything else on Stage 1 is
    unchanged. (Feedback 4 left this mode as a "TBA" placeholder; Feedback 5 builds it.)
    Feedback 8 changes only simple setup: advanced setup still chooses a distance, face
    size and face type per archer, and still infers indoor or outdoor from the distance
    (indoor if at most 25 m, Assumption 22).
- Submitting this stage computes and stores the full rotation schedule (§5.3)
  over `n_archers` archer *positions* (not yet bound to names/handicaps), then
  proceeds to Stage 2. The schedule has `total_arrows // n_pass` rotations,
  except when byes are not shot, where it has more (§5.3).

### 5.2 Stage 2: archer details

- Exactly `n_archers` rows (fixed from Stage 1, not a generic fixed-size form),
  each collecting: `name`, `bowstyle` (dropdown: Recurve / Compound / Barebow /
  Longbow — required, no longer optional free text), `handicap`.
- **Names must tell the archers apart** (Feedback 8). Two archers whose names are the same,
  ignoring case and leading or trailing spaces, are rejected with a message naming both rows
  and asking for names that can be told apart, e.g. "Rows 1 and 3 have the same name
  ('Alex'). Use names that tell the archers apart, e.g. 'Alex W' and 'Alex T'." The later
  of the two rows is the one reported as the offending row; nothing is stored
  (Assumption 61).
- `handicap` must be a number in the allowed AGB handicap range **0 to 150**
  (inclusive); anything else (including non-numeric input) is rejected with a
  message naming the row and the range, and nothing is stored.
- In **advanced** setup mode (§5.1) each row also collects, as dropdowns (each
  required, with a default pre-selected):
  - *Target face type* — every scoring system `archeryutils` offers, apart from its
    "Custom" placeholder, shown with a readable name (the full list is in
    Assumption 34). Default `10 zone` (the standard 10-ring face).
  - *Face size* — the diameters (in cm) that `archeryutils`'s standard rounds use:
    20, 35, 40, 50, 60, 65, 80 and 122. Default 60 cm.
  - *Distance* — the standard distances, grouped Metric (18, 25, 30, 40, 50, 60, 70,
    90 m) and Imperial (20, 25, 30, 40, 50, 60, 80, 100 yd), as simple setup offered
    before Feedback 8. Default 20 yd.
  Any combination can be chosen (a combination is not checked against a real round,
  Assumption 24). Invalid values are rejected naming the row, and nothing is stored.
- A standalone score-to-handicap conversion utility is also reachable from this
  stage (§5.5) — for working out a starting handicap, not tied to any archer's
  stored data.
- In **advanced** setup mode the page also has an event-wide **"Update handicaps during
  matches"** Yes/No choice (default No), with its two parameters when Yes (§5.2c).
- Submitting this stage stores the archers (in entry order, each with their own
  target setup in advanced mode) and proceeds to Stage 3 (§5.2b), where they are
  assigned to the schedule's positions; the event itself starts only when Stage 3
  is confirmed. Since an extra step now follows, the submit button reads **"Continue
  to Stage 3"** (like Stage 1's "Continue to Stage 2"), not "Start event".

#### 5.2a Per-archer target resolution (target setup x bowstyle)

Each archer's target (and therefore their per-arrow PMF, per §2) is an `archeryutils`
`Target`, resolved from the event's or the archer's target setup and the archer's bowstyle.

In **simple** setup (Feedback 8) the setup is the round chosen for the event (§5.1). Every
archer shoots that round's target (distance, diameter, scoring system and `indoor` flag
exactly as `archeryutils` defines them), except that a **Compound** archer shoots the round's
**compound twin** when it has one: the `archeryutils` round named like it with
"compound" added (codename `<round>_compound`, or `<round>_compound_triple` for a
`<round>_triple`) that has the same distance and diameter and differs only in its scoring
system (Assumption 57). For example:

| Round chosen | Recurve / Barebow / Longbow | Compound |
|---|---|---|
| Portsmouth | `10_zone` | `10_zone_compound` (Portsmouth Compound; only the inner X-ring scores 10) |
| WA 18m Triple | `10_zone_5_ring` | `10_zone_5_ring_compound` (WA 18m Compound Triple) |
| Worcester, Vegas 300, any outdoor round | as the round | as the round (no compound twin) |

The existing `per_arrow_pmf` picks the arrow diameter from `target.indoor`, so no separate
handling is needed for that.

**Events saved before Feedback 8** (Assumption 60) keep a simple setup of a distance and a
face size, resolved as Feedback 4 specified: the standard 10-zone face at that distance and
size, `indoor` inferred from the distance (at most 25 m, Assumption 22), and the bowstyle
picking the scoring system:

| Bowstyle | Scoring system | Condition |
|---|---|---|
| Compound | `10_zone_compound` (only the inner X-ring scores 10) | the distance is indoor (§5.1) |
| Compound | `10_zone` | the distance is outdoor |
| Recurve / Barebow / Longbow | `10_zone` | always |

The reduced 10 is applied only indoors, as in Feedback 2 ("if indoor ensure compounds are
using small 10"), matching how `archeryutils` models compound rounds (Assumption 23). Two of
these choices reproduce `archeryutils`'s own rounds exactly (and are tested against them):
20 yd / 60 cm is Portsmouth (and `portsmouth_compound` for Compound), and 18 m / 40 cm is
WA 18 (and `wa18_compound`). Longbow was added by Feedback 3 and is scored exactly like
Recurve/Barebow (Assumption 18).

In **advanced** setup each archer has their own setup, with a face type chosen
explicitly, and that face type is used exactly as chosen: the target is built from
the archer's own distance, face size and face type, with the `indoor` flag inferred
from the archer's own distance as in §5.1, and the bowstyle does not change the
scoring system (so a Compound archer who should score the reduced 10 is given a
Compound face type such as `10 zone, compound`). Bowstyle is still collected and
shown, and (as everywhere) never changes `sigma_r` (Assumption 34).

An archer's highest possible score for one arrow is the highest ring value on their
resolved target (10 on the 10-zone faces, but 9 on the 5-zone face, 11 on the 11-zone
faces, 1 for Beiter hit/miss, and so on), so the score an archer may enter for a
pass is limited to `n_pass` times *their own* target's maximum (replacing the earlier
fixed 10, Assumption 10). Percentiles are always taken from each archer's own score
distribution, so archers on different targets are still compared fairly.

#### 5.2c Updating handicaps during the event (advanced setup only)

Per `Specification/feedback.md` "Feedback 6" and "Feedback 7" (Assumptions 49-50, 52-55). On Stage 2, in advanced
setup mode only (simple setup always keeps each archer's handicap constant), there is an
event-wide Yes/No choice **"Update handicaps during matches"**, default No.

- **No:** every archer's score distribution (§2) is built from their entered handicap
  `H0` for every pass, as before.
- **Yes:** two more inputs appear, both whole numbers of at least 1:
  - **`n_lookback`** — how many of an archer's most recent passes (each `n_pass` arrows)
    are used to work out their handicap at the start of a pass. `n_lookback = 1` uses only
    the previous pass. Default **4** (Feedback 7; Assumption 52): for the final pass of a
    60-arrow event of 12-arrow passes that is every earlier pass, so its distribution is
    built from the arrows shot so far in this event; a longer event looks back over only
    the last four passes, and a shorter one over all it has.
  - **Start weight** — how many passes' worth of arrows the starting handicap counts for.
    Default `P = total_arrows / n_pass` (5 for a 60-arrow event of 12-arrow passes).
- Before an archer's pass, let `j` be the number of passes they have scored in earlier
  rotations (sitting a pass out adds nothing) and `m = min(n_lookback, j)`. If `m = 0` the
  handicap for the pass is `H0`. Otherwise let `H_recent` be the handicap implied by the
  total of their last `m` scores over those `m * n_pass` arrows on their own target (the
  "equivalent handicap" of §5.4a, taken as 150 if the total is 0, which has none), and the
  handicap used for the pass is the weighted average
  `(start_weight * H0 + m * H_recent) / (start_weight + m)`, kept within 0 to 150.
- This handicap sets the archer's per-arrow and pass score distributions for that pass,
  and so their percentile, the winner and the chart's curves. It depends only on passes
  before the current one, so correcting the current pass's scores never changes it, and a
  pass that has been advanced past keeps the handicap it was scored with.
- The handicap an archer starts a pass with is shown in three places only (Feedback 7;
  Assumptions 51 and 53): in the chart legend, which names the handicap the plotted curve
  is built from (§5.6); and, whenever handicaps are being updated, as a **Pass starting
  handicap** column beside the pass's own **Handicap** (the one the score implies) in every
  table that shows a pass's handicap (§5.3, §5.4a). Handicap updating also changes the
  curves between passes: the distribution plotted for an archer in one pass is built from
  their handicap for that pass, so it differs from the one in the next pass once they have
  shot (Assumption 54). The pass starting handicap is a different quantity from the
  to-date handicap of §5.4a, which weights nothing and uses every arrow shot.

#### 5.2b Stage 3: pairing assignment

- Stage 3 decides which archer fills which position in the Stage 1 rotation
  schedule — i.e. who is paired with whom in each pass, and who has the byes. The
  assignment is a **random permutation** of the archers over the schedule's
  positions, drawn automatically when Stage 2 is submitted (not entry order).
- The page shows the resulting pairings for **every pass** of the event (each pass's
  matches by archer name, the bye archer shooting alone or the archers sitting out,
  as per §5.3), so the scorer can see the whole draw.
- A **Redraw pairings** button draws a fresh random assignment and re-shows the page,
  as often as wanted. A redraw prefers a draw whose pairings actually differ from the
  current ones, so pressing it visibly changes the page whenever a different pairing
  exists (Assumption 25). A **Confirm pairings and start event** button builds the event
  from the shown assignment and goes to the overview (§5.3). Neither is available
  once the event has started (the page then redirects to the overview).
- Reaching Stage 3 without having completed Stage 2 redirects back to Stage 1/2.
- Redrawing changes which archers meet in which pass (and who has byes); the
  underlying round-robin structure of the schedule is unchanged (Assumption 25).

### 5.3 Rotation schedule, bye handling & pass flow

#### Schedule

- The rotation schedule (built at the end of Stage 1) is a round-robin ("circle
  method") over `n_archers` positions: each rotation pairs up archers such that,
  across the full schedule, every archer faces every other archer at most once,
  with one archer having no opponent (the "bye") in a rotation if `n_archers` is
  odd.
- With an even `n_archers`, or an odd `n_archers` with "Shoot byes?" = **Yes**:
  every archer shoots in every rotation and the schedule has exactly
  `total_arrows // n_pass` rotations.
  - If that is fewer than a full round-robin needs, the schedule is truncated
    (not every pair necessarily meets, and not every archer necessarily gets a
    bye match).
  - If more rotations are available than a full round-robin needs, the schedule
    repeats from the start to fill the remaining rotations (Assumption 13).
  - With byes shot, the archer with the bye shoots a **bye match**: they shoot
    the pass alone, and their score and percentile are recorded for their own
    record but produce no winner (no opponent to compare against).
- With an odd `n_archers` and "Shoot byes?" = **No:** the bye archer sits that
  rotation out (no score entered, no match). Each archer must still shoot
  `total_arrows // n_pass` passes, so more rotations are scheduled than that
  (Assumption 15): the round-robin is run for as long as no archer would
  exceed their passes, then one final catch-up rotation pairs up the archers
  who are exactly one pass short, with everyone else sitting that rotation out.
  The bye archer's seat in each rotation, and everyone not in the catch-up
  rotation's matches, is recorded as "sitting out" and shown as such.

#### Pass flow: overview page and per-match pages

- The event is driven one **pass** (rotation) at a time. The **overview page**
  shows the current pass ("Pass k of N"): every match in it (each pair, plus the
  bye archer's solo match if byes are shot), the archers sitting out (if any),
  and a link into each match.
- The overview lists the matches in a table with the columns
  **Match | Score | Percentiles | Winner | Actions** (each with a heading):
  - *Match* — the opponents, "A vs B" (a bye match reads "A (bye - no opponent,
    shoots alone)").
  - *Score* — "A - B", the two integer scores in the same order as the opponents
    in the Match column (a bye match shows just the one score).
  - *Percentiles* — each archer's percentile for that pass **in their own
    distribution**, as "A% - B%" in the same order, to one decimal place or more as
    the display rule below says (a bye match shows just the one percentile, to one
    decimal place).
  - *Winner* — the name of the archer who won the pass (none for a bye match).
  - *Actions* — the link into the match's own page ("Enter scores" until the match
    is scored, "View / edit" after).
  - Until a match is scored its Score, Percentiles and Winner cells show "-".
- Each match has its **own page**, reached from the overview, where the scorer
  enters that match's scores: one score-entry box per archer in the match (a
  single box for a bye match). The heading and the score-box labels are just the
  archers' names ("A vs B"): **no handicap is shown beside an archer's name in the heading
  or the score-box labels** (Feedback 6, which overrides the earlier requests to show it
  there; Assumption 41). The graph legend is the exception (§5.6; Assumption 51). Score
  validation is whole numbers in `[0, n_pass * m]` where `m` is the highest
  score one arrow can earn on that archer's own target (§5.2a), with friendly
  errors and integer display. Below the form, once the match has scores, one
  **table of this pass only** with the columns **Archer | Score | Percentile |
  Handicap | Winner**, one row per archer in the match: Percentile as in the overview
  (display rule below), Handicap the handicap implied by the score shot in this pass
  (the "equivalent handicap" of §5.4a, to one decimal place, "-" for a score of 0),
  and Winner "Yes" or "No" (a bye match, having no opponent, shows "-"). When handicaps
  are being updated (§5.2c) the table has one more column, **Pass starting handicap**,
  between Percentile and Handicap: the handicap the archer's distribution for this pass was
  built from (one decimal place), which the Percentile was judged against. Earlier passes
  and earlier opponents are not shown here; they are in the per-archer results (§5.4a).
  Below that, in graph view, the pair's distribution chart (§5.6), plus a link back to
  the overview. Scores for all matches are **not** entered on one page at once.
- A paired match's page has a **tie-break** control (see "Tie-break" below) of two tick
  boxes, one per archer, labelled "closest to the middle" — but only when it is needed,
  not on every match page.
- **Displaying percentiles.** Wherever two archers' percentiles are shown side by side
  (the overview, the This pass table, and the per-pass results on the Results page), they
  are shown to one decimal place unless that makes them look the same: if the two
  percentages are identical at that precision, one more decimal place is shown for both,
  and so on, until they differ, up to 20 places. The exception is a genuine tie (the two
  percentiles are equal within the tie-break tolerance below, for example both 100%), or
  two that still look the same at 20 places: those stay at one decimal place. A bye match,
  and the per-archer tables (which have no pair), always use one decimal place
  (Assumption 42).
- On saving a match's scores, the system computes and displays, per archer: their
  percentile for that pass and (for paired archers) the pass winner. (The
  full-round-equivalent handicap implied by the score, formerly shown here, is now
  in the per-archer results, §5.4a.) Saving again while the pass is still current
  replaces that match's earlier scores (Assumption 17); a pass that has been advanced
  past is no longer editable.

#### Tie-break

- A paired pass is decided by, in order: the higher **percentile**; if the percentiles
  are equal, the higher **score**; if the percentiles and scores are both equal, the
  archer whose arrow was **closest to the middle** of the target, as inspected by the
  archers. This replaces the earlier coin flip, so a paired pass always has a winner.
- The closest-to-the-middle result is entered with two **mutually exclusive tick
  boxes**, one per archer ("closest to the middle"): ticking one clears the other, and
  the server rejects a form with both ticked. Ticking neither is allowed.
- The boxes are **shown only when the percentile and score tie** (Feedback 6; Assumption
  43). The percentile is not known until the scores are saved, so a tie is found on
  saving: the scores are **not saved**, and the page is shown again with a message asking
  which archer's arrow was closest to the middle, the boxes now visible, and the entered
  scores kept in the form. The boxes are also shown when a saved match was decided by the
  tick (with that archer's box ticked), so it can be corrected. At any other time they are
  not on the page. If a box is ticked (by a forced request) when there is no tie, the tick
  is ignored and not stored.
- A saved match decided by the tick shows a note under its table ("percentile and
  score were tied; decided by closest to the middle") and the overview names that winner
  as for any other pass.
- Percentiles are compared with a relative tolerance of 1e-9, so two mathematically
  equal percentiles (for example both 100%) are tied even if floating-point rounding
  separates them, while two very small ones (1e-18 and 1e-20) are not (Assumption 33).
- The overview has an **Advance to next pass** button, enabled only once every
  match in the current pass has scores (also enforced server-side). Pressing it
  makes the next rotation current: the overview then shows the new pairings and
  the match pages accept the next pass's scores. On the final pass there is no
  advance button: once every match in it is scored, the event is complete and
  the overview links to the final results.

### 5.4 Results tracking

Two levels are tracked, per the resolution of Feedback 2's "match model" question:

- **Per-pass results:** every scored pass records both participants' scores,
  percentiles, equivalent handicaps, and (if paired) a winner — as in Feedback 1,
  now scoped to a rotation's pairs rather than one fixed pair.
- **Pairwise results:** for every unique pair of archers who have shared at
  least one rotation so far, an aggregated result (win/loss/draw) derived from
  however many passes that specific pair has shared (typically one, but more if
  the schedule repeats per §5.3). This is shown per-pair.
- **Leaderboard:** the event-wide ranking across all archers (§5.4a), built from the
  per-pass results: 1 point for each pass won, 0 for a pass lost. A pass between two
  archers always has a winner (Tie-break, §5.3), so no points are shared. (A pair's
  *pairwise* result can still be a draw, when a repeated pairing is split one pass
  each.)

### 5.4a Event outputs: leaderboard, archer results and exports

All outputs are **live**: they are recomputed on every request, and use only the
passes up to the last one in which **every match has been scored** (a "completed
pass"; Assumption 36). The pass currently being scored is left out until its last
match is saved, and the outputs update when it is. With no completed pass yet they
show an empty state (every archer on 0 points, no result rows).

- **Handicaps in the outputs** (Feedback 6; Assumption 47). Each archer has a **starting
  handicap** (the one entered at Stage 2) and a **to-date handicap**: the handicap implied
  by their total score over all the arrows they have shot in the completed passes (`n_pass`
  times the number of passes they shot), on their own target. It is calculated the same
  way as a pass's handicap but over every arrow so far, so after the last pass it equals the
  handicap a full-round calculation of their whole score would give. It is "-" (empty in a
  CSV) until the archer has a completed pass or if their total is 0, which has none.
  **Once the event is complete** (every pass of the schedule completed) it is called the
  **end handicap** instead, everywhere "to-date handicap" is shown: the leaderboard column,
  the archer headings, the CSV column headers (`End handicap`) and the PDF (Feedback 8;
  Assumption 62). The value is the same; only the name changes.
- **Leaderboard** (on the Results page, above the pairwise results): a table with
  **Rank | Archer | Points | Passes decided | Starting handicap | To-date handicap**,
  ordered by points, highest first. Points are passes won; "Passes decided" is the number
  of the archer's completed passes that had an opponent (bye passes have no winner and
  score nothing). Archers on equal points share a rank (1, 2, 2, 4) and are listed in event
  order (Assumption 37).
- **Archer results page** (a page of its own, linked from the nav bar and the
  Results page): for every archer, in event order, a heading of **name, total score,
  starting handicap and to-date handicap** (the total of their scores over the completed
  passes; the handicaps as above), then a table with the columns
  - **Pass** — the pass number, an integer;
  - **Opponent** — the opponent's name for that pass ("bye" when they shot alone);
  - **Score** — the score they shot in that pass;
  - **Percentile** — that score's percentile in their own distribution, as a
    percentage to one decimal place;
  - **Pass starting handicap** — shown only when handicaps are being updated (§5.2c): the
    handicap the archer's distribution for that pass was built from, to one decimal place;
  - **Handicap** — the handicap implied by that score (the "equivalent handicap":
    the handicap whose average score over a pass on their target is the score shot;
    "-" for a score of 0, which has none), to one decimal place;
  with one row per completed pass in which they shot (a pass they sat out has no row)
  and a final **Average** row giving the mean Score, Percentile, Pass starting handicap (when
  shown) and Handicap (the Handicap mean ignores "-"; it is "-" if there are none). The row's label "Average"
  runs across the Pass and Opponent columns, which have no value of their own since
  an average of pass numbers or of names means nothing (Assumption 38).
- **Exports** (links on the Results page and the Archer results page), each built from
  the same data as the pages and so equally live:
  - the **leaderboard as CSV** (`Rank,Archer,Points,Passes decided,Starting handicap,
    To-date handicap,Exported`);
  - the **archer results as CSV**, one tidy table with a row per archer per completed
    pass (`Archer,Starting handicap,To-date handicap,Pass,Opponent,Score,Percentile (%),
    [Pass starting handicap,]Handicap of score,Exported`, the bracketed column present only
    when handicaps are being updated, Assumption 53; the two handicap columns repeat the archer's values on each
    of their rows), without the Average rows, which a spreadsheet can compute;
  - one **PDF report** of everything: a title and the time of export, the leaderboard
    (with both handicaps) and then each archer's heading (with both handicaps) and table
    including its Average row.
  CSV is UTF-8 without a byte-order mark, comma-separated, with a header row (and
  numbers written plainly, not as text, e.g. `18.6`). The PDF is A4 with plain tables
  and uses a built-in font, so characters outside Latin-1 in a name are replaced by
  `?` (Assumption 39).
  **Date-time stamp** (Feedback 6; Assumption 46): every export carries the date and
  time (local time of the machine running the app) at which it was made: in the file name
  (`leaderboard_20261004-153012.csv`, `archer-results_20261004-153012.csv`,
  `results_20261004-153012.pdf`), in the CSV's final `Exported` column (`2026-10-04
  15:30:12` on every row) and as a line near the top of the PDF.
- **Per-pass results on the Results page** (Feedback 6; Assumption 45): for every pass with
  results, a heading "Pass N" and one table in the same format as the This pass table of §5.3
  (**Archer | Score | Percentile | Handicap | Winner**, plus Pass starting handicap
  between Percentile and Handicap when handicaps are being updated), with each match's rows together
  and a thick double horizontal line between one match and the next, so it is clear who
  was paired with whom (a bye match is a group of one row; matches not yet scored are
  left out). Percentiles follow the display rule of §5.3. This section, like the pairwise
  results, shows a saved match straight away rather than waiting for the whole pass.

### 5.5 Static handicap conversion tool

- A small, standalone page/widget (reachable from Stage 2 and at any other time) for
  working out a starting handicap from a full-round score. The steps, top to bottom:
  1. **Indoor or outdoor** (radio buttons, default Indoor).
  2. A **round** dropdown listing every standard round of the chosen kind (the lists
     are in Assumption 40); changing step 1 swaps the list. Portsmouth is selected by
     default indoors and WA 70m outdoors.
  3. **Shot with a compound bow** (Yes/No checkbox, default No), shown **only when
     Indoor is selected** (outdoors, compound scoring is the same as everyone's).
  4. The **full-round score**, and a Calculate button showing the resulting AGB
     handicap to 1 decimal place.
- Uses `archeryutils`'s real round objects directly (not a synthetic partial round)
  via the same `handicap_from_score` rootfinder used elsewhere. For a compound bow
  indoors it uses the round's compound variant (the same face and distance, with only
  the X-ring scoring 10 — the indoor-compound distinction of §5.2a, needed because
  the same score implies a different handicap under the compound scoring system),
  where `archeryutils` has one (Portsmouth, WA 18, WA 25, Bray I and II, Stafford and
  Vegas do; Worcester and Vegas 300 do not, and use the same round for compound). The
  dropdown lists each round once, not its compound variant.
- The server checks the choice, not just the page: a round that is not in the chosen
  kind's list, or a score that is not valid for the round, shows an error and no
  handicap. Purely a convenience calculator — its result is never stored against an
  archer or otherwise wired into the event, and it is independent of the event's target
  setup (§5.1).

### 5.6 Graph view

`Specification/feedback.md` "Feedback 4" renamed the earlier "advanced mode" to
**graph view**, because a different "advanced mode" (the Stage 1 setup mode, §5.1,
built by Feedback 5) exists.

- **Graph view off (default):** archer names/handicaps, score entry boxes, pass/
  pairwise winners and running scores only. No charts or explanatory text.
- **Graph view on:** everything above, plus, on each match page (for the match's
  pair) and on the read-only pair-history page linked from the results page, a
  single interactive chart showing both archers' handicap-implied pass-score
  distributions as smoothed, shaded curves on one shared graph (not discretised
  bars, and not two separate charts), trimmed to a sensible x-range rather than the
  full achievable score range.
  - **Legend:** each curve is listed with its archer's name and handicap, e.g. "Alice
    (handicap 30)" (Feedback 5 added this, Feedback 6 removed it with the other handicaps on
    the scoring pages, Feedback 7 restored it; Assumption 51). The handicap is the one the
    plotted curve is built from: the entered handicap, as entered (22.5 stays 22.5, 15.0
    shows 15), when handicaps are not being updated, and the handicap for the current pass,
    to one decimal place, when they are (§5.2c). The marker lines below are not listed in the
    legend.
  - **Score markers:** the scores the archers have shot are marked as vertical dashed
    lines in the archer's colour, **each labelled on the chart with its pass number**
    (e.g. "P3" beside the line, kept inside the plot and, where two lines are close, on
    the side of its own line that does not cross the other's). A marker is drawn for **every pass the archer has scored so
    far, whoever their opponent was** (including a bye pass shot alone) — not only for
    passes shared with the opponent on this page (a bug fixed by Feedback 5). By
    default a match page shows only the scores of the pass currently being scored (none
    until that match has scores), and the pair chart on the results page shows the scores
    of **every pass the two archers shot against each other** (Feedback 8; Assumption 63);
    a "Show previous passes' scores too" checkbox adds every other scored pass of both
    archers, so the number of lines grows as the event goes on (Assumption 31). The chart
    payload lists the passes the pair shared (`shared_passes`).
  - **Axis limits:** the x-axis always covers every score marker the chart can show,
    with a small margin, widening beyond the trimmed range of the curves when a score
    falls outside it (so no line is drawn outside the plot). The range is computed once
    from all of both archers' scores, so it does not move when the checkbox is ticked.
    Each archer's curve has a point at every whole score across that range (zero where
    the distribution has no probability), so hovering anywhere gives both archers' values.
  - **Hovering** the chart shows both archers' probability values at the score under
    the pointer, wherever the pointer is — including over or next to a vertical
    score marker, shown for the latest pass or any previous pass. (A bug where
    hovering over a previous pass's marker line broke those values is fixed by
    Feedback 4.)
  - A bye match (one archer, no opponent) has no chart.
  - A short **"How the winner is decided"** explanation is shown with the chart. It
    is deliberately plain and brief: it says that a handicap sets how well an
    archer is expected to shoot, that a percentile says how good a score is for that
    handicap (the chance of scoring that much or less), and that whoever has the
    higher percentile wins the pass; and that the curves show the scores each archer
    is expected to shoot while the vertical lines are the scores actually shot. It
    does not use the statistical terms of §2 (aiming-error standard deviation,
    convolution) or repeat the bowstyle note. (It does not describe the tie-break,
    which only arises when percentile and score are both exactly equal.)
- The graph view setting applies globally to the session. Its toggle **button is
  shown only on score-input (match) pages**, not on summary pages (overview, results,
  setup, calculator); the chart-related links on the results page (the "View chart"
  links) follow the same setting (Assumption 26).
- Any underscore-separated identifier shown in user-facing text (e.g. `n_pass`,
  `sigma_r`) is typeset with a proper subscript (`n<sub>pass</sub>`,
  `σ<sub>r</sub>`) rather than displaying the literal underscore. This applies
  to labels and explanatory text; it does not apply to internal error messages,
  which are instead worded to avoid the raw identifier entirely.

### 5.7 Assumption logging

- Any assumption made while implementing this spec that is not fully determined by
  this document must be recorded in `Specification/logbook.md` under "Assumptions",
  not silently decided and left undocumented.

### 5.8 Resetting the event

- The **Reset** link clears all setup and every score, so it requires confirmation:
  it opens a confirmation page that explains what will be lost and offers a
  **Reset everything** button and a cancel link back. Only that button (a form POST)
  performs the reset; opening the page, or following the link, changes nothing.

### 5.9 Event format (Feedback 10)

- Creating a new event first asks for its **format**: **Round robin** (§5.1 to §5.4a, the format
  every event had before Feedback 10) or **Single match** (§5.10). There is no default: the user
  picks one (Assumption 64).
- The format is fixed for the life of the event. An event saved before Feedback 10 is a round
  robin.

### 5.10 Single match mode (Feedback 10)

A one-off match between exactly two competitors (two archers, or two teams, §5.11), which can be
repeated as a **series** of rematches inside the same event.

#### Setup

- **Stage 1 (match settings):**
  - *Competitors*: Individuals or Teams (§5.11).
  - *Scoring system* (required, no default): **Set system** or **Cumulative system** (the
    compound style). Either can be used whatever the archers' bowstyles (Assumption 65).
  - *Match length*, prefilled with World Archery defaults and editable, each a whole number from
    1 to 30 (Assumption 74):

    | Setting | Individuals | Teams |
    |---|---|---|
    | Arrows per set or end (per archer, for teams) | 3 | 2 |
    | Set system: set points to win | 6 | 5 |
    | Cumulative system: number of ends | 5 | 4 |

  - *Setup mode*: Simple (one round for both competitors, as §5.1) or Advanced (targets per
    archer, as §5.2). Number of archers, total arrows, arrows per pass and "Shoot byes?" are
    not asked: there are always two competitors and no rotations.
- **Stage 2 (competitors):** the two archers (or teams, §5.11), with the same fields and checks
  as §5.2: name, bowstyle, handicap 0 to 150, distinct names, and per-archer targets in advanced
  mode. "Update handicaps during matches" (§5.2c) is not offered: within a match each archer's
  handicap is constant (Assumption 73). Rematches can update handicaps instead (below).
- There is no Stage 3 draw. Submitting Stage 2 starts the first match.

#### Distributions

Each competitor's distribution for one set or end is the distribution of the total of
`arrows_per_end` arrows on their own target at their handicap for this match (§2; for a team,
§5.11). For the cumulative system the distribution of the match total is that of
`n_ends * arrows_per_end` arrows. A shoot-off uses the distribution of one arrow (one arrow per
member for a team). Percentiles are computed as in §2 and compared with the tolerance of
Assumption 33.

#### Set system

- The match is shot in **sets** of `arrows_per_end` arrows. The scorer enters each competitor's
  set score (a whole number from 0 to `arrows_per_end` times the competitor's maximum per
  arrow).
- Each set is decided by **percentile** in the competitor's own set distribution: the higher
  percentile wins the set and earns **2 set points**. If the percentiles are equal, the higher
  set score wins. If both percentile and score are equal the set is **drawn** and each
  competitor earns **1 set point** (Assumption 66). There is no closest-to-the-middle decision
  within a set.
- The first competitor to reach `set_points_to_win` wins the match, and no more sets are shot.
- If both competitors reach `set_points_to_win - 1` (for example 5-5 with 6 to win), a
  **shoot-off** decides the match (below).

#### Cumulative system

- The match is shot in `n_ends` **ends** of `arrows_per_end` arrows. The scorer enters each
  competitor's end score; the running total is shown after each end, with the percentile of the
  running total in the distribution of the arrows shot so far. That running percentile is for
  information only and decides nothing (Assumption 69).
- After the last end the match is decided by the **percentile of each competitor's total** in
  their own distribution of the match total: the higher percentile wins. If the two percentiles
  are equal, the higher total wins, as in the round robin's tie-break (§5.3); if the totals are
  equal too, a **shoot-off** decides the match (Assumption 68). A match settled on the higher
  total after equal percentiles reports `decided_by` as "total score" (Assumption 81; wording
  owner-approved 2026-12-24).

#### Shoot-off

- Each competitor shoots one arrow (a team: one arrow per member, scored as the team's total).
  The higher percentile in the competitor's own one-arrow (team: one-arrow-per-member)
  distribution wins; if the percentiles are equal, the higher score; if those are equal too, the
  competitor whose arrow was **closest to the middle**, entered with the same two mutually
  exclusive tick boxes, shown only when needed, as §5.3's tie-break (Assumption 67). A shoot-off
  therefore always produces a winner.
- Shoot-off arrows are not part of any set, end or match handicap.

#### Entering and correcting scores

- Scores are entered one set or end at a time on the match page. Only the **most recently
  entered** set or end (or the shoot-off) can be corrected; entering the next one locks it
  (Assumption 70). Correcting a set can change whether the match is over or needs a shoot-off;
  later entries are only accepted once the match state allows them.
- The match page shows a table of every set or end so far (scores, percentiles, and set points
  or running totals) and, once the match is decided, the winner and how it was decided (sets,
  total percentile, total score, or shoot-off).
- **Match handicap** (individuals only): the handicap implied by the archer's total over all the
  set or end arrows they shot in the match (shoot-off excluded), on their own target, worked out
  as the "equivalent handicap" of §5.4a, to one decimal place, and "-" for a total of 0. Shown in
  the match results and the exports.

#### Rematches and the series

- When a match is decided, the scorer can start a **rematch** in the same event. The settings and
  the competitors stay the same (to change them, create a new event; Assumption 72). Two choices
  are offered:
  - **Same handicaps:** each archer keeps the handicap used in the match just finished.
  - **Updated handicaps** (individuals only): each archer's handicap for the rematch is the
    handicap of the arrows they shot in the **previous match only**, that is its match handicap
    above, rounded to one decimal place, clamped to 0 to 150, and 150 if their total was 0
    (Assumption 71). The page shows the new handicaps before the rematch starts.
- For teams only "Same handicaps" is offered, since team scores do not give each archer's own
  score (§5.11).
- The event keeps every match of the series. The results show the **series tally** (matches
  won by each competitor, e.g. "Alice 2 - 1 Bob") and, for each match, the handicaps it used,
  its result and its table. Only the latest match can be corrected, as above.

#### Graph view (single match)

- With graph view on (§5.6), the match page shows both competitors' distributions for one set or
  end (set system) or for the match total (cumulative system, once every end is entered; before
  then for the arrows shot so far), with vertical score markers labelled "S1", "S2" (sets, every
  set shot so far) or "T" (the running or final total). Legend, hover and axis rules are as in
  §5.6. A shoot-off has no chart.

#### Outputs and exports (single match)

- No leaderboard or pairwise results: the results page shows the series tally and each match.
- Exports, carrying the date-time stamp of §5.4a:
  - **match results as CSV** (`match-results_<stamp>.csv`): one row per competitor per set or
    end per match, with columns `Match,Handicap used,Competitor,Set/End,Score,Percentile (%),
    Set points/Running total,Exported`, then one shoot-off row per competitor where there was
    one (`Set/End` = `Shoot-off`), and for individuals a final row per archer per match with the
    match handicap (`Set/End` = `Match handicap`);
  - **one PDF report** (`match-report_<stamp>.pdf`) with the series tally and every match's table.

### 5.11 Teams (Feedback 11)

#### Setup

- Stage 1 of either format asks for **Competitors: Individuals or Teams** (default
  Individuals). With Teams it also asks:
  - *Team size*: a whole number from 2 to 6, default 2 (Assumption 75).
  - Round robin: *arrows per archer per pass* `k` replaces "arrows per pass". Each team member
    shoots `k` arrows per pass, so a team's pass is `team_size * k` arrows. **`total_arrows` is
    the total shot by the whole team** (owner's correction, 2026-12-24), so a team's pass must
    divide it: `team_size * k` must divide `total_arrows`, and an event has
    `total_arrows / (team_size * k)` passes (10 for a 60-arrow round with a team of 2 and `k = 3`,
    or a team of 3 and `k = 2`). The default `k` is 3 for a team of 2 and 2 for larger teams,
    editable; the control offers only the values of `k` that satisfy the rule and snaps to the
    nearest valid value, as the arrows-per-pass control does when the total changes; when two
    valid values are equally near, the **larger** is taken (owner's decision, 2026-12-24,
    Assumption 79). For example a team of 4 with 60 arrows cannot use `k = 2`, since 8 does not
    divide 60: the valid values are 1, 3, 5 and 15, and the default is 3.
  - Single match: arrows per set or end are per archer (§5.10's team defaults).
  - In the round robin, "number of archers" becomes **number of teams** (at least 2), and the
    schedule, byes and sitting out (§5.3) apply to teams unchanged.
- **Stage 2** collects, for each team, a **team name** and `team_size` members, each with the
  §5.2 fields (name, bowstyle, handicap, and per-archer targets in advanced mode). Team names
  must be distinct, and member names must be distinct across the whole event, with the
  comparison and message rules of §5.2 (Assumption 78). "Update handicaps during matches" is
  not offered for teams (Assumption 77).

#### Team score distribution

- A team's distribution for a pass (or set, end or shoot-off) is the distribution of the sum of
  every member's arrows: each member's per-arrow PMF on their own target at their own handicap
  (§2), convolved `k` times for that member, and the members' totals convolved together
  (Assumption 76). The team's maximum is the sum of each member's `k` times their own maximum
  per arrow.
- The scorer enters **one score per team** per pass (or set or end), from 0 to that maximum.
  Percentiles, winners and the tie-break chain are as for individuals; closest to the middle asks
  which team shot the arrow closest to the middle.

#### Handicaps and wording

- Team scores do not give each archer's own score, so in team events there is **no per-pass,
  to-date, end or match handicap** and no handicap updating (Assumption 77): those columns and
  headings are left out of every table and export. Each member's starting handicap is shown
  where the team's members are listed (Stage 3, the team results headings and the exports).
- Wherever the round robin shows "Archer" (overview, match page, This pass table, leaderboard,
  per-pass results, archer results headings, CSV headers, PDF), a team event shows "Team" and the
  team name. The archer results section becomes **team results**: per team, the team name and
  members (with their starting handicaps) and the team's per-pass table (Pass, Opponent, Score,
  Percentile, with the Average row).
- The team CSV exports list the members: the team round robin leaderboard CSV
  (`Rank,Team,Members,Points,Passes decided,Exported`), the team results CSV
  (`Team,Members,Pass,Opponent,Score,Percentile (%),Exported`) and the team single match results
  CSV (`Match,Competitor,Members,Set/End,Score,Percentile (%),Set points/Running total,Exported`)
  have a `Members` column right after the team column, holding the member names joined with
  "; " in team order, for example `Ann; Abe` (owner's decision, 2026-12-24, Assumption 80).
  Individual CSVs are unchanged.
- The chart legend names the team and its members' handicaps, e.g. "Archers A (handicaps 30, 45)".

## 6. Data model (indicative)

- `Archer`: `name`, `handicap` (0-150), `bowstyle` (`Recurve` | `Compound` |
  `Barebow` | `Longbow`, affects target resolution per §5.2a in simple setup when
  indoor), `target_setup: TargetSetup | None` (the archer's own setup in advanced
  mode; `None` in simple mode, where the event's shared setup is used).
- `TargetSetup`: `distance` and its unit (`metre` | `yard`), `face_cm`, and an optional
  `face_type` (an `archeryutils` scoring system; `None` means "chosen from the
  bowstyle", as in simple mode). Derived: the distance in metres, and `indoor`
  (distance <= 25 m, §5.1). The standard distance, face-size and face-type options
  are defined alongside it.
- `Rotation` and `Event` are as below; `Event` takes the shared `TargetSetup` (or
  `None` in advanced mode, where every archer carries their own).
- `Rotation`: `pairs: list[tuple[int, int]]` (archer-index pairs facing off this
  rotation), `bye: int | None` (archer index shooting alone with no opponent this
  rotation — only when byes are shot), `sitting_out: tuple[int, ...]` (archer
  indices not shooting this rotation — only when byes are not shot). Its
  `matches` are the pairs followed by the bye archer's solo match, if any.
- `Event` (replaces the old fixed-pair `Match`): `archers: list[Archer]` (in
  schedule-position order, i.e. after the Stage 3 assignment),
  `total_arrows`, `n_pass`, `target_setup: TargetSetup`, `schedule: list[Rotation]`,
  `current_rotation_index` (the pass being shot), and `results: list[PassResult]`
  recorded so far. Precomputes each archer's own score distribution once
  (handicap + resolved target), independent of opponent. Scores are recorded one
  match at a time, and the event moves to the next rotation only on an explicit
  advance once the current rotation's matches are all scored.
- `Event` also takes the handicap-updating settings of §5.2c (`update_handicaps: bool`,
  `n_lookback`, `start_weight`; off by default), and can say which handicap an archer
  has for a given pass and the score distribution that gives, rather than one fixed
  distribution per archer.
- `PassResult`: per archer per rotation: `score`, `percentile`, `handicap`
  (equivalent), and (if paired) `winner` plus `decided_by` (`percentile` | `score` |
  `closest to the middle`, saying which step of the tie-break chain, §5.3, decided
  it).
- `LeaderboardRow` and the per-archer results (`h2h/outputs.py`): derived from the
  `PassResult`s of completed passes only (§5.4a); nothing is stored.
- `PairwiseResult`: for a given pair of archer indices, the aggregated win/loss/
  draw derived from every pass that pair has shared.
- `Team` (Feedback 11): `name`, `members: list[Archer]`. A competitor is an `Archer` or a
  `Team`; a round robin of teams uses teams where the list above says archers, with `k`
  arrows per archer per pass, and `PassResult.handicap` is `None` for teams.
- `MatchSettings` (Feedback 10): `system` (`sets` | `cumulative`), `arrows_per_end`,
  `set_points_to_win` (sets only), `n_ends` (cumulative only).
- `SingleMatch`: the two competitors, the handicaps used, the entered set or end scores, an
  optional shoot-off (scores and closest), and derived results (per set or end percentiles,
  set points or running totals, winner and `decided_by`: `sets` | `total percentile` |
  `total score` | `shoot-off`).
- `Series`: the `MatchSettings`, the competitors and their starting handicaps, and the list of
  matches with each rematch's handicap choice (`same` | `updated`); the tally is derived.

## 7. Assumptions made in this specification

(Also recorded in `Specification/logbook.md`.)

1. ~~Default round is a Portsmouth (60 arrows, single distance/face) rather than a
   WA18~~ Superseded by Feedback 2: round is now chosen per event (indoor:
   Portsmouth or WA18; outdoor: Assumption 12's fixed target), defaulting to
   indoor Portsmouth if the scorer doesn't change it. Superseded again by
   Feedback 4: the round mode is replaced by a distance and a face-size choice
   (§5.1), defaulting to 20 yd / 60 cm, which is the Portsmouth round.
2. Handicap scheme fixed to `"AGB"` (2023 scheme) rather than `"AGBold"`/`"AA"`/`"AA2"`.
3. ~~`n_pass` is restricted to exact divisors of 60~~ Superseded by Feedback 2:
   `total_arrows` is now itself a Stage 1 input (default 60), and `n_pass` is
   restricted to the divisors of whatever `total_arrows` is chosen, not a fixed
   set. The mechanism (snap-point control, no free-text arbitrary `n_pass`) is
   unchanged.
4. ~~Archers are paired strictly in entry order; no re-pairing/bracket UI is
   provided.~~ Superseded by Feedback 2: archers are now paired by a round-robin
   rotation schedule (Assumption 13) computed at Stage 1, not fixed entry-order
   pairs.
5. ~~Overall match tie-break: majority of passes decides the match~~ Superseded
   by Feedback 2: there is no longer one "match" per pair spanning the whole
   event (pairs now typically share only one pass under the rotation schedule).
   Each pairwise result (§5.4) is simply that pair's aggregate win/loss/draw
   across whatever passes they shared; with typically one shared pass, "majority
   of passes" and "single pass result" coincide. If the schedule ever gives a
   pair more than one shared pass (Assumption 13) and it ties evenly, that
   pairwise result is a draw, with no further tie-break.
6. ~~Pass-winner tie-break (equal percentile, which can occur at score/handicap
   extremes) is: compare raw scores, then coin flip if still equal.~~ Superseded by
   Feedback 5: percentile, then score, then the archers' judgement of whose arrow was
   closest to the middle, entered by the scorer; no coin flip (§5.3, Assumption 33).
7. All event state is in-memory only; there is no database and no persistence across
   process restarts.
8. ~~Charting uses `matplotlib` static images rather than an interactive JS charting
   library, to keep the dependency footprint small for a local single-user tool.~~
   Superseded by Specification/feedback.md "Feedback 1": charting now uses
   Chart.js (interactive, hover tooltips) per section 4/5.6 above.
9. ~~Bowstyle is collected only for display/record-keeping and never enters any
   calculation~~ Superseded by Feedback 2: bowstyle now determines which target
   an archer's PMF is computed against when indoor (§5.2a) — a real scoring-rule
   difference, not the excluded statistical variance correction (see §2's
   clarified exclusion note). Bowstyle still never affects `sigma_r` itself.
10. ~~`MAX_SCORE_PER_ARROW` is hard-coded to 10 rather than derived from the
    target's actual max ring value, per Specification/feedback.md "Feedback 1"
    ("hard code max score per arrow to 10 for now"). Confirmed still valid for
    every round/scoring-system combination in scope (Portsmouth, WA18, their
    compound variants, and the chosen outdoor target all top out at 10/arrow).~~
    Superseded by Feedback 5: advanced setup offers faces whose top ring is not 10
    (5-zone 9, 11-zone 11, field faces 5 or 6, Beiter hit/miss 1), so the maximum is
    read per archer from their own target (§5.2a).
11. The setup form's earlier fixed-20-rows / dynamic-add-more assumption is
    superseded: Stage 2 now shows exactly `n_archers` rows, since `n_archers` is
    fixed by Stage 1 before Stage 2 is shown.
12. ~~**Outdoor target** is a single fixed reference round for every bowstyle:
    `WA720`'s 70m distance / 122cm 10-zone face.~~ Superseded by Feedback 4: there
    is no longer a fixed outdoor target. The scorer chooses the distance and face
    size (§5.1), and every bowstyle shoots that same distance and face. (The
    reasoning that real WA rules give Compound and Barebow different outdoor
    distances/faces to Recurve still holds; modelling that is the deferred
    "advanced" setup mode, §3.)
13. **Rotation schedule generation:** a standard round-robin "circle method" is
    used, producing `n_archers - 1` rotations (even `n_archers`) or `n_archers`
    rotations with one bye each (odd `n_archers`) in which every archer faces
    every other archer exactly once. If `total_arrows // n_pass` is smaller than
    that, the schedule is truncated (partial coverage — some pairs never meet).
    If it's larger, the schedule repeats from the start to fill the remaining
    rotations (so later rotations can repeat earlier pairings rather than being
    left unscheduled).
14. ~~**Bye handling:** only the "shoot alone, no comparison" bye mode is
    implemented; the "sit out + additional rotation" mode and its toggle are not
    built.~~ Superseded by Feedback 3: both modes are now implemented behind a
    "Shoot byes?" Yes/No option (§5.1, §5.3). The mechanics of "No" are
    Assumption 15; "Yes" is the earlier behaviour (the bye archer shoots alone,
    recorded but with no win/loss), unchanged.
15. **Rotation count and catch-up rule when byes are not shot** (odd
    `n_archers`, "Shoot byes?" = No). `Specification/feedback.md` Feedback 3 says
    only that archers with byes sit that pass out and that "this will change the
    total number of passes it takes to shoot the full round" — it does not say by
    how much, so this rule is an assumption. Let `P = total_arrows // n_pass` be
    the passes each archer must shoot. The round-robin is run (cycling, as in
    Assumption 13) for the *largest* number of rotations `R` in which no archer
    would shoot more than `P` passes, with each rotation's bye archer sitting
    out. Byes are shared out as evenly as possible, so at that point every archer
    has shot either `P` passes or `P - 1`. If any archer has shot only `P - 1`,
    one final catch-up rotation is added in which just those archers are paired
    with each other (preferring opponents they have not yet faced) and everyone
    else sits out. Giving every archer *exactly* `P` passes is impossible when
    `n_archers` and `P` are both odd (every rotation has an even number of
    shooters, so the total number of passes shot is even, but `n_archers * P` is
    odd), so if the number of short archers is odd, one archer who already has `P`
    passes is added to the catch-up rotation as a partner and shoots `P + 1`.
    Rationale: this is the smallest schedule in which every archer shoots at
    least their full `total_arrows`, with the fewest "extra" passes. Example: 5
    archers, `P = 5` -> 7 rotations (6 round-robin rotations plus one catch-up
    rotation of two archers), 4 archers shoot 5 passes and 1 archer shoots 6.
    Revisit if a different compensation is wanted.
16. **"Shoot byes?" is shown only for an odd `n_archers`, and defaults to Yes** (the
    previously implemented behaviour). For an even `n_archers` the option is
    hidden and ignored, since there are no byes.
17. **Scores can be corrected until the pass is advanced.** Feedback 3 does not
    mention editing, but with scores now saved per match a mistyped score would
    otherwise be unrecoverable short of resetting the whole event. Saving a match
    again while its pass is current replaces its earlier results (recomputing
    percentile, equivalent handicap and winner); once the event advances, that
    pass is read-only.
18. **Longbow is scored exactly like Recurve/Barebow** (the plain scoring system
    for indoor rounds; the same fixed target outdoors), and like every bowstyle
    does not affect `sigma_r` (Assumption 9). Only Compound has a distinct indoor
    scoring variant.
19. **The handicap calculator's compound option is a Yes/No checkbox**, not the full
    bowstyle dropdown, because Feedback 3 only asks whether the round was shot
    "with a compound bow or not" — Recurve, Barebow and Longbow all score
    identically indoors.
20. **Match pages are addressed by position in the current pass.** A match's URL
    indexes the current rotation's matches (pairs first, then the bye archer's
    solo match if byes are shot), so the same URL refers to a different match
    after advancing. The overview page is the only supported entry point to them.
21. **No separate "finish" step.** The event is complete as soon as every match in
    the final pass has been scored (there is no advance button on the last pass),
    rather than requiring an extra confirmation click.
22. **Indoor/outdoor is inferred from the distance: indoor if at most 25 m, else
    outdoor.** (Feedback 8: in simple setup this is superseded by the chosen round's own
    `indoor` flag, Assumption 58; it still applies to advanced setup and to simple-setup
    events saved before Feedback 8, Assumption 60.) Feedback 4 asked for this to be inferred ("I think all distances >30m
    class as outdoor though check this"). Surveying every round in `archeryutils`
    (its AGB, WA, AA and IFAA sets): no round beyond 30 m is flagged indoor, which
    confirms that expectation. The indoor-flagged rounds are at 18 m, 25 m (WA 25m,
    Australian Indoor 2), 20 yd (Portsmouth), 25 yd (Bray II) and one 30 m round, the
    80 cm Stafford. At 30 m the sets disagree (the Stafford is indoor, but every
    other 30 m round is outdoor), so a pure distance rule cannot match every round
    there. The rule chosen, **indoor iff distance <= 25 m** (25 yd is about 22.9 m),
    classifies 18 m, 25 m, 20 yd and 25 yd as indoor and 30 m, 30 yd and beyond as
    outdoor, which matches the dominant usage at every offered distance. The cost: a
    scorer shooting the Stafford is given the outdoor arrow (5.5 mm instead of
    9.3 mm), a small effect on the handicap maths, and no reduced 10 for Compound.
    Revisit when the advanced setup mode lets the scorer state indoor/outdoor.
    Arrow diameters are the AGB handicap scheme's own (indoor 9.3 mm, outdoor 5.5 mm),
    chosen by the existing `per_arrow_pmf` from `target.indoor`.
23. **Compound's reduced 10 is applied only when the distance is indoor.** (Feedback 8:
    in simple setup this is superseded by the round's compound twin, Assumption 57; it still
    applies to simple-setup events saved before Feedback 8.)
    Feedback 4 says compound archers must "still have the reduced size 10"; the
    earlier requirement (Feedback 2) was explicitly "if indoor ensure compounds are
    using small 10", and `archeryutils` uses `10_zone_compound` only for indoor
    rounds (its outdoor compound rounds use plain `10_zone`). "Still" is read as
    continuing that behaviour, so an outdoor Compound archer scores the plain
    `10_zone` face. If the reduced 10 was wanted at every distance, drop the indoor
    condition in `resolve_target`.
24. **Standard options.** Distances: 18, 25, 30, 40, 50, 60, 70, 90 m and 20, 25,
    30, 40, 50, 60, 80, 100 yd. Faces: 40, 60, 80, 122 cm. These are the
    distances/diameters that occur in `archeryutils`'s standard single-face 10-zone
    rounds. Any combination can be chosen (e.g. a 122 cm face at 18 m), without
    checking that it corresponds to a real round; every combination was checked to
    work through the statistics engine at handicaps 0 to 150. Faces are given in cm
    for both unit systems (the imperial 4 ft face is the 122 cm face). 20 m was left
    out as it is not a standard WA/AGB target distance (it occurs only in junior
    and field rounds).
25. **Stage 3 pairing assignment.** The assignment is a uniformly random permutation
    of the archers over the schedule's positions, first drawn when Stage 2 is
    submitted so that reloading Stage 3 does not change it, and redrawn on request.
    The round-robin structure is unchanged, so redrawing changes which archers meet
    in which pass and who gets the byes, not the set of pairings overall (with a
    full round-robin every pair still meets once). A redraw prefers pairings that
    differ from the current ones (a plain reshuffle repeats the displayed pairings
    1 time in 6 with four archers, which would make the button look broken): it
    draws again, up to 50 times, until the who-meets-whom summary of every pass
    (including byes and sit-outs, ignoring the order within a pair) changes, and
    otherwise keeps the last draw. With only two archers there is one possible
    pairing and redrawing changes nothing. A random source can be injected, for
    tests.
26. **Graph view is one global setting, with its toggle on score-input pages only.**
    Feedback 4 says to "only display [the] button on score input pages, not summary
    pages", so the setting can only be changed from a match page. It still persists
    for the session, so the results page's "View chart" links (and the chart on the
    pair-history page's route) keep following it; they were not removed from the
    results page. If the links should always show, drop the condition in
    `results.html`.
27. **Reset confirmation.** The Reset link opens a confirmation page; only a POST from
    that page resets. It is a separate page rather than a browser pop-up, so it
    works without JavaScript. Resubmitting Stage 1 or Stage 2 still discards an
    event in progress without a confirmation (unchanged; not asked for).
28. **Handicap range.** 0 to 150 inclusive, as stated in Feedback 4; decimals are
    allowed (the field has a step of 0.1). Validation is in the Stage 2 form handler,
    next to the existing name/bowstyle/number checks.
29. **Unscored rows in the overview table** show "-" in the Score, Percentiles and
    Winner columns; the Actions text ("Enter scores" / "View / edit") is what shows
    whether a match has been scored. The earlier "Awaiting scores" status text is
    gone.
30. ~~**Advanced setup selection cannot be submitted.** Choosing Advanced at Stage 1
    shows the TBA message and disables the submit button; a forced POST is rejected
    with the same message rather than falling back to Simple.~~ Superseded by
    Feedback 5: advanced setup is built (Assumption 34).
31. **Chart score markers (Feedback 5).** "Show previous passes" is read as: show every
    score each of the two archers has shot in an earlier pass, whoever the opponent was
    (the old chart used only passes the pair had shared, so a pair that has not met
    before showed nothing). "Latest" is the pass currently being scored, so by default
    a match page shows just this pass's two scores (none before they are saved), and
    ~~the pair-history page, which has no match being scored, shows the current pass's
    scores of the two archers too.~~ Superseded by Feedback 8: the pair chart on the results
    page shows every pass the pair shared by default (Assumption 63). Pass labels are drawn on the chart as "P" and the
    pass number, rotated beside the line near its top, in the archer's colour: the first
    archer's on the left of the line and the second's on the right by default, switched to
    the other side if that would stick out of the plot or cross another marker line, and
    stacked if they would still overlap (found necessary in browser testing: a one-unit
    margin is under 8 px on a wide axis). The pair-history page and the match page share the
    one chart and payload.
32. ~~**Handicap moved out of the match heading only.** Feedback 5 says to remove the base
    handicap "from title of score input pages and instead add it to legend", which
    could mean removing it from the page entirely. It is removed from the heading, and
    shown in the legend when graph view is on, but kept beside each archer's score
    box, because with graph view off (the default) the legend does not exist and
    Feedback 4 asked for handicaps to be visible on the match page.~~ Superseded by
    Feedback 6 (Assumption 41): no handicap beside archers' names while scoring at all.
33. **Tie-break details.** (a) Two percentiles are tied if they differ by a relative amount
    below 1e-9: a percentile is a sum of probabilities, so (for example) the percentile of
    a score at or above an archer's maximum is 1 only to within rounding, and exact
    floating-point equality would let rounding noise decide a pass. The tolerance is
    relative because rounding error in a sum is relative to the sum, and scores far in
    the lower tail have percentiles around 1e-18, where an absolute 1e-9 would wrongly
    call every pair tied. (b) "Closest to the middle" is entered as two
    mutually exclusive tick boxes shown always on paired matches (the scorer cannot
    know in advance that a tie will occur, and the percentile is not known until the
    scores are saved), made exclusive by script on the page and by the server. (c) A
    tie that is not resolved is rejected rather than stored, so a pass is never saved
    without a winner; it needs no extra state (no "pending" pass), and the entered
    scores stay in the form. (d) A tie-break tick can be edited like any score until
    the pass is advanced (Assumption 17).
34. **Advanced setup.** (a) Face type means an `archeryutils` scoring system, because
    that is what `archeryutils` offers for the "face type" and what sets the
    ring scores. Feedback 5 says "target face type and shape"; `archeryutils` has no
    non-circular faces, so "shape" is read as the face size, which is a separate dropdown.
    The face types offered are all of: `5_zone`, `10_zone`, `10_zone_compound`,
    `10_zone_6_ring`, `10_zone_5_ring`, `10_zone_5_ring_compound`, `11_zone`,
    `11_zone_6_ring`, `11_zone_5_ring`, `WA_field`, `IFAA_field`, `IFAA_field_expert`,
    `AA_national_field`, `Beiter_hit_miss`, `Worcester` and `Worcester_2_ring` (not the
    "Custom" placeholder, which needs ring data a dropdown cannot supply), with a readable
    name for each. (b) Face sizes: the diameters used by `archeryutils`'s standard rounds,
    20, 35, 40, 50, 60, 65, 80 and 122 cm (the Worcester face's 16 inches is offered as the
    nearest, 40 cm), including ones too small for the standard 10-zone faces; any
    combination is allowed (Assumption 24). (c) Distances: the simple-setup list (Assumption
    24), which excludes the unusual distances used by field and some novelty rounds. (d)
    Bowstyle is still required, but has no effect on the target in advanced mode: the
    scorer's chosen face type is used as given (so the reduced 10 for Compound indoors is
    chosen by picking a compound face type). (e) Each archer's indoor flag comes from
    their own distance (Assumption 22). (f) The statistical engine needed no change:
    for every face type, at seven face sizes, four distances and handicaps 0, 50, 100
    and 150 the per-arrow distribution sums to 1 and its mean equals `archeryutils`'s
    own `arrow_score`, and every face scores in whole numbers. (g) The advanced
    per-archer fields default to a standard 10-zone 60 cm face at 20 yd.
35. **Chart axes with different faces.** Archers on different faces have different score
    ranges, so the chart's x-range is a single window that covers both archers'
    distributions and every score marker, and the y-axis is shared, as before.
36. **"Completed pass".** "Live up to the last completed pass with all results inputted"
    is read as: the leaderboard, the per-archer results and the exports use only passes
    in which every match has been scored. A partly scored pass is left out until its
    last match is saved, so a leaderboard is never based on only some of a pass's
    matches. This applies to the new outputs only: the existing Results page sections
    (pairwise results and per-pass results) still show matches as soon as they are
    saved. A bye (solo) match counts as scored when its score is saved. A pass in
    which an archer sat out has no row for them.
37. **Leaderboard ranking.** Ordered by points (passes won). Archers on equal points get
    the same rank (competition ranking: 1, 2, 2, 4) and stay in event order, because
    Feedback 5 specifies no further tie-break. A "Passes decided" column is added so
    that an archer with fewer decided passes (a bye or sit-out) is not mistaken for a
    weaker one; ranking by points alone is as specified.
38. **Per-archer results page.** The heading's "handicap" is the handicap entered at
    Stage 2 (the "base" handicap), as distinct from the per-pass "Handicap" column,
    which is the handicap implied by that pass's score. The "total score" is the sum of
    the archer's scores in the completed passes. The average row averages the three
    numeric measures (Score, Percentile, Handicap) and has no value for Pass and
    Opponent (its label "Average" spans those two columns): Pass is an integer but
    averaging pass numbers is meaningless.
39. **Exports.** CSV is plain UTF-8 (no byte-order mark, so that `pandas.read_csv` gets
    clean column names; Excel may need the file imported as UTF-8 to show accents). The
    PDF is generated with `fpdf2` (a small, pure-Python library, chosen over
    `reportlab` for its smaller footprint) using its built-in Helvetica font, which
    covers Latin-1 only, so other characters are replaced by `?`. "Exports of all" is
    read as every output being exportable: the leaderboard and the archer results as CSV
    (two files, since two tables do not share a tidy layout), and everything in one PDF.
    The per-archer CSV omits the Average rows.
40. **Calculator rounds.** "All standard indoor/outdoor rounds" is read as the rounds the
    AGB handicap scheme is built for: indoor = `archeryutils`'s `AGB_indoor` and
    `WA_indoor` sets (Bray I and II, Stafford, Portsmouth, Worcester, Vegas, Vegas 300,
    WA 18 m and WA 25 m, with their triple-spot variants); outdoor = `AGB_outdoor_imperial`,
    `AGB_outdoor_metric` and `WA_outdoor` (York, Hereford, Bristol, ..., Metric, Short and
    Long Metric, WA 1440, WA 70 m, ...). Left out: the Australian (AA) sets, the
    visually-impaired sets, field and IFAA rounds, the experimental WA 660 rounds and the
    miscellaneous set. The compound variants are not listed separately: the compound
    checkbox, shown only for indoor rounds, switches the chosen round to its compound
    variant where `archeryutils` defines one.
41. ~~**No handicap beside an archer's name while scoring (Feedback 6).** The feedback says
    "Do not display handicap next to archer names during score input. Ignore previous
    instructions saying to". Three earlier requests asked for the handicap on the match page:
    Feedback 4 (in the heading and beside the score boxes), Feedback 5 (out of the heading,
    into the chart legend) and Assumption 32's compromise. All are read as withdrawn: the
    match page's heading, score-box labels and the chart's legend show the archers' names only.
    This leaves the match page without any display of the starting handicap, which is the
    intent as read; if the legend should keep it, restore the `legend` label in
    `h2h/chart_data.py`. The handicap implied by the pass's score (a result, not an input) is
    shown in the This pass table instead (Assumption 44). Handicaps still appear on the
    results pages (Assumption 47).~~ Partly superseded by Feedback 7 (Assumption 51): the
    chart legend shows the handicap again; the heading and the score-box labels stay names only.
42. **Percentile display precision.** "Increment decimal places displayed until they are
    different, unless they are both 100%" is implemented on the percentage values (percentile
    times 100) for a pair, adding a decimal place at a time from one up to a limit of 20.
    "Both 100%" is read as the case where no number of decimals could tell them apart, i.e. the
    two are tied within the tie-break tolerance (Assumption 33), so a pair that rounds the same
    at one place only because both are near 100% but really differ (99.97 and 99.98) is shown
    as 99.97 and 99.98. A pair that is still identical at 20 places (for instance two
    probabilities far below 1e-18) stays at one place. The rule applies only where two
    percentiles sit side by side; a bye match and the per-archer tables use one decimal place.
    The CSV and PDF exports keep one decimal place (they have no pair).
43. **Tie-break boxes are driven by the server.** A tie can only be known after saving (the
    percentile needs the saved score), so the boxes appear on the page that asks for them
    after a tie is refused, and on a match page whose saved result was decided by the tick. A
    scorer cannot pre-tick them before a first save; it is one extra click only in the rare
    tie. The page needs no script to reveal them.
44. **The This pass table's Handicap column** is the handicap implied by the score shot in
    that pass (the same "equivalent handicap" as the per-archer results), to one decimal
    place and "-" for 0; it sits between Percentile and Winner. "Per pass handicap" is read
    this way rather than as the handicap the archer was given for the pass (which, with
    handicap updating, differs from the entered one and is not displayed, §5.2c).
45. **Per-pass results on the Results page.** The shared table partial is used for this
    page and the match page, so the format is identical. Passes are titled "Pass N" (they
    were "Rotation N"), matches are separated by a 3 px double rule, and the "Opponent" and
    "Won?" columns of the old table are replaced by the grouping and the Winner column.
    Matches that are not yet scored are omitted, and archers sitting a pass out are not
    listed (as before).
46. **Export date-time stamp.** The time is the local time of the machine running the app,
    to the second, taken when the file is requested. It is in the file name, in a final
    `Exported` column of each CSV (a repeated value, kept so the file still carries its time
    if renamed and so the CSV stays a plain table with one header row, rather than a comment
    line that spreadsheets and `pandas.read_csv` would treat as data), and in the PDF.
47. **Starting and to-date handicap.** "To date handicap is calculated from total score over
    number of arrows shot so far": the total of the archer's scores in the completed passes
    over `n_pass` times the number of those passes (every pass they shot, byes included), as
    an equivalent handicap on their own target (the machinery that gives a pass its
    handicap). It is a single value per archer, repeated on each of the archer's rows in the
    archer-results CSV, rather than a running value per pass. The feedback asks for it in the
    exports; it is also shown on the Archer results page (heading) and the leaderboard so
    the pages and exports keep matching (§5.4a). The old CSV column "Handicap" (the entered
    one) is renamed "Starting handicap".
48. **Stage 2's submit button** reads "Continue to Stage 3".
49. **Handicap updating: formula, defaults, limits.** Feedback 6 describes the weighted average
    in words; the formula of section 5.2c is this reading: the starting handicap counts as
    `start_weight` passes' worth of arrows and the recent shooting as `m` passes' worth,
    averaged by those weights; `m` is capped by the passes actually shot. The feedback gives
    the default of the start weight (`n_arrows / n_pass`) but none for `n_lookback`, so it
    defaults to the same number of passes, which uses every arrow shot so far (what the
    earlier "Future Plans" wording described); the scorer can lower it. (Feedback 7 then set the
    default to 4, Assumption 52.) Both must be whole
    numbers of at least 1 (a start weight of 0 would drop the starting handicap as soon as
    there is data; not asked for). The recent handicap uses `archeryutils`'s rootfinder, so
    it inherits its limits: a very high score saturates (a perfect pass gives the highest
    handicap at which that score rounds to the maximum, not 0) and a pass of `n_pass` arrows
    is a noisy estimate, which is why the starting weight exists; a total of 0 has no
    handicap and is treated as 150, and the average is kept within 0 to 150. The updating is
    self-referential by design: an archer who improves has a higher bar the next pass, so
    their percentiles for good scores fall; the scorer should expect that.
50. **Where the choice lives.** It is an event-wide setting on Stage 2 shown only in advanced
    mode (as the feedback says); simple mode never updates handicaps. It is stored with the
    archers when Stage 2 is submitted, and the Stage 2 form refills it after an error.
51. **The legend's handicap (Feedback 7).** "I want the in legend handicap from feedback 5 back"
    restores "Name (handicap H)" in the chart legend and nothing else: Feedback 6's removal
    still holds for the heading and the score-box labels. Feedback 5 gave "the base handicap";
    with handicap updating (§5.2c) the plotted curves are built from the handicap for the
    current pass, so a legend that kept showing the entered handicap next to a curve built from
    a different one would mislead. The legend therefore shows the handicap the curve is
    built from: the entered handicap, in the format Feedback 5 used (22.5 stays 22.5, 15.0 shows
    15), when handicaps are not updated, and the current pass's handicap to one decimal place
    when they are (the same figure as the Pass starting handicap column, Assumption 53). This is
    also what makes the change in the curves between passes visible.
52. **Default `n_lookback` is 4 (Feedback 7).** The feedback's reason is that for the final pass
    of a 60-arrow round the distribution should be based only on the arrows shot so far in the
    round. With 12-arrow passes a 60-arrow round has five passes, so the final one has four
    earlier passes and a lookback of 4 covers all of them (which is also what 5 gave). It is read
    as a fixed default of 4, as written, rather than "the number of passes minus one": a
    shorter event then looks back over every pass it has (a lookback larger than the passes shot
    is capped at those), and a longer one over only its last four. The start weight's default
    is unchanged (the passes per archer, as Feedback 6 specified). Only the default changes;
    the scorer can still enter any whole number of at least 1.
53. **The per-pass starting handicap column.** "All tables that display the per pass handicap
    (handicap of arrows shot that pass) should display also the per pass starting handicap
    (used to generate the distribution the score is evaluated against)", "when using moving
    average handicaps", is read as: the match page's This pass table, the Results page's
    per-pass tables, the Archer results page's tables, the archer-results CSV and the PDF each
    get one more column, **Pass starting handicap** (one decimal place), next to the existing
    **Handicap** (the one the pass score implies), and only when handicaps are being updated;
    with updating off the pass starting handicap would always equal the entered handicap, so the
    column is left out of the tables, the CSV and the PDF (the CSV's columns therefore depend
    on the event's setting). It is named "Pass starting handicap" rather than "Starting
    handicap" because that name already means the handicap entered at Stage 2 (Assumption 47).
    The value is not stored: it is worked out from the handicaps of the earlier passes
    (`Event.handicap_for`), which are fixed once a pass is advanced past, so it is the same
    figure the pass's percentile was judged against. The Average row of the Archer results
    tables averages it. The leaderboard and the to-date handicap are unchanged.
54. **The plotted distributions change between passes (Feedback 7: "confirm").** The chart is
    built from `Event.distribution_for` for the current pass, which uses the handicap for that
    pass, so with updating on an archer's curve is built from a different handicap, and so is
    different, in each pass after they have shot (and identical across passes with updating
    off). This was already so after Feedback 6; Feedback 7 adds tests over the HTTP routes and a
    real-browser check that read the plotted curve for the same archer in successive passes, and
    the legend's handicap (Assumption 51) shows it. One consequence to expect: the vertical
    markers of earlier passes' scores (the "show previous passes" box) are drawn against the
    current pass's curve, not the curve each was originally judged against.
55. **Numbering.** The Feedback 7 list in `feedback.md` numbers its items 1, 2, 2, 3; they are
    taken as four items (legend, confirm, per-pass starting handicap, default `n_lookback`),
    which are Assumptions 51, 54, 53 and 52.

56. **Which rounds simple setup offers (Feedback 8; the owner's choice).** "Simple mode select
    round rather than face and distance. Use archery utils round definitions, such as
    Portsmouth 60cm 10 zone, 20y." Asked, the owner chose rounds shot at **one distance on one
    target face** only: every pass of an event uses one target, as before, and a round that
    changes distance (York, WA 1440, most imperial outdoor rounds) would need each pass mapped
    to a distance. The list is built from `archeryutils`'s own round sets at run time (every
    round whose passes all share one distance, diameter and scoring system), so it follows
    the installed `archeryutils` version. Every round set is searched, including Archery
    Australia's and the miscellaneous set (Frostbite, Lancaster, the 252s and the 2 and 3 dozen
    practice rounds, which suit club head-to-heads); imperial outdoor, field and AGB VI rounds
    all change distance or face, so that rule leaves them out. The single-target IFAA Indoor
    and WA VI rounds are kept. Owner: the list can be trimmed to chosen sets if it is too long.
57. **Compound twins (Feedback 8; the owner's choice).** `archeryutils` lists the compound and
    triple-face versions of many rounds as separate rounds. Asked, the owner chose to hide the
    compound versions and give Compound archers that round's compound scoring automatically, as
    simple setup already did indoors. A round counts as another's compound twin only if its
    codename is the other's with `_compound` inserted (`portsmouth_compound`,
    `wa18_compound_triple`) **and** it has the same distance and diameter; rounds named
    "Compound" that are not twins by that rule (WA 50m Compound, WA 40m Compound, WA 660 (50m)
    Compound and its 6-zone version) are different targets, so they are listed as rounds of
    their own and shot as defined by every archer. A round with no twin (Worcester, Vegas
    300, every outdoor round) is shot as defined by Compound archers too; outdoors this
    matches Assumption 23, and indoors it follows `archeryutils`, which defines no compound
    version of those rounds.
58. **Indoor or outdoor comes from the round (Feedback 8).** The round's own `indoor` flag
    is used rather than the 25 m rule of Assumption 22, so the round is computed exactly as
    `archeryutils` (and the calculator, §5.5) computes it. This resolves the Stafford case
    Assumption 22 noted (30 m, indoor). One quirk is inherited: `archeryutils` flags the IFAA
    Indoor rounds (10 yd) as outdoor, so they use the outdoor arrow diameter.
59. **Total arrows follows the round, but can be changed (Feedback 8; the owner's choice).**
    Choosing a round sets Total arrows to the round's arrow count, because a round implies
    one; the scorer can still change it, since a head-to-head event is often shorter or
    longer than the round. Only choosing a round sets it: changing Total arrows afterwards
    does not change the round.
60. **Events saved before Feedback 8.** Their simple setup stores a distance and a face size,
    not a round, and they may have been started. Changing their target would change their
    results, so they keep it and compute exactly as before (§5.2a); the event document's
    schema version goes from 1 to 2, and a version 1 document is read unchanged apart from
    its version number. Only a new or re-submitted Stage 1 stores a round.
61. **Distinguishable names (Feedback 8).** "If 2 names are identical, raise an error": names
    are compared after removing leading and trailing spaces and ignoring case, since "Alex"
    and "alex " cannot be told apart on a scoresheet; "Alex W" and "Alex T" are different. The
    check runs after each row's own checks, and the first repeated name found (in row order)
    is reported, with its later row highlighted. Names are stored as typed (trimmed), not
    changed in case.
62. **"End" handicap (Feedback 8).** "Change 'to-date' to 'end' once event is completed": the
    event is complete when every pass of its schedule is completed (the same condition that
    sets the stored status to `complete`). The rename applies to the pages and the exports,
    so that a file exported after the last pass says what it is. Before then the name stays
    "to-date".
63. **Pair chart on the results page (Feedback 8).** "If pair shown has had more than one match
    together then vertical lines for all shared passes should be plotted by default": the
    results page's pair chart has no pass being scored, so its default markers are now the
    scores of every completed or scored pass the two archers shot against each other (one
    pass or several; a pair who never met shows none). The match page keeps showing only the
    current pass by default. The "Show previous passes' scores too" checkbox still adds every
    scored pass of both archers, whoever the opponent.
64. **Format chosen first (Feedback 10).** "User to select which mode they want at very start
    when creating a new event": the choice is made before Stage 1 and cannot be changed later,
    because the two formats store different setup and scores. There is no default, so the user
    cannot start the wrong format by accident.
65. **Set or cumulative, not tied to bowstyle (Feedback 10).** "Compound or set system" names the
    two World Archery match formats (recurve-style sets; compound-style cumulative scoring). The
    scorer chooses one for the match, whatever bows are used, since a handicapped match can mix
    bowstyles.
66. **Drawn sets (owner's choice, 2026-12-24).** A set is judged by percentile like a pass. It is
    drawn, 1 set point each as in World Archery, only when both percentile (Assumption 33's
    tolerance) and score are equal; there is no closest-to-the-middle decision within a set.
67. **Shoot-off (owner's choice).** A shoot-off follows World Archery (one arrow each; one per
    member for a team) but is judged like a pass: percentile in the one-arrow distribution, then
    score, then closest to the middle. In the set system it happens when both competitors have
    `set_points_to_win - 1` points, which with the default 6 is 5-5, as in World Archery.
68. ~~**Cumulative decision (owner's choice).** The winner has the higher percentile of their match
    total. If the percentiles are equal (for example both totals perfect) the shoot-off decides,
    without first comparing totals.~~ Superseded by the owner on 2026-12-24 ("change this tie
    handling to match the round robin"): the winner has the higher percentile of their match
    total; equal percentiles go to the higher total, as in the round robin; only equal totals too
    go to the shoot-off, which takes the place of the round robin's closest-to-the-middle step
    and itself ends with closest to the middle.
69. **Running percentile.** The percentile of the running total after each cumulative end is
    shown, as in the option the owner chose, so the scorer can follow the match end by end; only
    the final total decides it.
70. **Corrections.** Only the latest set or end (or the shoot-off) can be corrected, because an
    earlier correction could change when the match ended, which would invalidate later sets. The
    whole latest match stays correctable in that way until a rematch starts. A correction can
    reopen a match that had been decided, and the match is then judged afresh; the owner accepted
    this as built (2026-12-24, Assumption 79 note).
71. **Updated handicaps for a rematch (owner's choice).** "Rolling updated handicaps from how the
    archers show in the previous match": the handicap of the arrows shot in the previous match
    only (shoot-off excluded). The owner preferred this to reusing the round robin's weighted
    moving average. A short match (15 arrows) gives a noisy handicap, and that is intended: the
    rematch should adapt quickly to an archer shooting differently from what their starting
    handicap says (owner, 2026-12-24). Rounded to one decimal place to match the precision of
    Stage 2 handicaps.
72. **A rematch keeps the settings.** The series compares like with like, so the scoring system,
    match length, targets and competitors stay the same; a different match needs a new event.
73. **No handicap updating within a single match.** The round robin's "Update handicaps during
    matches" works over passes; a single match is short, and rematches provide the updating the
    owner asked for.
74. **Match length limits.** Arrows per set or end, set points to win and number of ends are whole
    numbers from 1 to 30, so that nonsensical values are rejected while unusual formats remain
    possible. The defaults are World Archery's (individual: 3 arrows, first to 6, 5 ends; team: 2
    arrows per archer, first to 5, 4 ends; owner's choice for team matches).
75. **Team size and arrows per archer (owner's choice).** Teams of 2 to 6. "How many arrows per
    archer (default 3 if team of 2, 2 if team of 3)" is arrows per archer per pass; the owner chose
    a default of 2 for every team larger than 2. Total arrows counts every arrow the team shoots,
    not each archer's (owner's correction, 2026-12-24), so team pass length must divide it.
76. **Team distribution.** Arrows are independent (`mathsExplained.md` section 9, item 3, applies to
    every member), so a team total's distribution is the convolution of every member's arrow
    distributions, each on their own target. A team of archers with different targets is
    therefore handled exactly.
77. **No handicaps from team scores (owner's choice).** A team score cannot be split between its
    members, and a team total has no standard handicap, so team events show no per-pass, to-date,
    end or match handicaps and offer no handicap updating or updated-handicap rematch. Members'
    starting handicaps are used throughout.
78. **Team and member names.** Team names must be distinct, as archer names (Assumption 61); member
    names must be distinct across the event, because one archer cannot shoot in two teams at once.
79. **Corrections that reopen a decided match; larger default on a tie (owner-approved
    2026-12-24).** (a) Correcting the latest set or end can reopen a match that had been decided
    (for example a match won on set points, or one with a shoot-off due); the match is then
    judged afresh from the corrected scores. Once a shoot-off has been entered, only the
    shoot-off is correctable. The owner accepted this as built. (b) For the team default arrows
    per archer (Assumption 75), when two valid values are equally near the wanted default the
    larger is taken: 60 arrows with teams of 4 (valid 1, 3, 5, 15) default to 3, not 1. This
    replaces the earlier "the smaller of two equally near".
80. **Members column in team CSVs (owner's decision, 2026-12-24).** The team CSV exports carry a
    `Members` column after the team column, with the member names joined with "; " in team order
    (§5.11). A team's member names are distinct (Assumption 78) and cannot contain a line break,
    and the CSV writer quotes a name containing a comma, so the cell is unambiguous for names
    without "; ". Individual CSVs are unchanged.
81. **"total score" as a decided-by value (owner-approved wording, 2026-12-24).** A cumulative match whose total percentiles are equal and which is settled on the
    higher total reports `decided_by` "total score", distinct from "total percentile" and
    "shoot-off" (§5.10).
82. **Whole-number scores in validation messages (owner-approved, 2026-12-24).** An out-of-range
    score or handicap is quoted as a whole number when it is one ("got 31", not "got 31.0"); a
    fractional value is quoted as entered ("got 30.5").
