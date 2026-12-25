# Logbook
For AI agents to note their work

# Assumtions

The following assumptions were made when turning `Specification/humanSpec.md` into
`AISpec.md` / `prd.json`, since they were not fully specified by the human spec:

1. Default round is a Portsmouth (60 arrows) rather than a WA18; a round-selection
   control is a reasonable future enhancement but not required for v1.
2. Handicap scheme fixed to `"AGB"` (2023 scheme) rather than `"AGBold"`/`"AA"`/`"AA2"`.
3. `n_pass` is restricted to exact divisors of 60 (`1,2,3,4,5,6,10,12,15,20,30,60`), so
   every pass is the same length and the round divides evenly. Default `n_pass = 12`.
4. Archers are paired strictly in entry order (1v2, 3v4, ...); no bracket/re-pairing UI.
5. Overall match tie-break: majority of passes wins; an even split is shown as a draw,
   with no further tie-break (e.g. sudden-death pass) implemented.
6. Pass-winner tie-break (equal percentile) is: compare raw scores, then coin flip.
7. All match state is in-memory only; no database, no persistence across restarts.
8. Charting (advanced mode) uses `matplotlib` static images rather than a JS charting
   library, to minimise dependencies for a local single-user tool.
9. Bowstyle is collected for display/record-keeping only and never enters any
   calculation, per the explicit exclusion of the bowstyle-variance correction in
   `Specification/humanSpec.md`.
10. The setup form shows a fixed 20 archer rows rather than a dynamic "add more"
    control, to avoid losing already-typed rows on a page reload without adding
    client-side JS state management.

Assumptions 1, 3, 4, 5, 9, and 10 above are superseded by Feedback 2 (see
`Specification/AISpec.md` section 7 for the full, current list, numbered 1-14 -
superseded ones are struck through there with a note on what replaced them,
rather than deleted, so the history of why is kept). New assumptions from
Feedback 2 worth calling out here:

11. Outdoor mode uses one single fixed target (WA720's 70m/122cm face) for every
    bowstyle, rather than modelling the real per-bowstyle outdoor distance
    differences (e.g. Compound at 50m) - that would require "different distance
    per archer", which `Specification/feedback.md` explicitly defers to a future
    "Advanced mode".
12. Rotation scheduling uses the standard round-robin "circle method"; if fewer
    rotations are available than a full round-robin needs the schedule is
    truncated, if more are available it repeats from the start.
13. Of the two bye-handling modes `Specification/feedback.md` asked to toggle
    between, only "shoot alone, no comparison" is implemented (confirmed via
    clarifying question); the "sit out + additional rotation" alternative's
    fairness mechanics were never fully specified, so it -- and the toggle
    itself -- are not built. Flagged prominently in case the toggle was actually
    wanted now.

# Implementation History

## Task 1: Project scaffolding and dependencies (complete)
Added Flask, numpy, scipy, matplotlib, pytest via `uv add`. Created `h2h/` package
(`app.py` with a `create_app()` factory, placeholder `stats.py` to be filled in by
task 2) and root `main.py` entry point. Verified `uv run main.py` starts a real
server and `GET /` returns 200; verified `h2h.stats` imports without Flask. Tests in
`tests/test_app.py`. No issues.

## Task 2: Per-arrow score PMF from handicap (complete)
Implemented `h2h.stats.per_arrow_pmf`, decomposing the same ring-tail terms
`archeryutils.HandicapScheme._s_bar` uses internally (`exp(-((arrow_radius +
ring_radius)/sigma_r)**2)`) into per-ring hit probabilities instead of just their
mean, by taking successive differences of the ring "tail" (miss-beyond-this-ring)
probabilities. Verified against archeryutils across 5 handicaps x 2 target faces
(Portsmouth, WA18): PMF sums to 1, all probabilities >= 0, and
`sum(score*prob) == archeryutils.arrow_score(handicap, target)` to within 1e-6 -
this numerically confirms the hand-derived telescoping-sum decomposition is
correct. Tests in `tests/test_stats.py`. No issues.

## Task 3: n_pass score distribution via convolution (complete)
Implemented `h2h.stats.n_pass_score_distribution` via exact discrete
self-convolution (`numpy.convolve`) of the per-arrow PMF, n_pass-1 times. Verified
sums to 1, mean scales linearly with n_pass (matches n_pass * archeryutils mean),
n_pass=1 reproduces the input PMF exactly, and n_pass<1 raises ValueError. Tested
at n_pass in {1, 6, 12, 60} (60 being the full round) - even at 60 arrows this is
computationally trivial, so no need for a Gaussian/CLT approximation or Monte
Carlo fallback. Tests in `tests/test_stats.py`. No issues.

## Task 4: Percentile computation and pass-winner decision (complete)
`percentile` (already added in task 2's commit) and the new `decide_pass_winner`
implement the comparison method from Testing/idea_evaluation.md: compare each
archer's percentile under their own distribution, tie-break on raw score, then on
a coin flip (injectable `random.Random` for deterministic testing). Verified
percentiles are bounded in [0,1] and hit their expected extremes, winner-decision
picks the higher percentile, falls back to raw score on a tie, and produces both
outcomes over repeated calls when fully tied. Tests in `tests/test_stats.py`. No
issues.

## Task 5: Match/round data model and orchestration (complete)
Added `h2h/models.py` with `Archer`, `Pass`, `Match`, and `default_round()`
(Portsmouth, per Assumption 1). `Match` validates `n_pass` against the full set of
divisors of 60, pre-computes both archers' n_pass score distributions at
construction time (cheap per task 3), and exposes `record_pass`/`result`/`pass_wins`.
Overall result is majority-of-passes, draw on an even split, per Assumptions 4-5.
Verified invalid n_pass rejection, correct pass count for n_pass=12, tally
updates, majority-wins and even-split-draw outcomes, and that `result()` before
completion raises. Tests in `tests/test_models.py`. No issues; `models.py` is the
first module to depend on `stats.py`, and both remain Flask-independent.

## Tasks 6-9: Web UI - setup, scoring, mode toggle, advanced charts (complete)
Implemented together since the templates are cross-referential (base.html's nav
needs the toggle route to exist to build its `url_for`, matches.html needs
match_view to exist once any match is created, etc.), but verified and logged
against each task's own criteria:

- **Task 6** (`h2h/state.py` `SessionState`, `/`, `/start`, `/matches` routes,
  `setup.html`/`matches.html`): archers entered via a fixed 20-row form (simpler
  than dynamic add-row JS for a v1, per Assumption below); n_pass chosen via a
  real `<input type=range>` slider whose JS snaps across the exact divisor-of-60
  values (`VALID_N_PASS`), with server-side re-validation in `/start` as a
  defence in depth (caught a real bug here: `SessionState.start_matches` was
  mutating `self.n_pass`/`self.matches` *before* constructing the `Match`
  objects, so an invalid n_pass left the session half-updated and crashed the
  next page render — fixed by validating/building all matches into a local list
  first and only committing to state once construction succeeds). Odd archer
  counts flag the last archer as unpaired without crashing.
- **Task 7** (`/match/<idx>`, `/match/<idx>/pass`, `match.html`): one score box
  per archer per pass; submitting shows that pass's winner, running pass tally,
  and (once complete) the overall result, all read directly from the `Match`
  object so the UI can't drift from the stats engine's decision.
- **Task 8** (`/mode` route, nav toggle in `base.html`): toggles a single
  `SessionState.mode` field; since match/pass state lives separately from mode,
  toggling never touches entered scores. Verified via a test that scores a pass,
  toggles mode, and confirms the score is still shown.
- **Task 9** (`h2h/charts.py` + `/match/<idx>/pass/<n>/chart.png`): renders a
  two-panel matplotlib bar chart (per archer) of their n_pass distribution with
  their actual score marked, returned as a real PNG response; the maths
  explanation and the bowstyle-exclusion note are in `match.html`, shown only
  when `mode == 'advanced'`.

Verified with a full Flask test-client suite (`tests/test_app.py`, isolated
`SessionState` per test) covering all of the above, plus a manual smoke test of
the real `uv run main.py` server via curl for the full flow (setup -> start ->
score a pass -> toggle mode -> view chart). No outstanding issues.

Assumption added beyond `AISpec.md`: the setup form uses a fixed 20 rows rather
than a dynamic "add more archers" control, to avoid either losing already-typed
rows on a page reload or adding client-side JS state management for something
not required by `Specification/humanSpec.md`. Sufficient for a single club-night
session; revisit if more than 20 archers are needed.

## Task 10: End-to-end integration check (complete)
Added `tests/test_integration.py`, exercising the full HTTP flow (setup -> start
-> score every pass -> result) against the real Flask app rather than calling
`h2h.models`/`h2h.stats` directly, since those were already verified in isolation
by tasks 2-5. Covers the three criteria in prd.json:
- Full session completes without error for 2 archers over a full n_pass=12 round.
- A directional worked example (one archer scoring the maximum possible pass
  score every pass, the other scoring zero every pass) always produces that
  archer as the overall winner -- this holds for any pair of handicaps because
  `percentile` is a CDF and therefore monotonic in score, so it's a valid
  "independently computed expectation" without needing to hand-derive the
  underlying Gaussian-model probabilities again (already cross-checked against
  archeryutils's own numbers in `tests/test_stats.py`).
- Because there is no persistence layer (Assumption 7), "restarting clears
  state" is verified as: a second, independently-constructed app/`SessionState`
  never sees a first instance's matches.

Final full suite: 101 tests passing (`h2h/stats.py`, `h2h/models.py`,
`h2h/state.py`, `h2h/charts.py`, `h2h/app.py` routes, and this integration
suite). All 10 prd.json tasks are now `"completed": true`. Also re-ran a manual
smoke test of the real `uv run main.py` server via curl (setup, start, score a
pass, toggle to advanced mode, fetch the chart PNG) to confirm behaviour matches
the test-client results outside of Flask's test harness.

Suggested follow-ups (out of scope for this prd, listed for awareness):
`Testing/idea_evaluation.md`'s "Known gap" (bowstyle-variance correction) remains
deliberately unimplemented per `Specification/humanSpec.md`; a round-selection
dropdown (currently Portsmouth-only, Assumption 1) and a dynamic archer-count
setup form (Assumption 10) would be reasonable v2 additions.

## Feedback 1 - Base Functionality

Scope: implemented every item under `Specification/feedback.md`'s "Feedback 1"
heading (tasks 11-14 below, added to `prd.json` per `Prompts/feedbackPrompt.md`'s
process); explicitly did not touch anything under its "Future Feedback - DO NOT
IMPLEMENT YET" heading (UI redesign, rotations/brackets, overall scoring system,
results printouts, publication).

### Task 11: Pass score validation and integer display (complete)
Added `h2h.models.MAX_SCORE_PER_ARROW = 10` (hard-coded per the feedback) and
`_validate_score`, used by `Match.record_pass` so validation applies regardless
of caller (web or tests). Rejects non-whole numbers and anything outside
`[0, n_pass * 10]`, with a message naming the actual bound (e.g. "Score must be
between 0 and 120 for a 12-arrow pass, got 121."). `h2h/app.py`'s `record_pass`
route catches `ValueError` and re-renders the match page with the message
instead of a 500; a separate non-numeric-input case ("abc") is caught before it
reaches validation and given its own message. `Pass.score_a`/`score_b` are now
`int` (coerced in `_validate_score`), so they render without a trailing ".0" --
no template changes needed once the underlying type was fixed. Tested via
`tests/test_models.py` (validation logic) and `tests/test_app.py` (HTTP-layer
error messages), plus a manual curl check of all four error paths against the
real server.

### Task 12: Per-pass equivalent handicap (complete)
Added `h2h.stats.equivalent_handicap`, which builds a one-off
`archeryutils.rounds.Round` of `n_pass` arrows at the match's target and calls
`archeryutils`'s own `handicap_from_score` rootfinder -- reusing existing,
tested machinery rather than inventing a new estimator. Returns `None` for a
zero score (undefined handicap). New `Pass.handicap_a`/`handicap_b` fields,
computed in `record_pass`, shown as new table columns in `match.html`. Verified
this saturates in a documented, expected way for very low handicaps whose
expected score rounds to the round's maximum (excluded from the round-trip test
with a comment explaining why, not silently ignored). Tests in
`tests/test_stats.py` and `tests/test_models.py`.

### Task 13: Interactive single-graph distribution chart (complete)
Reworked charts from static per-pass PNGs to one interactive graph. Removed
`h2h/charts.py` (matplotlib) and its `/match/<idx>/pass/<n>/chart.png` route
and the `matplotlib` dependency entirely (`uv remove matplotlib`), since the
feedback's requirements -- hover tooltips, smoothed curves, both archers on one
graph, toggleable historical markers -- need real interactivity that a static
image can't provide. Replaced with:
- `h2h/chart_data.py`: pure-Python, Flask-independent builder for a JSON
  payload (both archers' distribution points trimmed to a sensible x-range, a
  shared y-axis ceiling, and every scored pass's raw scores). The x-range is
  centred on both distributions' combined mean +/- 4 standard deviations,
  shifted (not shrunk) to fit `[0, n_pass*10]` so a distribution whose mean
  sits at the very top of the range (e.g. a very low handicap) still gets a
  full-width window rather than being clipped -- caught by a test with two
  handicap-0 archers before fixing the range calculation.
- `h2h/static/match_chart.js`: renders both archers' distributions as one
  Chart.js line chart (`tension: 0.35`, filled, so a discrete PMF still reads
  as a smooth shaded curve without fabricating a different underlying
  distribution), using `interaction: {mode: 'index'}` for the "hover to see
  both archers' values" requirement. Each pass's actual scores are drawn as
  two-point vertical dashed "marker" datasets (a lightweight trick avoiding a
  second charting plugin); a `tooltip.filter` callback hides marker datasets
  from the hover tooltip so it only shows the two PDFs. Only the latest pass's
  markers are shown by default; a checkbox (`#show-previous-passes`) swaps in
  every scored pass's markers on change. Chart.js is loaded from a pinned CDN
  version (`chart.js@4.4.4`, confirmed reachable).
- `match.html`'s advanced-mode block now renders a `<canvas id="match-chart">`
  plus the checkbox, with the chart payload embedded via
  `window.MATCH_CHART_DATA = {{ chart_data|tojson }}`.

**Verification limitation:** no headless-browser tool (chromium-cli,
Playwright, etc.) is available in this Windows environment (checked: not on
`PATH`), so the actual JS rendering, tooltip behaviour, and checkbox
interaction could not be visually confirmed in a real browser. What was
verified: `chart_data.py`'s output via unit tests (`tests/test_chart_data.py`);
the rendered page's HTML/JSON via a live `uv run main.py` server and curl
(correct script ordering, valid embedded JSON, canvas/checkbox present, static
JS served at `/static/match_chart.js`); and manual review of `match_chart.js`
against the documented Chart.js v4 API (`parsing:false` with `{x,y}` points,
linear scale, `interaction.mode: 'index'`, `tooltip.filter`). **The user should
open `/match/<idx>` in advanced mode in an actual browser to confirm the
interactive behaviour before relying on it.**

### Task 14: Subscript typesetting for underscore identifiers (complete)
Replaced user-visible "n_pass" text with `n<sub>pass</sub>` in `setup.html`,
`matches.html`, and `match.html`, and "sigma_r" with `&sigma;<sub>r</sub>` in
the maths explanation. Also reworded the invalid-`n_pass` `ValueError` message
in `h2h/models.py` to avoid the raw identifier entirely ("Arrows per pass must
be one of ..." rather than "n_pass=7 does not..."), since that message is shown
as plain (HTML-escaped) text on the setup page and couldn't otherwise carry a
`<sub>` tag. Verified no user-facing "n_pass" (or "(n_pass)") text remains via
a dedicated test and a template grep.

Final suite after all of Feedback 1: 126 tests passing.

## Feedback 2 kickoff: clarifying questions + checkbox re-verification

`Specification/feedback.md`'s "Feedback 2" section opens with an explicit
instruction to ask before implementing anything unclear. Before touching
`AISpec.md`, asked four clarifying questions (via AskUserQuestion) covering the
biggest architecture-affecting ambiguities: how results should be tracked once
archers rotate opponents (answer: per-pass wins AND aggregated pairwise
results); what a bye archer's pass means (answer: shoot alone, no comparison);
what the indoor/outdoor toggle should actually cover (answer: indoor Compound
must use archeryutils's compound scoring variant, and confirmed the arrow-
diameter difference archeryutils already handles); and whether the "add toggle
to plot all ends" note was the same checkbox already built in Feedback 1 or
something new (the user said they hadn't seen it working, might be missing).

That last point was worth investigating properly rather than re-asserting the
same "couldn't verify, no browser tool" caveat as Feedback 1's task 13 note.
Found Microsoft Edge is actually installed on this machine
(`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`), so drove it
headlessly via an ephemeral Selenium install (`uv run --with selenium --with
webdriver-manager python ...` -- not added to the project's own dependencies).
This confirmed the checkbox genuinely works: unchecked, the chart has 4
datasets (2 curves + latest pass's 2 markers); checked, it grows to 6 (adds the
previous pass's 2 markers); a screenshot showing both states was captured; no
JS console errors occurred (aside from an unrelated favicon 404). Updated
prd.json task 13's note accordingly. Lesson for future verification work in
this environment: check for an installed browser binary before assuming
headless browser testing is impossible.

Also independently verified (given the surprising-looking result of a much
stronger archer "losing" a pass with a much higher raw score) that the
percentile-based decision is working as intended, not a tie-break bug: two
percentiles that both display as "0.0%" (rounding) were confirmed via direct
computation to be genuinely different (6.0e-39 vs 8.8e-15), so the system
correctly picked the less-improbable performance as the winner. This is a
cosmetic display-precision point (very extreme percentiles are indistinguishable
at 1 decimal place), not a defect, and wasn't something Feedback 2 asked to fix,
so left as-is -- noted here in case it's raised again later.

### Task 15: Round-robin rotation scheduler (complete)
Added `h2h/rotation.py` (`Rotation` dataclass, `build_schedule`), independent
of both Flask and the stats engine. Uses the standard "circle method": fix
position 0, pair position i with position (n-1-i), rotate the rest each round
(`arr = [arr[0], arr[-1], *arr[1:-1]]`). Odd `n_archers` gets a `None` bye
placeholder appended before scheduling. `build_schedule` truncates or cycles a
full round-robin to the requested rotation count (Assumption 12/13 in this
file / AISpec.md Assumption 13). Verified full pair-coverage-exactly-once for
even (no byes) and odd (one bye each, byes distributed one per archer) archer
counts from 3-8, no self-pairing/duplicates within a rotation, truncation is a
prefix, cycling repeats from the start, n_archers=2 gives one pair no bye, and
invalid inputs (n_archers<2, negative rotations) raise. Tests in
`tests/test_rotation.py`; all 17 passed first run (hand-derivation of the
circle method traced through by hand for n=3 and n=4 before coding matched the
test results exactly). No issues.

### Task 16: Per-archer target resolution (round mode x bowstyle) (complete)
Added `Bowstyle` and `RoundMode` enums and `resolve_target` to `h2h/models.py`.
Confirmed via a quick archeryutils inspection first (documented in this
session): `portsmouth_compound`/`wa18_compound` have the *same* diameter/
distance/indoor flag as their plain counterparts, only `scoring_system`
differs (`10_zone` vs `10_zone_compound`), so the arrow-diameter difference
(indoor vs outdoor) is already handled automatically by `per_arrow_pmf`
reading `target.indoor` -- no extra work needed for that part of the feedback.
Outdoor mode always resolves to the same fixed target (`wa720_70`'s, per
Assumption 12) regardless of bowstyle. Verified all combinations in the
resolution table match archeryutils's real round objects, and outdoor mode
truly ignores bowstyle. Tests in `tests/test_target_resolution.py`; full
suite still green (150 passed) after this change. No issues; `default_round()`
(used only by the soon-to-be-retired `Match`, task 24) was left alone rather
than refactored now, to avoid touching code this task doesn't need to.

### Task 17: Event data model (complete)
Added `Event`, `PassResult`, `PairwiseResult` to `h2h/models.py`. `Event`
precomputes each archer's own distribution at construction (handicap + task
16's `resolve_target`), validates the schedule's archer indices are in range,
and `record_rotation` validates all of a rotation's scores atomically before
recording anything (mirroring the old `Match.record_pass` pattern) then
derives per-archer `PassResult`s (percentile, equivalent handicap, and
winner/None) plus updates queryable pairwise results. `pairwise_result(a, b)`
returns `None` until that pair has shared a rotation, then aggregates wins
across however many passes they've actually shared -- this generalises the old
`Match.result()` without needing a separate "match" object per pair.
`Archer.bowstyle`'s type was widened from `str | None` to `Bowstyle | None`
(still optional at the dataclass level, since the old `Match` flow never reads
it; Stage 2's form, task 19, is what will actually enforce a valid selection).

Caught and fixed one design mistake while writing `Event.__init__`: an early
draft tried to compute the schedule's max archer index in one overly clever
one-line conditional expression indexing `r.pairs[0]` directly, which was both
hard to read and fragile (would break if a rotation ever had zero pairs);
replaced with a plain loop over every rotation's full participant list before
writing any tests against it.

Verified: each archer's distribution sums to 1 and is precomputed
independently; an out-of-range schedule index is rejected; recording a
rotation computes percentiles from each archer's own distribution; missing or
extra archers in a submitted score set are rejected; a bye archer's pass is
recorded with `won=None` and never appears in any pairwise result; pairwise
results are `None` before a shared rotation and correctly reflect the winner
after one; `all_pairwise_results()` only grows as rotations are actually
scored; `next_rotation_index`/`is_complete` advance correctly; an invalid
score in a batch leaves the whole rotation unrecorded; same handicap +
different bowstyle gives different distributions indoors but identical ones
outdoors (task 16 correctly wired through). Tests in `tests/test_event.py`;
full suite 162 passed. No outstanding issues.

### Task 18: Stage 1 setup UI (event configuration) (complete)
Added `SessionState.start_stage1`/`start_stage2` (validates then builds the
rotation schedule via task 15, only committing state on success -- same
validate-before-commit pattern as the original `start_matches` bug fix from
Feedback 1), and `/event/stage1` (GET+POST) + `stage1.html`. A placeholder
`/event/stage2` route was added purely so Stage 1's redirect has a valid
target; task 19 replaces it properly. n_pass is chosen via the same
range-slider-plus-JS-array pattern as the old flow, but the divisor list is
now recomputed client-side from whatever `total_arrows` currently holds
(vanilla JS `divisors(n)`), rather than a fixed server-provided list.

Verified via the real-browser method established earlier this session
(headless Edge + ephemeral Selenium) rather than assuming the JS was correct,
and this caught a genuine bug: the "snap to nearest valid n_pass" logic read
its own hidden input's live value as the "preferred" n_pass to snap towards,
so retyping a multi-digit `total_arrows` digit-by-digit (e.g. clearing and
typing "40") caused each keystroke's snapped result to feed into the next
keystroke's snap target, drifting away from the archer's actual original
preference (observed: typing "40" after a default of 12 landed on 4, not the
correct nearest-divisor-of-40-to-12 answer of 10). Fixed by tracking the
user's intended n_pass in a separate variable (`preferredNPass`), updated only
when the user moves the slider itself, never by the total_arrows-driven
snapping logic. Re-verified after the fix: typing "40" now correctly lands on
10. This is the second real bug this session's browser verification has
caught (the first was Feedback 1's session-state mutation-before-validation
bug) -- reinforces that this verification step is worth doing, not a
formality.

Tests in `tests/test_event_routes.py` (new file, kept separate from
`tests/test_app.py` since task 24 replaces that file wholesale): GET renders,
valid submission redirects, non-dividing n_pass rejected with a clear message,
changing total_arrows changes which n_pass values are accepted, n_archers<2
rejected, outdoor mode works without a meaningful indoor_round value. Full
suite 176 passed.

### Task 19: Stage 2 setup UI (archer details) (complete)
Added `/event/stage2` (GET renders exactly `session.n_archers` rows; redirects
to Stage 1 if Stage 1 hasn't been completed) and its POST handler, which
validates every row (name/bowstyle/handicap all required, bowstyle must be one
of the three `Bowstyle` values, handicap must parse as a number) before
calling `SessionState.start_stage2` to bind archers to the Stage 1 schedule
and build the `Event`. Bowstyle uses a real `<select>` dropdown (not free
text), matching AISpec.md section 5.2's requirement.

Added placeholder routes for `/event/rotation` (task 20) and
`/event/handicap-calculator` (task 22) purely so Stage 1 -> Stage 2 -> "start
event" redirects, and Stage 2's link to the calculator, have valid targets
before those tasks build them out properly -- same pattern used for Stage 2's
own placeholder in task 18's commit.

Tests in `tests/test_event_routes.py`: exactly n_archers rows rendered,
reaching Stage 2 without Stage 1 redirects back, valid submission creates the
event, missing/invalid bowstyle rejected with a clear error. Full suite 180
passed. No issues.

### Task 20: Rotation scoring UI (complete)
Added `/event/rotation` (GET+POST) + `rotation.html`, replacing the task-19
placeholder. GET reads `event.next_rotation_index()`: if the event is already
complete it redirects to `/event/results` (task 21, itself placeholdered here
the same way stage2/rotation were placeholdered by earlier tasks); otherwise
it shows one score box per pair (grouped under a heading) plus a single box
for the bye archer if there is one. POST reads exactly the current rotation's
participant indices from the form, converts each to float (a friendly
per-archer error, e.g. "Bob's score must be a number.", if that fails) and
hands the whole dict to `Event.record_rotation` in one call, so an invalid
score anywhere is rejected before anything is recorded -- same pattern as
`Event.record_rotation`'s own internal validate-then-commit ordering.

Tests in `tests/test_event_routes.py`: a paired rotation shows exactly the
right score boxes; an odd-archer event's bye rotation shows the bye archer's
single box; submitting valid scores advances to the next rotation; an invalid
score is rejected with a clear message; once the event is complete,
`/event/rotation` redirects onward instead of prompting for a rotation that
doesn't exist. Full suite 185 passed. No issues.

### Task 21: Per-pass and pairwise results display (complete)
Replaced the `/event/results` placeholder with a real view: a pairwise-
results table (one row per pair that has shared >=1 rotation, from
`Event.all_pairwise_results()`) and, below it, a per-rotation breakdown of
every scored pass (grouped by rotation, from `Event.results` filtered by
`rotation_index`). Deliberately no ranking/points-total column anywhere, per
AISpec.md section 5.4's explicit exclusion of a leaderboard.

Caught a self-inflicted false-positive while testing: an early version of
`test_results_page_does_not_show_a_ranked_leaderboard` did a naive substring
search for the word "leaderboard", which failed against the page's own
prose ("a set of head-to-head results, not a ranked leaderboard") -- that
sentence is deliberate, helpful UX clarifying what the view is/isn't, not an
actual leaderboard feature. Fixed the test to check for real leaderboard
markers (a "Rank"/"Points"/"Total" table header) instead of the word itself.

Tests in `tests/test_event_routes.py`: a scored rotation's results appear on
the page; a pairwise result appears once a pair has shared a pass; no
pairwise results are shown before any scoring; no ranking/points table is
rendered. Full suite 189 passed. No outstanding issues.

### Task 22: Static handicap conversion tool (complete)
Replaced the `/event/handicap-calculator` placeholder with a real tool: pick
Portsmouth or WA18, enter a full-round score, get the AGB handicap to 1dp.
Added `h2h.stats.handicap_for_round_score(score, rnd)` -- a thin public
wrapper distinct from `equivalent_handicap` (which builds a synthetic partial
round for a single pass): this one takes a real, complete
`archeryutils.rounds.Round` directly, per AISpec.md section 5.5's explicit
"not a synthetic partial round" requirement. Added to expose the
functionality without reaching into `stats`'s private `_AGB_SCHEME` from
`app.py`. The result is never stored against an archer or wired into the
event -- it's a standalone GET+POST pair with no session-state involvement
beyond rendering the form.

Tests in `tests/test_handicap_calculator.py`: the wrapper matches calling
archeryutils directly on both real rounds; valid Portsmouth/WA18 scores return
the correct handicap; invalid input shows a friendly error, not a 500; the
page is reachable with no event set up at all (independent of setup
progress). Full suite 196 passed. No issues.

### Task 23: Adapt advanced-mode charts to per-pair-with-shared-history (complete)
Added `h2h.chart_data.build_pair_chart_data(event, a, b)` alongside (not
replacing yet -- task 24 removes the old one) `build_match_chart_data`,
sharing the same `_mean_and_std`/`_display_range` trimming logic. Sources
each archer's distribution from `Event.distribution_for` (so different
bowstyles indoors correctly produce different curves) and each shared pass
from `Event.results`, matching up the two `PassResult`s for a given
`rotation_index` (one from each archer's perspective) into a single
`{score_a, score_b}` entry. Added `/event/pair/<a>/<b>` + `pair_chart.html`
(redirects to results if that pair hasn't shared a rotation yet), reusing
`h2h/static/match_chart.js` unchanged -- it was already generic (reads
`window.MATCH_CHART_DATA`, looks for `#match-chart`/`#show-previous-passes`)
so no JS changes were needed, only a new server-side payload source. Linked
from `results.html`'s pairwise table via a "View chart" column, shown only in
advanced mode.

Re-verified the checkbox behaviour in a real browser as this task's own test
criteria required (not just trusting the JS is unchanged so "it must still
work"), and hit a genuine detour: an early verification script used a generic
`"form button"` CSS selector to click the rotation-scoring form's submit
button, which actually matched the *nav's mode-toggle form* instead (the
first `<form><button>` in DOM order, since the nav sits above the page
content in `base.html`) -- so the "score submission" was silently just
toggling mode, the rotation was never recorded, and the results page
correctly (if confusingly) reported "no pairs have shared a rotation yet".
Traced this step-by-step (printing mode state after every click) before
concluding it was the test script's selector specificity at fault, not an
app bug -- fixed by scoping the selector to
`form[action='/event/rotation'] button`. With that fix, re-verified
end-to-end: Stage 1 -> Stage 2 -> two scored rotations -> advanced mode ->
results page's "View chart" link -> pair chart page showing 4 datasets
(2 curves + latest pass's markers) before the checkbox and 6 after, no
console errors. Worth remembering for future verification work in this
codebase: `nav` renders before `{% block content %}`, so any CSS selector
meant for a content-area form/button must be scoped past the nav, not just
"the first form/button on the page".

Tests in `tests/test_pair_chart_data.py` (payload correctness) and
`tests/test_event_routes.py` (route behaviour, link visibility only in
advanced mode). Full suite 204 passed. No outstanding issues.

### Task 24: Retire the old fixed-pair flow and migrate tests (complete)
Removed everything specific to the old single-pair flow, now fully
superseded by tasks 15-23:
- `h2h/models.py`: deleted `Match`, `Pass`, `default_round()`, and the
  fixed-60 constants `TOTAL_ARROWS`/`VALID_N_PASS`/`DEFAULT_N_PASS` (all
  exclusively used by the old flow -- confirmed by grep before deleting, not
  assumed). Kept `_validate_score`/`MAX_SCORE_PER_ARROW` (used by `Event`
  too) and dropped the now-unused `archeryutils.rounds` import.
- `h2h/chart_data.py`: deleted `build_match_chart_data` and the `Match`
  import; `build_pair_chart_data` and its shared `_mean_and_std`/
  `_display_range` helpers remain.
- `h2h/state.py`: deleted `matches`/`unpaired` fields and `start_matches`.
- `h2h/app.py`: deleted the old `/`, `/start`, `/matches`, `/match/<idx>`,
  `/match/<idx>/pass` routes and the `_match_status` helper. `/` now
  redirects to `/event/stage1` (the new flow's natural front door) instead
  of serving the old setup page. `toggle_mode`/`reset` now fall back to/
  redirect to `stage1` instead of the removed `setup` endpoint.
- Deleted `h2h/templates/setup.html`, `matches.html`, `match.html`.
- `h2h/templates/base.html`: nav now links to Stage 1 setup, event results,
  and the handicap calculator (previously: the old setup/matches pages).
- Deleted `tests/test_models.py` (old `Match`/`Pass` tests, superseded by
  `tests/test_event.py`), `tests/test_chart_data.py` (superseded by
  `tests/test_pair_chart_data.py`), and `tests/test_integration.py` (old-flow
  end-to-end test; task 25 adds its rotation-based replacement). Reduced
  `tests/test_app.py` to the two truly generic infra checks (index redirects
  to Stage 1; stats importable without Flask) since everything else it used
  to cover now lives in `tests/test_event_routes.py`.

Verified via grep for every old-flow symbol/endpoint name
(`Match`, `build_match_chart_data`, `default_round`, `VALID_N_PASS`,
`TOTAL_ARROWS`, `NUM_SETUP_ROWS`, and `url_for` calls to the removed
endpoints) across both `.py` and `.html` files: zero hits, confirming no dead
references were left behind. Full suite passed immediately after the
cleanup (166 tests, down from 204 -- the difference is entirely the deleted
old-flow test files, not a loss of coverage of anything still in the
codebase). Also re-ran a full curl-based smoke test of `uv run main.py`
end-to-end (stage1 -> stage2 -> score a rotation -> results shows the
pairwise outcome) to confirm the live app still works after the cleanup, not
just the test suite.

### Task 25: End-to-end integration check for the rotation flow (complete)
Wrote a fresh `tests/test_integration.py` exercising the full HTTP flow for
the scenarios prd.json specified:
- Even `n_archers` (4): runs a full round-robin through the real routes and
  confirms every archer appears in the final results.
- Odd `n_archers` (5): walks all 5 rotations of the full round-robin,
  asserting each rotation's scoring page shows exactly 5 participant boxes
  (2 pairs + 1 bye) and the word "bye" appears, then confirms the results
  page shows a bye-labelled opponent for each of the 5 rotations.
- Indoor mode with mixed bowstyles: confirms directly via `resolve_target`
  that Compound resolves to the `10_zone_compound` system while Recurve
  resolves to `10_zone` for the same round, then exercises the same setup
  through the HTTP flow.
- Outdoor mode: confirms every `Bowstyle` resolves to the identical target
  (system and distance) via `resolve_target`.
- Fresh app/state: a second, independently-constructed client never sees the
  first client's event (the in-memory analogue of a restart, per Assumption 7).

A generic HTML-parsing helper (`run_full_event`) discovers each rotation's
actual participant indices from the rendered scoring page rather than
hard-coding them, so tests stay correct regardless of exactly how the
scheduler orders things. Caught and fixed a bug in that helper while writing
it: the first attempt double-split on `"_"` after already isolating the
`score_<i>` value, which crashed with an `IndexError` for any single-digit
archer index (no second `"_"` left to split on) -- simplified to a single
`split('"')[0]` once the correct substring was already isolated.

Final suite for all of Feedback 2: 171 tests passing. All 25 prd.json tasks
now `"completed": true`.

**Summary of what Feedback 2 delivered, for anyone picking this up later:**
archers now rotate through a round-robin schedule (built at Stage 1, before
names are known) instead of one fixed pair for the whole round; a two-stage
setup separates event-wide config from per-archer details; an indoor/outdoor
round-mode toggle exists, with indoor Compound archers correctly using
`archeryutils`'s indoor-compound scoring variant; results are tracked both
per-pass and as aggregated pairwise outcomes (deliberately no leaderboard);
the interactive distribution chart now works per-pair against the `Event`
model; and a standalone score-to-handicap calculator was added. Explicitly
not built (see AISpec.md Assumption 14 and the "Out of scope" list): the
alternative "sit out + additional rotation" bye mode and its toggle, and
everything under `Specification/feedback.md`'s "Future Feedback" heading
(per-archer scoring method/face/distance, a leaderboard, results print-outs,
UI redesign, and publication/deployment).

## Feedback 3 - Page flow, byes, longbow, compound calculator

Scope: every item under `Specification/feedback.md`'s "Feedback 3" heading
(prd tasks 26-33); nothing under "Future Plans - DO NOT IMPLEMENT YET".
`Specification/AISpec.md` was updated first (sections 1, 3, 4, 5.1-5.6, 6 and
new Assumptions 15-21; Assumption 14 is now superseded), then `prd.json`.

Assumptions made (full text in `Specification/AISpec.md` section 7):
- **15** - the rule for how many extra passes "Shoot byes? = No" needs, which
  the feedback leaves open ("this will change the total number of passes").
  Chosen: run the round-robin for as long as no archer would exceed their
  passes, then add one catch-up pass for archers one pass short (one extra
  already-complete archer joins if their number is odd, because exactly equal
  pass counts are impossible when the archer count and pass count are both
  odd). Flagged here because it is a genuine design choice, not derivable from
  the feedback.
- **16** - the Shoot byes? control only appears for an odd archer count, default Yes.
- **17** - scores can be corrected (re-saved) until the pass is advanced.
- **18** - Longbow scores like Recurve/Barebow.
- **19** - the calculator's compound option is a Yes/No checkbox.
- **20/21** - match pages are addressed by position in the current pass; the event
  completes as soon as the final pass is fully scored.

### Task 26: Add Longbow to the bowstyle dropdown (complete)
Added `Bowstyle.LONGBOW`. Stage 2's dropdown iterates `list(Bowstyle)`, so it
appears in every row with no template change. `resolve_target` needed no code
change either: it only special-cases Compound, so Longbow falls through to the
plain scoring variant indoors and the single fixed target outdoors (AISpec
Assumption 18). Updated the `Bowstyle`/`resolve_target` docstrings, widened the
two existing "plain variant" resolution tests to include Longbow, and added
tests that Longbow resolves identically to Recurve in every round mode, gives
an identical indoor score distribution to a same-handicap Recurve archer, and
appears in all rows of the Stage 2 dropdown (and can start an event). The
existing outdoor test already iterates the whole enum, so it covers Longbow
for free. No issues.

### Task 27: Compound option in the handicap calculator (complete)
The standalone calculator gained a "Shot with a compound bow" checkbox
(default unticked), posted as `compound=yes`. To honour "reuse rather than
duplicate", the indoor-round lookup that `resolve_target` already did inline
(Portsmouth/WA18 x compound/plain -> the real `archeryutils` round) was
extracted into `models.resolve_indoor_round(round_mode, compound)`, and both
`resolve_target` and the calculator route now call it; the calculator's old
inline Portsmouth/WA18 lookup (and its now-unused `load_rounds` import in
`app.py`) were removed. `resolve_indoor_round` raises `ValueError` for an
outdoor mode, since there is no outdoor "indoor round" to return.

Why it matters (and is tested to matter): the same score implies a different
handicap under the compound scoring system (only the inner ring counts 10),
so a test asserts the compound and plain 1dp handicaps for a Portsmouth 500 are
actually different before checking the page shows the compound one. Also
covered: WA 18 compound, no `compound` field -> plain round (existing
behaviour unchanged), a bad score with compound ticked -> friendly error, the
control renders, and `resolve_indoor_round` returns the real archeryutils round
objects. The checkbox state is not remembered after calculating (the existing
round radio isn't either); left as is since it wasn't asked for. No issues.

### Task 28: Scheduler: sitting-out rotations and the no-bye-shot schedule (complete)
`h2h/rotation.py` only. `Rotation` gained `sitting_out: tuple[int, ...] = ()` and
a `matches` property (the pairs, then `(bye, None)` for a solo bye match);
`build_schedule` and the circle-method generator are untouched. New
`build_sit_out_schedule(n_archers, passes_per_archer)` (plus a private
`_catch_up_rotation` helper): an even `n_archers` just returns `build_schedule`.
For an odd count it cycles the round-robin and stops at the largest number of
rotations R0 in which no archer exceeds their passes, i.e. the largest R with
`R - R // n <= P` (that expression is the pass count of the archers with the
fewest byes, who are the ones closest to the limit). Each bye archer sits out.
Everyone then has P or P-1 passes; if anyone has P-1, one catch-up rotation
pairs those archers (greedily, preferring opponents not yet met) and the rest
sit out. If their number is odd, the complete archer who has faced the fewest
of them (ties to lowest index) joins and shoots P+1. No issues hit. 48 odd
(n, P) combinations (n in 3..9, P in 1..12) never broke the "at least P, at most
one P+1" rule. Known cases: (5,4) -> 5 rotations, (5,5) -> 7, (3,5) -> 8,
(3,1) -> 2, (7,5) -> 6. 169 tests added (186 in test_rotation.py; whole suite
353 passing at the time).

### Task 30: Event: per-match score recording and explicit pass advance (complete)
Added the primitives the new page flow needs to `h2h.models.Event`, alongside
the existing `record_rotation` (which task 31 removes along with
`next_rotation_index`): `current_rotation_index` (starts 0), `matches(i)`
(delegates to `Rotation.matches`), `match_results`, `is_match_scored`,
`is_rotation_complete`, `record_match(scores)` and `advance()`.

- `record_match` takes a `{archer: score}` dict that must equal exactly one
  match of the *current* rotation (both archers of a pair, or just the bye
  archer), so there is no rotation-index argument to get wrong, and a
  sitting-out archer or a mix of two matches is a `ValueError`. Scores are
  validated with the existing `_validate_score` before anything is recorded.
- Re-recording a match replaces its results in place (same position in
  `results`) so the display order stays stable and pairwise results, which are
  derived from `results` on demand, automatically reflect the correction. A
  coin-flip tie-break (identical percentile and score) is re-rolled on re-save;
  that needs equal handicaps and equal scores, so it was left alone.
- The per-match result construction that `record_rotation` did inline was
  factored into `_pair_results` / `_solo_result`, now shared by both methods
  rather than copied.
- `advance()` refuses while any match is unscored and on the final rotation.
  `is_complete` is deliberately unchanged here; task 31 redefines it as "final
  rotation fully scored" when the old API goes.
- `Event.__init__`'s archer-index bounds check now goes through
  `Rotation.matches` and also covers `sitting_out`.

Tests (tests/test_event.py, 14 new, 29 total in the file): start state, one pair
scored without the rest, own-distribution percentile/handicap, bye match (no
winner, no pairwise entry), all the not-exactly-one-match rejections, a
sitting-out archer rejected, invalid scores record nothing, in-place
replacement, completeness, advance gating/final-rotation/earlier-pass-frozen,
and Event construction from a sit-out schedule (including the bounds check).
Full suite passes. No issues.

### Task 29: 'Shoot byes?' option at event setup (complete)
Stage 1 now has a "Shoot byes?" Yes/No radio (default Yes) between the archer
count and total arrows, with a short explanation that No adds passes.
`SessionState` gained `shoot_byes` (default True, restored by `reset()`) and
`start_stage1(..., shoot_byes=True)` builds the schedule with
`build_sit_out_schedule` only when `n_archers` is odd *and* `shoot_byes` is
False; every other case calls `build_schedule` exactly as before, so an even
archer count simply ignores the flag (the value is still stored and
re-rendered). The route reads `shoot_byes` as "No" only if the field is exactly
`no`, so an omitted field means Yes.

Visibility: the server renders the control hidden for an even `n_archers` and
visible for an odd one (so it is right on first load and when returning to
Stage 1), and a small inline script re-evaluates it on every `input` event of
the archer-count field (shown only for an odd value >= 3).

Verification: unit/route tests for the state logic and the posted form, plus a
real-browser check in headless Edge (delegated to a subagent). Results: the
control is hidden at the default 4, and live typing gives 5 shown, 6 hidden, 7
shown, 8 hidden, cleared hidden, 1 hidden, 3 shown, and digit-by-digit "1"
hidden then "11" shown; the Yes/No radios toggle exclusively; submitting with No
lands on Stage 2 and returning to Stage 1 shows No still selected; the only
console error was the usual unrelated favicon 404. One cosmetic oddity: typing
3.5 shows the control (`parseInt("3.5")` is 3), but the number field's
`step="1"` blocks submitting a non-integer anyway, so it was left as is.

Tooling note for future work: the subagent's `isolation: "worktree"` checkout
was based on a stale commit (the end of prd task 25), not the current HEAD, so
the agent exported the right commit with `git archive` instead. Don't rely on
the isolated worktree being current; give a browser-verification subagent the
commit hash to export.

### Task 31: Overview page, per-match pages and advance button (complete)
Done as two commits so the suite stayed green throughout. Part 1 swapped the
web flow onto the task-30 API while the old `Event` methods still existed;
part 2 then removed them.

- `/event/rotation` is now a read-only **overview** of the current pass ("Pass k
  of N"): a row per match (pair, or the bye archer's solo match when byes are
  shot) with its status ("Awaiting scores" or the entered scores and winner) and
  an "Enter scores" / "View / edit" link, a "Sitting out this pass" line when
  byes aren't shot, and an "Advance to next pass" button that is `disabled`
  until every match has scores. `POST /event/rotation` no longer exists (405).
- `POST /event/advance` calls `Event.advance()` and, if it refuses (pass
  incomplete, or already the final pass), re-renders the overview with the
  error rather than advancing - so the disabled button is a convenience and the
  rule is enforced server-side.
- `/event/match/<idx>` (new `match.html`): GET shows a score box per archer in
  that match only (one for a bye match), prefilled with any saved scores; POST
  saves through `Event.record_match` and redirects back to the same match page
  (so the result is visible straight away; the overview is one link away).
  Non-numeric input gets a per-archer message; out-of-range/non-integer input
  surfaces the existing `_validate_score` message; the form is refilled with
  what was typed and nothing is recorded. An out-of-range index redirects to
  the overview. Re-saving replaces the earlier scores (Assumption 17), and a
  small note on the page says so.
- The final pass has no advance button; once every match in it is scored the
  overview says the event is complete and links to results (it is not
  redirected away, so the last pass stays editable, Assumption 21).
- Nav gained a "Current pass" link; results.html's "Continue scoring" link now
  uses `current_rotation_index`.
- Removed `Event.record_rotation` and `Event.next_rotation_index`; `is_complete`
  is now "final rotation current and fully scored". Grep confirms no references
  remain in `h2h/` or `tests/`.
- Tests: the old rotation-scoring route tests were replaced with overview /
  match-page / advance tests (including the 405, bye and sit-out variants,
  parametrised invalid scores, re-save, advance gating at both ends, and the
  next pass's pairings appearing). `tests/helpers.py` (new) holds HTTP helpers
  that discover each pass's matches from the rendered pages
  (`score_current_pass`, `play_whole_event`, ...) plus a model-level
  `record_whole_rotation`; the old integration and event/chart tests were
  migrated onto them. Suite: 393 passed.

Process notes: two of my own mistakes surfaced in review rather than in the app
- a blanket search-and-replace in the test migration also rewrote the one
deliberate POST to the removed endpoint (caught by that very test failing), and
my page-peek script posted the wrong archer indices (the app correctly rejected
them). Neither affected shipped code. The match page currently shows only this
pass's result; history and the chart arrive in task 32.

### Task 32: Per-match results and advanced-mode charts on the match pages (complete)
Each match page now shows, below its score form, a "Results so far" table for
the pair: every pass the two archers have shared (a `Pass` column, plus score,
percentile, equivalent handicap, opponent and winner), including the current
one once saved. This uses a new `Event.pair_results(a, b)` (results where the
two are each other's opponent, ordered by pass, so a schedule that repeats a
pair lists every meeting). A bye match shows only its own pass result.

In advanced mode the page also embeds the pair's interactive distribution chart
and the maths explanation. The chart is built by the existing
`build_pair_chart_data`, which already worked for a pair with no scored pass
(empty `passes` list), so a match page charts the two distributions before the
first score is entered and gains markers once it is saved. A bye match has no
chart (nothing to compare) and says so in advanced mode; basic mode renders
none of the chart, payload or maths on any match page.

Markup de-duplication, per the task: the chart + maths block moved from
`pair_chart.html` into the `_pair_chart.html` partial (used by the match page
and the pair-history page), and the per-pass results table moved from
`results.html` into `_results_table.html` (used by the results page and the
match page, with an optional `show_pass` column). A test reads the template
sources and asserts each shared block's marker text lives in exactly one file.
Two docstrings that had gone stale (the `Event` schedule parameter, and
`build_pair_chart_data` claiming a pair must already have shared a rotation)
were corrected.

Verification: route tests (results after scoring, repeated pair lists every
pass, bye page in both modes, advanced chart present before scoring and with
the pass in the payload afterwards, basic mode has none, results/pair pages
unchanged). Real browser (headless Edge, a subagent, against the exact commit
exported with `git archive`): two archers meeting in two passes in advanced
mode. Chart datasets were 2 before scoring (Alice, Bob), 4 after saving
(`+ Alice pass 1: 100`, `+ Bob pass 1: 60`), 4 on the next pass after saving
(latest pass only), 6 with "Show previous passes' scores too" ticked and 4
again unticked; the results table listed both passes; the overview disabled
Advance until scored, then showed "Pass 2 of 2" with no Advance button on the
final pass and an "event is complete" link to results. A 3-archer event
confirmed the pair page has no chart in basic mode, the bye page has none in
either mode, and the bye result shows opponent "bye". The only console error
on any page was the favicon 404 (plus benign Edge tracking-prevention warnings
about the CDN).

**Pre-existing limitation noticed, not changed (out of scope):** the chart's
x-axis is trimmed to about the two distributions' mean +/- 4 standard
deviations (Feedback 1: "sensible axis limits") and the pass-score markers are
drawn at the raw score, so a score far outside that window (the verification
used deliberately unrealistic 60-vs-100 scores at handicaps 45/15, which is
~0.0% percentile) has its marker clipped off the chart even though it is in the
dataset list and legend. With realistic scores (e.g. 118 and 105) both markers
show. A simple fix, if wanted, is to widen the axis to include any scored
values; raised for the user rather than changed here.

### Task 33: End-to-end integration check, browser walkthrough and docs (complete)
`tests/test_integration.py` gained scenarios for the new flow, all driving the
real routes through the overview / match pages / advance via `tests/helpers.py`
(which discovers each pass's matches from the rendered pages):
- Even archers (4, three passes): every one of the 6 pairs has a pairwise result.
- Odd archers, byes shot (5): `total_arrows // n_pass` passes, exactly one solo
  result per pass, always with no winner, and every archer shoots every pass.
- Odd archers, byes **not** shot: 5 archers needing 5 passes -> 7 passes (6
  round-robin + 1 catch-up); on every pass the sitting-out archers are listed
  and are never offered a score box, nobody shoots alone, and the final counts
  are [5,5,5,5,6]; 5 archers needing 4 passes -> exactly 5 passes, everyone
  exactly 4 (no catch-up needed).
- Indoor with Recurve/Compound/Barebow/Longbow archers of equal handicap: scoring
  systems are plain/compound/plain/plain, and in one pass the three plain
  archers have identical percentiles while the Compound archer's differs.
- Outdoor with all four bowstyles: one shared non-indoor target.
- Advance refused at every pass of a full event until the whole pass is scored
  (including with one of two matches done), and refused after the final pass.
- Fresh `SessionState` sees no prior event (unchanged).
README.md now has a "Using the app" section and an updated repo structure.

Real-browser walkthrough (headless Edge via Selenium, a subagent, against the
exact commit exported with `git archive`): Stage 1 with live typing of the
archer count (control appears at 5, "No" selected), Stage 2 (all four bowstyles
offered in every row), advanced mode, then all **7 passes** by hand - on every
pass the heading, "Sitting out" line, no score inputs on the overview, Advance
disabled until the pass is fully scored (and disabled mid-pass), a match page
with "Results so far" and a chart of 4 datasets after saving, and no Advance
button on pass 7 with an "event is complete" link. Results page: 7 rotation
sections, rows per archer [5,5,5,5,6], no rank/points/total column, 10 "View
chart" links, and the first opens a working pair-history chart. The calculator
gave 54.5 for a Portsmouth 500 and 52.8 with the compound box ticked. Console:
only the favicon 404 (plus benign Edge tracking-prevention warnings about the
CDN). The pass-by-pass table from the run: sitting out Ann, Dan, Ben, Eve, Cat,
Ann, then Cat/Dan/Eve with a single Ann-Ben catch-up match.

Things worth knowing, none changed here:
- With byes not shot and more passes than a round-robin needs, earlier pairings
  repeat (pass 6 above is pass 1 again, and the catch-up pass paired two
  archers who had already met - unavoidable there since the short archer had met
  everyone). This follows the existing "cycle the schedule" rule (Assumption 13).
- The clipped-marker limitation noted under task 32 applies to unrealistic
  scores only.
- Percentiles at extreme scores display as 0.0% (noted in Feedback 2 too); the
  winner is still decided on the unrounded values.

## Feedback 3 summary (for anyone picking this up)
All of `Specification/feedback.md` "Feedback 3" is implemented (prd tasks 26-33,
all `completed`): the handicap calculator asks whether the bow is compound and
uses the matching `archeryutils` compound round; Longbow is in the bowstyle
dropdown (scored like Recurve/Barebow); scoring is no longer one page for the
whole pass - an overview of the current pass links to one page per match (score
entry, the pair's results so far, and in advanced mode their chart) and an
"Advance to next pass" button, enabled only once every match is scored, moves
the event on and updates the pairings; and an odd archer count now has a "Shoot
byes?" option (Yes: the bye archer shoots alone; No: they sit out and extra
passes are added so everyone still shoots every arrow). The one real design
decision was how many extra passes "No" needs - Assumption 15 in
`Specification/AISpec.md`; the rule lives in `h2h/rotation.py`'s
`build_sit_out_schedule` if a different one is wanted. Not touched: everything
under "Future Plans - DO NOT IMPLEMENT YET". Final suite: 410 tests passing.


## Feedback 4 - Stage 3 pairings, target setup, graph view, summary table

Scope: every item under `Specification/feedback.md`'s "Feedback 4" heading
(prd tasks 34-44); nothing under "Future Plans - DO NOT IMPLEMENT YET" other
than what Feedback 4 itself promoted out of it (the simple/advanced setup
toggle, redrawing pairings, the reset confirmation, the graph view rename and
the handicap range check). `Specification/AISpec.md` was updated first
(sections 1-6, new 5.2b and 5.8, and Assumptions 22-30; Assumptions 1 and 12 are
superseded again), then `prd.json`.

Assumptions made (full text in `Specification/AISpec.md` section 7):
- **22** - indoor vs outdoor is inferred from the distance: indoor iff <= 25 m.
  I surveyed every round in `archeryutils` as asked ("check this"): nothing
  beyond 30 m is flagged indoor (confirming the expectation), the indoor rounds
  sit at 18 m, 25 m, 20 yd and 25 yd plus one 30 m round (the 80 cm Stafford),
  and every other 30 m round is outdoor - so 30 m is genuinely ambiguous and a
  pure distance rule cannot be perfect there. Chosen: 30 m / 30 yd and up are
  outdoor.
- **23** - the compound reduced 10 applies only when the distance is indoor
  (Feedback 2's wording was "if indoor", and `archeryutils` uses
  `10_zone_compound` only for indoor rounds). Feedback 4's "still have the
  reduced size 10" could be read as "at every distance"; flagged for the user.
- **24** - the standard option lists (8 metric + 8 imperial distances, faces 40,
  60, 80, 122 cm); every combination was checked to work at handicaps 0-150.
- **25** - Stage 3's assignment is a random permutation of archers over schedule
  positions, drawn when Stage 2 is submitted and redrawn on request.
- **26** - graph view is one session-wide setting whose toggle appears only on
  match pages; the results page's "View chart" links still follow it.
- **27-30** - reset confirmation page (POST to reset), the 0-150 handicap range,
  "-" in unscored overview cells, and Advanced setup being rejected server-side.

### Task 34: Rename advanced mode to graph view; toggle only on score-input pages (complete)
`SessionState.mode` ("basic"/"advanced") became a boolean `graph_view` (default
off) with `toggle_graph_view()`; the route is now `POST /graph-view` (the old
`/mode` is gone - a test asserts 404). The context processor injects
`graph_view` instead of `mode`; the chart/explanation condition on the match
page, the chart condition in `app.py`, and the results page's "View chart" links
all read it, so behaviour is unchanged apart from the name. The toggle form moved
out of `base.html`'s nav into `match.html` (the only score-input page), reading
"Graph view: off (turn on)" / "Graph view: on (turn off)" and returning to the
page it was pressed on. Tests: the existing advanced-mode tests were renamed and
repointed, and new ones assert the toggle form is on match pages and on none of
the overview, results, Stage 1, Stage 2, calculator or pair-history pages, that
no template or rendered page says "advanced mode", "basic mode" or "Mode:", and
that toggling keeps scores and the current pass. Suite: 418 passed. The README
still describes the old nav toggle; it is rewritten with the rest of the docs in
task 44.

### Task 35: Show each archer's handicap on the match pages (complete)
The match page's heading and each score-box label now carry the archer's
handicap: "Alice (handicap 15) vs Bob (handicap 22.5)", and for a bye match
"Alice (handicap 15) - bye, no opponent". A small Jinja macro (`named`) builds
the "name (handicap N)" text once, and the number uses `%g` so a whole-number
handicap shows without ".0" (15.0 -> 15) while decimals stay in full (22.5,
7.25). Tests cover before and after scoring, the formatting, that each handicap
sits against its own archer (deliberately very different values, 5 and 120), and
the bye match. Only the match page changed; the overview and results tables are
untouched (the overview table is reworked in task 37).

### Task 36: Simplify the 'How the winner is decided' text (complete)
The explanation in the shared `_pair_chart.html` partial (shown with the chart on
match pages and the pair-history page) went from about 950 characters of
statistical prose (aiming-error standard deviation, convolution, a bowstyle
note, a reference to `humanSpec.md`) to 420 characters in two short paragraphs:
a handicap sets how well an archer is expected to shoot, the curves are the
scores each is expected to shoot and the dashed vertical lines the scores
actually shot; a percentile is the chance of scoring that much or less, and
whoever has the higher percentile did better for their handicap and wins the
pass. Tests extract the rendered block and assert it is under 650 characters,
contains none of the old jargon (convol, standard deviation, sigma, variance,
humanspec, indoor-compound, x-ring, n_pass), still states the percentile, the
higher-percentile-wins rule and the vertical lines, appears only with graph view
on (both pages), and that its wording lives in exactly one template. The
Compound scoring note was dropped from this text on purpose ("simplify"); that
rule is still stated on Stage 2.

### Task 37: Overview table: Match | Score | Percentiles | Winner | Actions (complete)
The per-pass table on `/event/rotation` now has five headed columns. Match is
unchanged ("A vs B", or "A (bye - no opponent, shoots alone)"). Score is "A - B"
in the same order as the opponents; Percentiles is "x.x% - y.y%" in that order
(each archer's percentile in their own distribution); Winner is the winner's
name; Actions is the link into the match page ("Enter scores" until scored, then
"View / edit"). Unscored matches show "-" in Score, Percentiles and Winner, and a
bye match shows its single score and percentile with "-" as Winner (no opponent).
The old "Awaiting scores" / "A 100 - 60 B (B wins)" status text is gone. Pure
template change - the route's per-match view data already carried the results.

Tests use a new `overview_table()` helper (in `tests/helpers.py`) that parses the
rendered table into headings and rows of plain text, so assertions are on whole
cells rather than substrings. Besides the headings, unscored row, scored row
(checked against the Event's own recorded scores, percentiles and winner) and bye
row, one test guards orientation: pass 2 of a 4-archer round-robin contains a pair
listed higher-index first, and its Score and Percentiles cells are checked to keep
that order (a swapped orientation would be caught); another re-saves a match with
the result reversed and checks the Winner cell follows. The existing tests that
matched the old status text were rewritten against cells. Suite: 432 passed.

### Task 38: Confirmation before resetting (complete)
`GET /reset` used to wipe the session immediately, so one stray click on the nav
link lost the whole event. It now renders a confirmation page (`reset.html`) that
says it clears the setup, every archer and every score and cannot be undone, with
a "Reset everything" button (a form POST to `/reset`) and a Cancel link that goes
back to the current pass if an event is running, otherwise to Stage 1. The reset
itself moved to `POST /reset` (`reset_confirmed`), which clears the state and
redirects to Stage 1. GET is now free of side effects, which also means link
prefetching or a browser reload can no longer reset the event. It is a separate
page rather than a JavaScript `confirm()` pop-up so it works without scripting
and is testable (Assumption 27). The nav link is unchanged. Tests: GET leaves the
event, results, archers and schedule untouched; POST resets everything (including
graph view and the byes option) and redirects to Stage 1; the cancel link target
for both cases; the nav link; and that opening the page and navigating away loses
no scores. Suite: 437 passed. Not changed (not asked): resubmitting Stage 1 or 2
still replaces an event in progress without a prompt.

### Task 39: Validate starting handicaps are in 0-150 (complete)
Stage 2 now rejects a handicap outside 0 to 150 inclusive with
"Row N: handicap must be between 0 and 150, got X.", storing nothing (the handler
validates every row before touching state, as before). The check is written as
`not MIN_HANDICAP <= handicap <= MAX_HANDICAP`, so `nan` is rejected too (every
comparison with nan is False), as are `inf`/`-inf`. The bounds are the new
`MIN_HANDICAP` / `MAX_HANDICAP` constants in `h2h.models`, imported by the route
and passed to the template for the inputs' `min`/`max` attributes, so the numbers
are defined once (a test asserts no literal "150" in `app.py` or `stage2.html`).
The existing "must be a number" and "required" messages are unchanged. Decimals
and the boundary values 0, 0.0, 150 and 149.9 are accepted.

One small addition beyond the letter of the request, in the same handler: Stage 2
used to re-render **blank** after any error, so a rejected handicap would have
wiped every typed row (up to a dozen archers). It now refills the names,
bowstyles and handicaps that were submitted (`stage2(error, values=request.form)`),
so only the offending value needs fixing. A test checks the refill. Along the way
the refill template briefly added a stray space inside the `<option>` tags, which
the existing Longbow-dropdown test caught; fixed in the template. Suite: 453 passed.

### Task 41: Target setup model: shared distance and face replace the round mode (complete)
`models.RoundMode` (indoor Portsmouth / indoor WA 18 / outdoor) and the fixed
WA720 70 m outdoor target are gone, replaced by a frozen `TargetSetup(distance,
unit, face_cm)` carrying the shared distance (metres or yards) and face size.
Derived properties: `distance_m` (yards x 0.9144), `indoor` (**distance <= 25 m**,
Assumption 22), and the form-value/label forms ("20yd" / "20 yd"). The standard
options live beside it (`STANDARD_DISTANCES_M/_YD`, `STANDARD_FACE_SIZES_CM`,
`distance_option_groups()` for the Metric/Imperial dropdown groups) with the
default `DEFAULT_TARGET_SETUP` = 20 yd / 60 cm (Portsmouth), and
`TargetSetup.parse(distance_key, face)` validates form values against them.

`resolve_target(setup, bowstyle)` now builds an `archeryutils` `Target` directly
instead of picking a ready-made round: the chosen diameter and distance, the
inferred `indoor` flag (so the existing `per_arrow_pmf` picks the 9.3 mm indoor or
5.5 mm outdoor arrow with no change to the stats engine), and the scoring system
`10_zone_compound` only for Compound at an indoor distance, `10_zone` otherwise
(Assumption 23). `Event` takes a `TargetSetup` where it took a `RoundMode`
(`event.target_setup`), and `SessionState` stores `target_setup` (reset restores
the default). The calculator keeps its Portsmouth/WA 18 choice through a tiny
`IndoorRound` enum feeding `resolve_indoor_round`; its behaviour is unchanged.

Why this is safe: before writing it I built every combination of the offered
distances x faces x (Recurve, Compound) as a `Target`, ran it through
`per_arrow_pmf`, the 12-arrow convolution and `equivalent_handicap` at handicaps
0, 40, 100 and 150 - 512 combinations, zero failures (now a test) - and confirmed
a hand-built 20 yd/60 cm Target is *equal* to archeryutils's own Portsmouth target
(and the compound, WA 18, WA 18 compound and WA720 70 m ones), so the new path
reproduces the old targets exactly (also tests).

Temporary bridge: the Stage 1 form is not rebuilt until task 42, so `app.py` maps
the old Indoor/Outdoor + Portsmouth/WA 18 fields onto a `TargetSetup`
(Portsmouth -> 20 yd/60 cm, WA 18 -> 18 m/40 cm, outdoor -> 70 m/122 cm) and back,
in two clearly marked helpers that task 42 deletes. The prd criterion about grep
was narrowed accordingly (no `RoundMode`; the lowercase form-field name survives
only in the bridge). Tests: `test_target_resolution.py` was rewritten (indoor
inference incl. the 25 m/30 m boundary and yards, unit conversion, option lists,
parse validation, resolution rules, equality with archeryutils's rounds, the
512-combination sweep); `RoundMode` uses in the event, state, chart-data and
integration tests were migrated to shared setups in `tests/helpers.py`, and new
tests cover the stored/default/reset setup and an Event using a non-default one
(including that Compound and Recurve share a distribution outdoors but not
indoors). Suite: 505 passed.

### Task 42: Stage 1: simple/advanced setup toggle with distance and face-size dropdowns (complete)
Stage 1's Indoor/Outdoor and Portsmouth/WA 18 radios are replaced by a "Setup
mode" toggle (Simple default, Advanced). Simple shows two dropdowns: Distance
(optgroups Metric and Imperial, the 16 standard options, 20 yd preselected) and
Face size (40/60/80/122 cm, 60 cm preselected), plus a one-paragraph note that
distances up to 25 m / 25 yd count as indoor and what that changes. The route
validates both against the standard lists via `TargetSetup.parse` (a forged value
gets "not one of the standard distances/face sizes" and stores nothing) and the
chosen values are re-selected when Stage 1 is revisited. Advanced shows a "TBA"
message, hides the dropdowns and disables the submit button; a forced POST is
refused server-side with the same message and, because that check now runs
before the numbers are parsed, never reports a different error. The temporary
bridge from task 41 is deleted. Stage 2's intro now says what everyone shoots
and whether it counts as indoor (with the reduced-10 note only when indoor),
replacing the old "round mode" wording.

Verified in a real browser (headless Edge via Selenium, a subagent, against the
exact commit exported with `git archive`): fresh page has Simple selected,
dropdowns shown, TBA hidden, submit enabled, and the option lists are exactly the
standard ones in the right groups; clicking Advanced hides the dropdowns, shows
the TBA text and disables submit (clicking it or pressing Enter in a field made no
request); back to Simple restores everything; choosing 50 m / 80 cm reaches Stage
2 whose intro says outdoor; returning to Stage 1 remembers 50 m / 80 cm; 20 yd /
60 cm gives an intro saying indoor with the inner-ring note; the Shoot byes control
and the arrows-per-pass slider still work (total 40 -> label 10); only the usual
favicon 404 in the console. The check found one cosmetic bug I had missed - the
intro read "at a 80 cm face" (and "a 122 cm" is wrong too) - fixed by rewording
to "with a face size of 80 cm", which is correct for every size.

Tests: 15 new route tests (toggle and defaults, the exact distance/face option
lists and groups, old radios gone, stored and remembered setup, parametrised bad
distance/face values, Advanced refused with state untouched and the page
re-rendered with Advanced selected and submit disabled, refusal precedence, TBA
text present but hidden under Simple, the Stage 2 intro for an indoor and an
outdoor setup, and a scan that no `round_mode`/`RoundMode`/bridge names remain
in `h2h/`). The shared test form helpers were switched to the new fields.
Suite: 520 passed.

### Task 43: Stage 3: random pairing assignment with redraw (complete)
Setup now has three stages. Submitting Stage 2 no longer starts the event: it
stores the archers (`SessionState.pending_archers`, entry order) and draws a
random assignment of archers to the Stage 1 schedule's positions (`assignment[
position]` = index into `pending_archers`), then redirects to `/event/stage3`.
Stage 3 lists **every pass** (Pass | Matches | Sitting out): each pairing by name,
the bye archer as "(bye - shoots alone)" when byes are shot, and the sitting-out
names when they are not. **Redraw pairings** (`POST /event/stage3/redraw`) draws
again and returns to Stage 3; **Confirm pairings and start event** (`POST
/event/stage3`) builds the `Event` from `assigned_archers()` (so `event.archers[
position]` is the assigned archer and the rest of the app is unchanged) and goes
to the overview. Reaching Stage 3 early redirects to Stage 1/2; once the event has
started the page and both buttons redirect to the overview and change nothing.
The schedule built at Stage 1 is reused untouched - only who fills each position
changes (Assumption 25).

Design points worth knowing:
- The random source is the injectable `SessionState.rng` (default
  `random.Random()`, excluded from equality/repr). Tests use `NoShuffle`
  (`tests/helpers.py`), whose shuffle does nothing, for a deterministic
  entry-order draw, and seeded `random.Random`s for the redraw tests.
- A redraw **prefers pairings that actually differ**. With 4 archers a fresh
  permutation reproduces the displayed pairings 1 time in 6 (4 permutations
  per pairing schedule), so a plain reshuffle would sometimes make the button
  look broken. `redraw_pairings` compares a hashable signature of who meets
  whom (and who byes/sits out) per pass and retries up to 50 times; with only 2
  archers there is nothing different to find and it keeps the last draw. (A
  smoke test of the real unseeded app: 6 redraws with 6 archers gave 6 distinct
  pairing sets.)

**A flaky-test lesson from this task:** after the migration the suite passed once
and then failed one test on the next run. Cause: `make_client_and_state` still built
a plain `SessionState()`, so its Stage 3 draw really was random and tests that use
archer positions (e.g. "archer 0 scores 120 and wins") passed or failed depending
on whether the two archers had been swapped. Fixed by building every
position-dependent test client from `make_state()`; the suite then ran green 8
times in a row. Any future test that refers to archers by index must use the
identity-draw state.

Tests: state tests (draw is always a permutation, injectable/seeded/identity
sources, default source really random, redraw always changes the pairings for 4
archers over 25 draws and is safe for 2, schedule structure untouched, early
calls raise, re-entering Stage 2 discards the draw and event, and the existing
Stage 2/event tests migrated to the two-step flow); route tests (Stage 2 ->
Stage 3 with no event, a rejected Stage 2 draws nothing, every pass shown with
pairings by name and a full 6-pair round-robin for 4 archers, bye and sit-out
displays, stable on reload, redraw changes the pairings, confirm starts the event
in the shown order with the overview matching Stage 3's first pass, early-access
redirects, and a started event being immune). Test helpers now run Stage 3's confirm
after Stage 2. Suite: 543 passed.

### Task 40: Fix hover tooltip over previous-pass vertical lines (complete)
Delegated to a subagent, which reproduced the bug in a real browser (headless
Edge via Selenium, ActionChains, against an exported copy of the committed
code) before changing anything, diagnosed it from the Chart.js 4.4.4 source and
in the browser, fixed it in `h2h/static/match_chart.js` only, and re-verified.
I reviewed the diff and the final file before accepting it.

**Reproduction** (Alice Recurve 15 vs Bob Compound 45, 24 arrows, 12 per pass,
x-range 92-120, pass 1 = 118/108, pass 2 = 115/100): whenever the pointer is
within half a score unit (about 16 px at 32 px per score) of *any drawn marker
line* the tooltip is wrong - its title reads "92" and its data points are the
curves' leftmost points (Alice 0.0, Bob 1e-05) instead of the score under the
pointer. Every position in that window failed (on the line, +/-1-3 px, +/-0.4
score, top and bottom of the line); +/-0.6 score and beyond were correct. It
was not specific to *previous* passes, as the feedback put it: the latest
pass's markers failed identically (unticked: 30 of 155 positions failed;
ticked: 60 of 185 - 30 for each pass), but with the checkbox unticked a previous
pass's line is not drawn, so the bug was only visible there once the box was
ticked, which is presumably why it was noticed as a previous-pass problem. A
fresh pair with no markers had 0 of 125 failures.

**Root cause** (my hypothesis, refined): Chart.js "index" interaction mode
measures the x-distance to every visible dataset's points *including the
2-point marker datasets*, keeps `items[0]`, then returns every dataset's element
at that item's data **index**. A marker's integer x lands exactly on a curve
point's x, so within half a score of the line the marker and the nearest curve
point are exactly equidistant and ties are all kept; markers have `order: 1` and
curves `order: 2`, so the marker is evaluated first and `items[0]` is the marker's
point at data index 0; index mode then returns every dataset's index-0 element.
`tooltip.filter` only removed the marker rows afterwards. Confirmed by setting the
markers' `order` to 3 at runtime, which made the hover correct. So it is a tie
broken by dataset order, not the marker being nearer.

**Fix:** a custom interaction mode, `Chart.Interaction.modes.nearestCurveX`, that
for each visible non-marker dataset returns the element whose x is nearest the
pointer (so markers can never be an active element, and never influence which
score is chosen); `interaction.mode` is now `"nearestCurveX"`. The now-redundant
`tooltip.filter` was removed. Dataset structure, legend labels, the checkbox
code and dataset counts are untouched, and a comment explains why the built-in
mode cannot be used.

**Verification** (real browser, exported HEAD with the fixed JS): for every
position, the tooltip has exactly two data points (the two curves, no markers)
whose `raw.x` is the curve x nearest the pointer and `raw.y` equals the
distribution value there, and the active elements are exactly those two points.
Default scenario: 155 positions unticked, 185 ticked, 155 unticked again, and 125
on a fresh pair with no passes - 620 positions, 0 failures (a 7.3 px grid plus
+/-3 px, +/-0.4, +/-0.6 and +/-1 score around each marker line and the top and
bottom of each line). A wider variant (Alice hc 40 / Bob hc 60, range 72-120,
other scores) gave 616 more positions (154+184+154+124), 0 failures. Dataset counts and labels
unchanged (4 unticked, 6 ticked for two passes, 2 with no passes, back to 4 when
unticked); hovering 1 px inside the left and right plot edges gives a fully
visible tooltip in all three states; the console has only the favicon 404 and
benign Edge tracking-prevention warnings about the CDN. Screenshots of the broken
and fixed hover are in the scratchpad (`hover_work/shots/`). No Python changes,
so the Python suite is unaffected.

### Task 44: End-to-end integration check, browser walkthrough and docs (complete)
`tests/test_integration.py` gained seven scenarios over the real routes: a 50 m /
80 cm event (every archer gets that distance and face, outdoors, Compound scores
plain `10_zone`, so Recurve and Compound share a distribution); an 18 m / 40 cm
event (Compound `10_zone_compound`, the others `10_zone`, distributions differ);
the imperial conversion and classification (30 yd outdoor, 25 yd indoor); the
whole setup flow (Stage 2 refuses 150.1 and stores nothing, then accepts; a
seeded Stage 3 redraw changes the pairings; confirming starts the event with
exactly the pairings shown and the assigned order); the overview table's Score,
Percentiles and Winner for every match of a full event checked against the
Event's own results; the graph view toggle living only on match pages and
switching the chart and explanation without losing scores; and reset (GET asks,
loses nothing; POST clears; Stage 3 then redirects to Stage 1). README.md was
rewritten for the three-stage setup, the setup modes, graph view and the reset
confirmation. Suite: 550 passed.

Real-browser walkthrough (headless Edge via Selenium, a subagent, against the
exact final commit exported with `git archive`) - all eight steps passed:
- **Stage 1:** Advanced shows the TBA text, hides the dropdowns and disables
  submit; Simple restores them; 50 m / 80 cm / 36 arrows with the slider on 12.
- **Stage 2:** the intro says "50 m with a face size of 80 cm, which counts as
  outdoor" with no inner-ring note; a handicap of 160 stays on Stage 2 with "Row
  4: handicap must be between 0 and 150, got 160." and every typed row refilled
  (inputs also carry min=0 max=150); correcting it moves on.
- **Stage 3:** a Pass | Matches | Sitting out table with 3 rows of two pairings;
  three redraws each differed from the draw before; the overview's pairings equal
  the last Stage 3 table's first row.
- **Overview and match pages:** the five exact headings, "-" cells and a disabled
  Advance before scoring, no graph toggle or "Mode" button anywhere on it; match
  heading and labels show handicaps ("Ben (handicap 30) vs Dan (handicap 50)");
  the toggle button reads "Graph view: off/on", the chart has 2 datasets then 4
  after saving, and the explanation is 420 characters with none of the old
  jargon; the row then reads "95 - 88", "18.6% - 98.1%", winner "Dan", "View /
  edit"; Advance enabled only after both matches were scored.
- **Reset:** the nav link opens "Reset everything?" and loses nothing (results
  and "Pass 2 of 3" intact); confirming lands on Stage 1 with no event.
- **Hover:** a 2-archer, 2-pass event with previous passes ticked (6 datasets):
  24 pointer positions on and 2 px either side of all four marker lines, at two
  heights, each gave exactly the two curve data points at the right score and
  probability, titled with the marker score and never the minimum. A negative
  control (forcing Chart.js's built-in `index` mode back on in the live page)
  returned 6 data points including marker datasets and the leftmost score, so the
  probe does detect the old bug.
- Console: only the favicon 404 (plus benign tracking-prevention warnings about
  the CDN); no server errors. (Chromium refuses port 5060 as unsafe; that was the
  test harness's port choice, not an app issue - the app's default port is fine.)
  The agent also noted that consecutive redraws can keep an individual pass the
  same: with 4 archers there are only 3 possible matchings per pass and 6 distinct
  schedules in all, so partial overlap is inherent; a redraw guarantees the whole
  set of pairings changes, not every pass.

## Feedback 4 summary (for anyone picking this up)
All of `Specification/feedback.md` "Feedback 4" is implemented (prd tasks 34-44,
all `completed`): archers' handicaps show on match pages; setup has a third stage
that draws the pairings at random with a Redraw button; Reset asks for
confirmation; the old advanced mode is "graph view", toggled only from match
pages; the chart hover bug is fixed; Stage 1 has a Simple/Advanced setup toggle
(Simple: distance and face-size dropdowns with indoor/outdoor inferred from the
distance; Advanced: TBA); starting handicaps must be 0-150; the "how the winner
is decided" text is short and plain; and the overview table is Match | Score |
Percentiles | Winner | Actions. Decisions worth a second look, all recorded in
`Specification/AISpec.md` section 7: **22** indoor iff distance <= 25 m (the
`archeryutils` survey found nothing beyond 30 m indoor; 30 m itself is ambiguous
because of the Stafford); **23** Compound's reduced 10 only when indoor (change
`resolve_target` if it should apply at every distance); **26** the results page's
"View chart" links still follow graph view. Small additions beyond the letter of
the feedback: the Stage 2 form refills after an error, and a redraw prefers
pairings that actually differ. Not touched: everything under "Future Plans - DO NOT
IMPLEMENT YET" apart from what Feedback 4 promoted out of it. Final suite: 550
tests passing.


## Feedback 5 - Graph markers, tie-break, advanced setup, outputs, calculator

Scope: every item under `Specification/feedback.md`'s "Feedback 5" heading
(prd tasks 45-56). Items that were under "Future Plans" before and are now
promoted into Feedback 5 (advanced setup, the leaderboard/per-archer results/
exports) are built; what is still under "Future Plans - DO NOT IMPLEMENT YET"
(the handicap moving average, nicer UI/maths explainer/user guide/publication)
is not touched. `Specification/AISpec.md` was updated first (sections 1-6, new
5.4a, and Assumptions 31-40; Assumptions 6, 10 and 30 are superseded), then
`prd.json`.

Assumptions made (full text in `Specification/AISpec.md` section 7):
- **31** - chart markers: every score each of the two archers has shot, against
  any opponent (the old chart used only passes the pair had shared); the
  default shows only the current pass's scores; labels are "P<n>" on the chart.
- **32** - the handicap is removed from the match page heading only; it stays
  beside the score boxes (graph view is off by default, so the legend alone
  would leave the page with no handicaps, against Feedback 4).
- **33** - tie-break: relative percentile tolerance 1e-9; two mutually exclusive
  tick boxes always shown on paired matches; an unresolved tie is rejected, not
  stored; ticks editable until the pass is advanced.
- **34** - advanced setup: "face type" = an `archeryutils` scoring system (16 of
  them, not "Custom"), "shape" read as face size; bowstyle has no effect on the
  target in advanced mode.
- **36-38** - outputs use only fully scored ("completed") passes; leaderboard
  ranks by points with shared ranks; the per-archer heading handicap is the
  entered one, and the Average row leaves Pass and Opponent blank.
- **39-40** - plain-UTF-8 CSV, `fpdf2` for the PDF; the calculator offers the AGB
  and WA indoor/outdoor rounds only.

### Task 45: Tie-break in the statistics engine and event model (complete)
`h2h.stats.decide_pass_winner` lost its `rng` parameter and the coin flip. It now
compares percentiles (tied when their *relative* difference is below 1e-9), then
raw scores, then an optional `closest` ("a"/"b"), and returns a `PassDecision`
(winner, decided_by with "percentile", "score" or "closest"). A full tie with no
`closest` raises `TieBreakRequired` (a `ValueError` subclass); an unneeded
`closest` is ignored. `PassResult` gained `decided_by` (None for a bye), and
`Event.record_match(scores, closest=None)` passes the ticked archer's index
through, validating it is one of the pair; nothing is recorded when a tie is
refused, so an earlier saved result for the match survives a rejected re-save.
`import random` is gone from `stats.py`.

The first version used an absolute tolerance of 1e-9 and 24 existing tests failed:
their scores (e.g. 60 for archers of handicap 20 and 25) sit so far in the lower
tail that both percentiles are around 1e-18, which an absolute tolerance calls a
tie. Rounding error in a sum of probabilities is relative to the sum, so the
tolerance is now relative (`math.isclose(rel_tol=1e-9, abs_tol=0)`), after which
only the intentional ties remained; the spec (Assumption 33a) and the prd test were
corrected to say so. Tests: the old coin-flip test became a refusal test, plus
tie-chain, tolerance (ties at the top end, non-ties in the lower tail, exact zeros),
determinism, `closest`-ignored, re-save and bye cases at the stats and event level.

One piece of task 47 was done here so the commit stays green: the match POST
handler now reads the `closest` tick (rejecting several ticks, or one that is not in
the match; ignoring it for a bye match) and hands it to `record_match`, and the
test helpers' `score_current_pass` resolves a tie (the mixed-bowstyle integration
tests deliberately give same-handicap archers the same score) by ticking the
lowest-numbered archer. The boxes themselves, the note, the script and their tests
are still task 47. Suite: 573 passed.

### Task 46: Match page - plain heading and a this-pass-only table (complete)
The match page's `<h1>` is now just the names ("Alice vs Bob" / "Alice - bye, no
opponent"); each handicap stays beside its own score box (Assumption 32). The
"Results so far" section (every pass the pair had shared, with Pass, Equiv.
handicap and Opponent columns) is replaced by one "This pass" table, shown once
the match has scores: Archer | Score | Percentile | Winner, one row per archer in
match order, Winner "Yes"/"No" (a bye shows "-"). Because nothing uses them any
more I removed `Event.pair_results` (and its two tests), the route's `history`
plumbing and the `show_pass` option of the shared `_results_table.html` partial;
the Results page keeps that partial unchanged. Tests: the "pair history" and
"results so far" tests were rewritten as table tests (headings, rows in match
order, values equal to the Event's results for four score pairs, only the current
pass's rows when a pair meets twice, no other match's archers), and the heading
tests now assert the names-only heading with handicaps in the score labels.
Suite: 573 passed.

### Task 47: Tie-break tick boxes on the match page (complete)
A paired match's form now has a "Tie-break: closest to the middle" fieldset with one
checkbox per archer (both named `closest`, value = archer index) and a note that
they are only used if the percentile and score are exactly tied; a bye match has
none. A small script at the end of the page clears the other box when one is
ticked; the server independently rejects two ticks ("Tick only one archer as
closest to the middle.") and a value outside the match. The route (whose
`_closest_archer` helper came with task 45) now turns `TieBreakRequired` into
"Percentile and score are tied. Tick which archer's arrow was closest to the
middle, then save again." - nothing is saved, the typed scores stay in the boxes and
the ticks are shown as submitted. A saved match decided by the tick shows that
archer's box ticked on reopening and a note under the This pass table ("Percentile
and score were tied; decided by closest to the middle."); an unneeded tick is
ignored (the model does not store it), so it is not shown again. Tests: eleven
route tests (box markup and bye, refused tie with kept scores and message, accepted
tie and winner everywhere incl. the overview, both boxes ticked, foreign archer,
unneeded tick, edit to untied scores clears the note, edit back to a tie keeps the
saved result, a tie with both ticks is rejected for the ticks, the script is
present). Suite: 583 passed. The in-browser check of the script (ticking A then B
leaves only B) is run by a subagent against this commit; its result is recorded
below before the task is marked complete.

Task 47 browser check (subagent, headless Edge 154 via an ephemeral Selenium install,
against `git archive` of commit 45be90c, port 5071): PASS on all four points. Through
the UI to /event/match/0 there are exactly two `closest` checkboxes (labelled with the
two archers); ticking A, then B, then A again leaves only the last-ticked box ticked
and unticking leaves none; entering 90 and 90 with no tick returns the page with the
"Percentile and score are tied. Tick which archer's arrow was closest to the middle,
then save again." warning, both score boxes still 90 and no table; ticking Ben and
saving shows the This pass table (Ann 90 / No, Ben 90 / Yes), the "decided by closest to
the middle" note and Ben's box ticked; the console had only the favicon 404. (The agent
noted that which archer is listed first depends on the random Stage 3 draw, so it found
the boxes by label, and that the app's single in-memory event means the server must be
restarted between runs.) Task 47 is therefore complete.

### Task 48: Per-archer target setups and per-target maximum score (complete)
`TargetSetup` gained an optional `face_type` (an `archeryutils` scoring system; None
keeps simple setup's bowstyle-based choice) and `TargetSetup.parse_advanced(distance,
face size, face type)`, which validates all three against the offered options and
names the one that is wrong (the simple `parse` is unchanged and still accepts only the
four standard sizes). `resolve_target` uses a given face type exactly (the bowstyle is
ignored, so a Compound archer can be given the plain face indoors and a Recurve one the
reduced 10). `Archer` has an optional `target_setup`; `Event` uses it if set, falls back
to the shared one, and takes `target_setup=None` when every archer has their own
(otherwise it raises, naming the archer). New options in `models.py`: `FACE_TYPES`
(all 16 non-Custom `archeryutils` scoring systems with hand-written readable names, a
system added by a future library version is still offered under its own name and a test
fails to prompt a proper one), `ADVANCED_FACE_SIZES_CM` (20, 35, 40, 50, 60, 65, 80,
122) and `DEFAULT_FACE_TYPE`. The hard-coded `MAX_SCORE_PER_ARROW = 10` is gone: new
`max_arrow_score(target)` (the highest ring, 10 / 9 for 5-zone / 11 / 5 / 1 ...) and
`Event.max_score_for(i)` feed `record_match`'s validation (each score is checked against
its own archer's maximum), the match page's score boxes (max attribute and label) and the
chart payload's x-clamp. Engine check (all 16 face types x faces 20/40/60/122 x
18 m/20 yd/50 m/100 yd x handicaps 0/50/100/150): the per-arrow PMF sums to 1, is
non-negative, scores in whole numbers, has mean equal to `archeryutils`' `arrow_score`,
and the pass distribution sums to 1 within [0, n_pass x maximum]; no engine change was
needed. Suite: 695 passed.

### Task 49: Advanced setup - per-archer face type, face size and distance (complete apart from the browser check)
Stage 1's Advanced mode is built. Selecting it still hides the simple distance and
face-size dropdowns, but now shows a note that each archer's target is chosen in
Stage 2, and Continue is never disabled; the "TBA" text and the server-side refusal
are gone, and the three TBA tests were replaced. `SessionState` gained
`setup_mode` ("simple"/"advanced", validated in `start_stage1`, restored by `reset`,
remembered when returning to Stage 1); in advanced mode the Stage 1 handler does not
validate the hidden simple fields and keeps the session's last simple distance and
face. Stage 2 in advanced mode adds three dropdown columns per archer (target face
type with the 16 readable names, face size 20 to 122 cm, and the Metric/Imperial
distance list, defaults 10 zone / 60 cm / 20 yd) and a different intro; each row is
parsed with `TargetSetup.parse_advanced` and a bad value is reported as "Row 3: ..."
with the form refilled; `start_stage2` refuses an archer without a setup in advanced
mode, and `start_event` builds the Event with no shared setup. The distance dropdown
markup is now a shared macro (`_form_macros.html`) used by Stage 1 and the Stage 2
rows. Tests: Stage 1 mode handling, rejected mode value, Stage 2 option lists and
defaults, simple Stage 2 unchanged, valid rows reaching each archer's resolved target
(a compound face for a Recurve archer's neighbour, a 5-zone archer at 50 yd, a
Worcester face), bad values per field, missing fields, and a full 2-archer event with a
5-zone and a 10-zone archer over HTTP (maximum 108 vs 120, percentiles from each own
distribution); five state tests. Suite: 712 passed.

### Task 50: Chart data - every score each archer has shot, axis limits that include them, handicaps for the legend (complete)
Root cause of "Show previous passes adds no lines in later passes": `build_pair_chart_data`
built its marker list only from passes in which *these two archers* had faced each
other (`results_a` and `results_b` keyed by opponent), so for a pair meeting for the
first time in pass 3 there was nothing earlier to show. The payload now has, for each
archer, `passes: [{index, score}]` covering every scored pass of theirs against any
opponent (a bye pass is included, a sat-out pass is absent), plus a `legend` label
("Name (handicap H)", 15.0 shown as 15) and the event's `current_pass` (the pass shown
by default); the old top-level shared `passes` list is gone. The x-range is the curves'
trimmed range widened to include every score in either list with a margin of 1, clamped
to [0, the larger archer maximum], and is one fixed range (so it does not move when the
box is ticked); curve points are listed over the final range. The pair of archers on
different faces use `max(Event.max_score_for(a), ...(b))` as the clamp (from task 48).
`match_chart.js` was changed just enough to read the new payload (markers from each
archer's own list, only `current_pass` by default, all when ticked); the on-chart labels,
the legend and the real-browser verification are task 51. Tests: `test_pair_chart_data.py`
rewritten (16 tests: scores across three different opponents, a pair that has not met
still showing earlier scores - the reported bug, bye and sit-out passes, current_pass,
far-out low and high scores widening the range, clamping at 0 and 120, an in-range event
leaving the range unchanged, the range covering an early far-out score, curve points over
the final range, legend labels, a 5-zone vs 10-zone pair, JSON-serialisable) and the two
route tests that read the payload. Suite: 726 passed.

Task 49 browser check (subagent, headless Edge 154 via an ephemeral Selenium install, against
`git archive` of commit 921ebb3, port 5072): PASS on all five points, no console errors
beyond the favicon 404. Stage 1: Simple selected initially with both dropdowns shown; choosing
Advanced hides both and shows the "each archer shoots their own target face type, face size
and distance" note with Continue still enabled; choosing Simple reverses it; "TBA" appears
nowhere. Stage 2 (3 archers, advanced): headers Name, Bowstyle, Handicap, Target face type,
Face size, Distance; each row has 16 face types ("10 zone (standard 10-ring face)" selected),
8 sizes (60 cm selected) and 16 distances in Metric/Imperial groups (20 yd selected). A mixed
event (Recurve 10 zone 40 cm 18 m; Compound 10 zone compound 40 cm 18 m; Barebow 5 zone 122
cm 50 yd) reached Stage 3 and the overview; on every match page of all three passes the
5-zone archer's box was "(0-108)" / max 108, including their bye pass, and the others
(0-120). Defaults-only submission (2 archers) also reached Stage 3 and the overview. Task 49
is therefore complete.

### Task 52: Outputs model - completed passes, leaderboard and per-archer results (complete)
New Flask-free module `h2h/outputs.py`, plus `Event.completed_passes` (the rotations in
which every match is scored). `leaderboard(event)` returns one `LeaderboardRow` per
archer (rank, name, points = passes won, passes decided = completed passes with an
opponent), ordered by points then event order, with competition ranking for ties (1, 2,
2, 4 / 1, 1, 3, 3); `archer_results(event)` returns, in event order, an `ArcherResults`
per archer: name, entered handicap, total score, a row per completed pass they shot in
(1-based pass number, opponent name or "bye", score, percentile as a 0-1 fraction,
equivalent handicap or None) and an `ArcherAverages` (mean score, percentile and
handicap ignoring a None handicap; None when there are no rows). Only completed passes
count (Assumption 36), so a half-scored pass changes nothing until its last match is
saved, a re-saved match is not counted twice (the model replaces its results), a bye pass
scores no point and is not "decided", and a sat-out pass has no row. Tests (17): empty
state, partial pass left out then included, points equal the Event's own winners over a
whole event and total one per decided match, ranking with chosen win counts (fake results
inserted directly, since the real winner depends on the maths), the bye and sit-out
cases, re-save, row contents and order, totals and averages including the None-handicap
cases, and a module-hygiene test (no Flask import, a docstring on every function).
Suite: 743 passed.

### Task 53: Results page leaderboard and per-archer results page (complete)
The Results page has a Leaderboard table (Rank | Archer | Points | Passes decided) above
the pairwise results, with a line saying only completed passes count and how many of the
event's passes that is so far ("1 of 3 so far"), and a link to the new Archer results page;
the old "not a ranked leaderboard" sentence is gone, and the pairwise and per-pass sections
are unchanged. New page `/event/archers` ("Archer results", also in the nav bar on every page)
renders, per archer in event order, the heading "<name> - total score <N> - handicap <H>" (H as
entered, 15.0 shown as 15), then a table Pass | Opponent | Score | Percentile | Handicap (an
integer pass number, the opponent's name or "bye", percentile to one decimal with a % sign,
handicap to one decimal or "-" for a score of 0) and a final Average row; an archer with no
completed pass (not yet scored, or sat out) shows "No completed pass for <name> yet", and with
no completed pass at all the page says so. Both pages redirect to Stage 1 with no event and are
recomputed on every request from `h2h.outputs`. One spec detail settled here: an average row
cannot have both "blank Pass and Opponent cells" and an "Average" label, so the label "Average"
spans the Pass and Opponent columns (colspan 2) and AISpec 5.4a, Assumption 38 and the prd 53
wording were corrected to say so. A test-writing slip worth noting: my new helper
`start_four_archer_event` had the same name as an existing one and silently replaced it for the
whole module, which broke three older tests (they saw "Ann vs Dan" for "A1 vs A4"); it was
renamed. Tests: eight new route tests (leaderboard equals the outputs model, live and waiting for
the whole pass, the per-archer sections' headings/columns/values/average row, zero-score dash
and average, bye and sat-out passes, empty state, redirects, nav link) replacing the old
"no leaderboard" test. Suite: 750 passed.

### Task 54: Exports - leaderboard and archer results as CSV, everything as PDF (complete)
Dependencies added with `uv add fpdf2` (2.8.9, pulling in Pillow and fontTools; pure-Python PDF
writer, chosen over `reportlab` for its smaller footprint and a built-in table API) and
`uv add --dev pypdf` (so the tests can read the PDF text back); both install and import on
Python 3.14. New Flask-free `h2h/exports.py` over `h2h.outputs`: `leaderboard_csv`
(`Rank,Archer,Points,Passes decided`), `archer_results_csv` (a tidy table, `Archer,Handicap,Pass,
Opponent,Score,Percentile (%),Handicap of score`, one row per archer per completed pass, no
Average rows, percentile as a plain number such as 59.8, empty handicap cell for a zero score,
standard csv quoting) and `results_pdf` (A4: title with the number of completed passes, the
leaderboard, then each archer's heading and a table with the Average row, headings repeating
across pages, built-in Helvetica with characters outside Latin-1 replaced by "?"). CSV is plain
UTF-8 with no byte-order mark so `pandas.read_csv` gets clean column names (Excel may need the
file imported as UTF-8 to show accents; Assumption 39). Routes `/event/export/leaderboard.csv`,
`/event/export/archer-results.csv` and `/event/export/results.pdf` send attachments with those
filenames (and redirect to Stage 1 without an event); a shared `_export_links.html` partial puts
the three links on the Results and Archer results pages. Note, not acted on: cell text is
user-typed names, and a name starting with = + - or @ would be read as a formula by a
spreadsheet; the scorer opens only their own export on their own machine, so no escaping was
added (it would also alter the data). Tests (19): dependency declarations, CSV headers/rows equal
to the pages' own, tidy output without Average rows, a name with a comma and a quote
round-tripping, partial pass excluded, no BOM / numeric percentile / empty zero-score handicap,
PDF validity and content read back with pypdf (title, headings, every archer once, the Average
label, multi-page flow with 8 archers, "?ukasz" for a name with a letter outside Latin-1, the
empty-state PDF), route types, filenames, redirects, links on both pages, and liveness.
Suite: 769 passed.

### Task 55: Handicap calculator - indoor/outdoor choice and every standard round (complete apart from the browser check)
The calculator form is rebuilt: Indoor/Outdoor radios (Indoor default), a round dropdown for
the chosen kind (both lists are rendered and a small script shows the matching one and shows
the compound checkbox only indoors, so with script off the page opens correctly on indoor
Portsmouth), the compound checkbox, and the score. The indoor list is every non-compound round
of `archeryutils`'s `AGB_indoor` and `WA_indoor` sets (16: Bray I and II, Stafford, Portsmouth,
Vegas, Vegas 300, WA 18m, WA 25m with their triples, Worcester and Worcester 5-Spot) and the
outdoor list every non-compound round of `AGB_outdoor_imperial`, `AGB_outdoor_metric` and
`WA_outdoor` (76), sorted by name, defaults Portsmouth and WA 70m. `IndoorRound` and
`resolve_indoor_round` were replaced in `models.py` by `calculator_rounds(kind)` and
`calculator_round(kind, codename, compound)`: an indoor round with the compound box ticked maps
to its `archeryutils` compound variant (`X_compound`, or `X_compound_triple` for a triple) where
one exists (Portsmouth, WA 18/25, Bray, Stafford, Vegas do; Worcester and Vegas 300 do not and
are used as chosen), outdoor rounds ignore the flag, and a round outside the chosen kind's list
is a ValueError. The route validates kind, round and score on the server and re-shows the
submitted choices after a result or an error. Found and fixed on the way: a score of "nan"
(which `float()` accepts) went through and would have shown "Handicap: nan"; non-finite scores
now get the same friendly "valid score" error (this gap predates Feedback 5). The earlier
leftover-names guard test forbade the string "OUTDOOR" in the app (a check for the removed
fixed outdoor target); that constant now legitimately means the calculator's outdoor kind, so
the guard checks "IndoorRound" instead. Tests (30, replacing the 13 old calculator tests): list
contents and exclusions, defaults, round lookup incl. every compound variant and the no-variant
rounds, wrong-kind and unknown rounds, page markup, archeryutils-equal results for indoor
plain/compound and for three outdoor rounds (a forced compound flag ignored), friendly errors
for bad kind and for five bad scores with and without compound, choices re-shown, and every one
of the 92 listed rounds giving a finite handicap for a mid-range score. Suite: 792 passed.

### Task 51: Chart front end - pass-number labels, handicap legend, axis from the payload (code; browser check below)
`match_chart.js` now: draws, unticked, only the markers whose pass is the payload's `current_pass`
and, ticked, every score of both archers (so later passes gain lines); labels each marker line on
the chart with its pass number ("P3": rotated text near the top of the plot, in the line's
colour) through a small inline Chart.js plugin; lists only the two curves in the legend, named
with their handicaps ("Cat (handicap 40)"); and takes the x-axis min/max from the payload. The
hover mode (`nearestCurveX`) is unchanged.

Real-browser check #1 (subagent, headless Edge 154 via Selenium, commit df6835c, Chart.js 4.4.4
from the CDN) of a 4-archer, 3-pass event and of 2-archer events: PASS for the main behaviours -
a pair that had not met in pass 1 shows, with the box ticked, both archers' pass-1 scores (0
markers unticked, 2 ticked, 0 again; then 2/4 after scoring pass 2 and 2/6 in pass 3); every
marker lies inside the x-scale (4 to 120) with scores of 5 and 118; the legend has exactly the
two "Name (handicap H)" entries and no markers; the heading has no handicap; labels P1/P2/P3
appear beside their lines in the right colours; console clean (favicon 404 and Edge
tracking-prevention warnings about the CDN only). It found two real defects, both fixed:
(1) the label of a marker at the very edge (score 5, 8.4 px past the plot's left edge; score
118, 0.7 px past the right edge) stuck out of the plot because the server's margin of one
score unit is only about 7.6 px on a 116-unit axis while a label needs about 16 px, and in a
tight chart (two lines a score apart, 7.5 px per unit) a label could sit across the neighbouring
line; the plugin now tries both sides of the line and takes the one that is inside the plot and
crosses no other marker line, falling back to stacking below an earlier label. (2) Hovering the
x=5 marker gave the tooltip x=[5, 47]: the low-handicap archer's curve had no points below 47
because zero-probability scores were left out, so the "nearest" point was 47. The curve points
are now one per whole score over the whole x-range, zero where the distribution has none, so a
curve value exists under every marker. (The other 30 of 36 hover probes had already passed, and
no probe ever returned a marker dataset.) A second browser run on the fixed commit is recorded
below.

Task 51 browser check #2 (subagent, headless Edge 154 via Selenium, commit 0654de8, port 5074):
PASS on all five points, with the previous run's scenario repeated both as it came out and in a
"swapped" orientation that reproduces the earlier failure (the first-listed archer on the
extreme low score, the second on the extreme high). Labels: with the x scale 4 to 120 and
markers at x = 5 and 118, all six label boxes are inside the chart area (the P3 label at x=5 now
sits on the right of its line, 10.7 px clear of the left edge; the one at 118 on its left, 18.3 px
clear of the right edge), none overlap, and no label box contains another marker's line. A
wide-axis case with two lines a score apart (100 and 101 at about 7.5 px per unit) puts the two
labels on opposite outer sides with no line through either, readable in the screenshot. Hover:
36 of 36 synthetic probes and 36 of 36 real-pointer probes return exactly the two curve points at
the score nearest the pointer, never a marker (0 failures, against 6 before); at the x=5 marker
the tooltip lists both archers with probability 0. Regression: marker counts 0/2 (pass 2, before
scoring), 2/4 and 2/6; legend exactly the two "Name (handicap H)" entries; h1 without a
handicap; every marker inside the axis; each curve has one point per whole score across the
x-range (117 points for 4-120, 121 for 0-120); console free of JS errors. The flat zero part of
a curve is a thin line along the axis with no fill, which reads fine. Task 51 is complete.

### Task 56: Integration checks, browser walkthrough and docs for Feedback 5 (complete)
Six scenarios were added to `tests/test_integration.py` over the real routes: a 4-archer advanced
event (Recurve and Compound on 40 cm at 18 m, a 5-zone face at 50 yd, a Worcester face; maxima
120/120/108/60) in which, after every pass, the Results page's points equal the passes each
archer has won so far; the same event after the last pass, where the leaderboard page, the Archer
results page, both CSVs and the PDF all agree with the Event and with each other (6 points in
total, one per decided match); a tie (same handicap and score) that cannot be saved until a box
is ticked and then credits the ticked archer, with a later percentile-decided pass, giving 1
point each and `decided_by` of "closest" and "percentile"; a half-scored pass that changes
neither the leaderboard nor the exports; a pair that has not met showing both archers' earlier
scores in the chart payload with an extreme score (5) inside the x-range; and the calculator
flow (indoor compound Portsmouth, outdoor WA 1440 (90m)) equal to `archeryutils`. README.md was
rewritten for advanced setup, the tie-break, the leaderboard, Archer results and exports, the
calculator and the chart's labelled markers. Suite: 798 passed.

Real-browser walkthrough (subagent, headless Edge 154 via Selenium, commit ac72561 exported with
`git archive`, port 5075, through the page's own forms and buttons): PASS on every step, no
bugs, console clean (favicon 404 and CDN tracking-prevention warnings only).
- **Advanced setup:** choosing Advanced hides the simple dropdowns with Continue enabled; Stage 2
  has the three extra dropdowns per row with the right labels; Redraw changed all three passes'
  pairings; Confirm reached the overview.
- **Match pages:** every heading is just the two names; score boxes read e.g. "Cat (handicap 35)
  score (0-108)" with max attributes 108, 120 and 60 (the 5-zone and Worcester archers); each saved
  match shows a This pass table (Archer | Score | Percentile | Winner, Yes/No).
- **Tie-break:** Ann vs Ben, both Recurve handicap 30, scoring 90 and 90 with nothing ticked gives the
  "Percentile and score are tied. Tick which archer's arrow was closest to the middle, then save
  again." warning with the scores kept; the boxes are mutually exclusive; ticking Ann and saving
  gives Ann Yes / Ben No, the "decided by closest to the middle" note and Ann's box still ticked.
- **Chart:** on a pass-2 and a pass-3 page for a pair that had not met, the ticked box shows 2 and 4
  marker lines labelled P1/P2 (0 unticked), the legend reads "Cat (handicap 35)" etc., every label
  is inside the plot, and the screenshot reads well.
- **Results:** the leaderboard (Cat 3, Dan 2, Ann 1, Ben 0; 3 of 3 passes) sums to 6 and matches the
  winners tallied from the match pages; the Archer results page has four "name - total score N -
  handicap H" sections with 3 rows and an Average row each; the tie-break pass shows as 90 / 90 for
  both. The CSVs have the agreed headers (12 rows, no Average), the right content types and
  `attachment; filename=` names, and the PDF (1 page) contains Leaderboard, every name and Average.
- **Liveness:** with one of the two matches of pass 1 saved, every archer had 0 points, 0 decided
  ("0 of 3 so far") and the CSV matched; after the second, 2 points in total, 1 decided each.
- **Calculator:** Indoor selected by default with Portsmouth and the compound box (16 indoor rounds);
  Outdoor swaps to the 76-round list with WA 70m selected and hides the compound box; York 900
  gives 40.2; indoor Portsmouth 540 gives 39.4 compound and 44.5 plain, with the choices kept.
One observation, not a bug: an archer pair with unrounded percentiles that both display as 0.0%
(e.g. 1e-20 and 1e-18) still gets a winner by percentile, because ties are judged on the unrounded
values (relative 1e-9, Assumption 33); the tie-break only applies to a genuine exact tie.
Task 55's browser check (indoor/outdoor switch, calculation) is covered by step 2 of this
walkthrough, so task 55 is complete too.

## Feedback 5 summary (for anyone picking this up)
All of `Specification/feedback.md` "Feedback 5" is implemented (prd tasks 45-56, all `completed`):
- **Graphs:** each archer's chart markers are every score they have shot, against any opponent
  (the old chart used only passes the pair had shared, which is why "show previous passes" added no
  lines in later passes), each labelled "P<n>" on the chart; the x-axis always covers every marker;
  the base handicap moved from the match heading into the chart legend (and stays beside the score
  boxes, Assumption 32).
- **Match page:** a single This pass table, Archer | Score | Percentile | Winner (Yes/No).
- **Tie-break:** percentile, then score, then "closest to the middle" ticked by the scorer in two
  mutually exclusive boxes; no coin flip; an unresolved tie is not saved.
- **Advanced setup:** per-archer face type (all 16 `archeryutils` scoring systems), face size and
  distance dropdowns; each archer's maximum score follows their own face.
- **Outputs:** leaderboard (1 point per pass won), Archer results page (name, total score,
  handicap, a table with an Average row), live and counting only completed passes; CSV (leaderboard,
  archer results) and PDF exports (`fpdf2`).
- **Calculator:** Indoor/Outdoor, a dropdown of every standard AGB/WA round, compound for indoor only.
Decisions worth a second look, all in `Specification/AISpec.md` section 7: **31** "previous passes"
means every score the two archers have shot; **32** handicap removed from the match heading only;
**33** relative 1e-9 percentile tolerance and the tie-break design; **34** "face shape" read as face
size, bowstyle has no effect on the target in advanced mode; **36** outputs use completed passes only
(the existing pairwise and per-pass sections still show saved matches at once); **37-38** leaderboard
ties share a rank, the heading handicap is the entered one, the Average row's label spans Pass and
Opponent; **39** plain-UTF-8 CSV, `fpdf2` PDF; **40** the calculator offers the AGB and WA rounds only.
Defects found by the browser checks and fixed: edge labels sticking out of the plot and a hover
that showed a far-away point; by the unit tests: absolute percentile tolerance wrongly tying
lower-tail scores, and a `nan` score accepted by the calculator (pre-existing). Not touched:
everything under "Future Plans - DO NOT IMPLEMENT YET" (the handicap moving average, nicer UI,
maths explainer, user guide, publication). Final suite: 798 tests passing.


## Feedback 6 - Handicap display, tie-break boxes, grouped results, export stamps, handicap updating

Scope: every item under `Specification/feedback.md`'s "Feedback 6" heading (prd tasks 57-66),
including the "Handicap Moving Average" that Feedback 6 promoted out of "Future Plans"; what
is still under "Future Plans - DO NOT IMPLEMENT YET" (nicer UI, maths explainer, user guide,
publication) is not touched. `Specification/AISpec.md` was updated first (sections 1-6, new
5.2c, and Assumptions 41-50; Assumption 32 is superseded), then `prd.json`.

Assumptions made (full text in `Specification/AISpec.md` section 7):
- **41** - "Do not display handicap next to archer names during score input. Ignore previous
  instructions saying to" is read as withdrawing all three earlier requests (Feedback 4's
  heading and score-box labels, Feedback 5's chart legend, Assumption 32's compromise): the
  match page shows names only, including the chart legend.
- **42** - percentiles of a pair gain decimal places (up to 20) until the two texts differ;
  a genuine tie (equal within the tie-break tolerance, e.g. both 100%) stays at one place.
- **43** - the tie-break boxes appear only after a tie is refused or when a saved result was
  decided by the tick (a tie is only known once the scores are saved).
- **44-48** - the This pass table's Handicap is the pass score's equivalent handicap; the
  grouped Results tables; the export stamp is local time (in the file name, a final CSV
  `Exported` column and the PDF); to-date handicap is the equivalent handicap of the total over
  the arrows shot in completed passes (one value per archer, also shown on the pages); the
  Stage 2 button reads "Continue to Stage 3".
- **49-50** - handicap updating: `H = (start_weight * H0 + m * H_recent) / (start_weight +
  m)`, `m = min(n_lookback, passes shot)`; both parameters default to the passes per archer
  (the feedback gives the start weight's default, not `n_lookback`'s), whole numbers >= 1; an
  advanced-setup Stage 2 setting only.

### Task 57: Percentile display rule and shared pass-table rows (complete)
`h2h/outputs.py` gained `percentile_pair_text(a, b)`: both percentiles to one decimal place
unless the texts are identical, then a place is added to both until they differ (at most 20); a
pair that is tied within `stats.PERCENTILE_REL_TOLERANCE` (both exactly 100%, both 0, equal
values), or still identical at 20 places, stays at one place. By string comparison, so 0.99996 and
0.99991 become "100.00%" and "99.99%". It also gained `PassTableRow` and `pass_table_rows(event,
results)`, which turn one match's results into the rows of the shared pass table (name, score,
percentile text under the rule, handicap to one decimal place or "-", Yes/No or "-"). The
overview's Percentiles column now uses it, and `Event.match_results` now returns results in match
order (it used to be recorded order), which let the match route drop its own reordering. Three
older tests had used unrealistically low scores whose percentiles are around 1e-18; the rule shows
many decimals for those (as the user's rule says), so they now compute the expected text through
`percentile_pair_text`. Tests: 16 unit tests (differing pairs unchanged, places added, rounding,
ties staying at one place, tiny pairs, the 20-place limit and a sweep that never raises, row
building incl. zero score and bye, match order) and two overview route tests. Suite: 816 passed.

### Task 58: Match page - names only, a Handicap column, the shared pass table (complete)
The match page no longer shows a handicap beside an archer: the score-box labels read "<name> score
(0-<max>):" (the heading was already names only), the chart's curves are named by the archer's name,
and the chart payload lost its `legend` and `handicap` keys (nothing in the page or its JSON now
contains "handicap"). The This pass table gained a Handicap column (the handicap implied by the
pass score, one decimal place, "-" for 0) between Percentile and Winner, so it reads Archer | Score
| Percentile | Handicap | Winner, and it is now rendered by a new shared partial `_pass_table.html`
that takes groups of `PassTableRow` (one group per match; a `tbody.match` per group, with a CSS rule in
`base.html` that gives every group after the first a 3px double top border) so the Results page can
reuse it in task 60. Percentiles in the table follow the display rule and match the overview's text
for the same match. The old `named` handicap macro is gone. Tests: the heading/label/legend tests
became the opposite checks (names only before and after saving, with graph view on and no
`"handicap"` in the payload, the chart script naming curves by name, a bye match), the table tests
read the five columns (rows equal to the Event's results, handicap '-' for 0, Winner in the last
column), two new tests (the percentile rule on the match page agreeing with the overview, a bye
table), a payload test replacing the legend-label tests, and the tie-break tests' column index.
One of my own prd test lines was wrong (the overview also has a "Winner" column, so that heading is
not unique to the partial); the check now uses "Handicap | Winner" together. Suite: 815 passed.

### Task 59: Tie-break boxes only when percentile and score tie (complete apart from the browser check)
The "closest to the middle" fieldset, its explanation and the exclusivity script are now rendered
only when `show_tiebreak` is true: after a save was refused because of a tie (the page asks for
the tick, keeps the typed scores and shows the two boxes, with the text "The percentile and the
score are tied, so the pass is decided by whose arrow was closest to the middle ... Tick that
archer."), after a rejected request that had a box ticked (e.g. both ticked, shown as submitted),
and whenever the saved result was decided by "closest" (so it can be corrected, with the winner's
box ticked). On any other page - a fresh match, one saved by percentile or score, a bye match, an
invalid-score error - there is no checkbox, no tie-break text and no script. A forced tick with no
tie is still accepted, ignored and not stored. A tie can only be known once the scores are saved,
so the scorer cannot pre-tick; it costs one extra click in the rare tie (Assumption 43). Tests: the
"always shown" tests became "never shown" ones (fresh and saved pages, bye page, an invalid score
on a bye) plus the cases that bring the boxes back (refused tie with explanation and script, a
saved tie-break match with the winner ticked, a refused re-save into a tie over a percentile-decided
match keeping the earlier result, both ticked), and the existing note/edit tests now expect no
boxes after the tie is gone. Suite: 820 passed. The real-browser check (no boxes on a normal page,
the boxes and message on an exact tie, exclusivity, correct saved result) is combined with the
task 60 check below.

### Task 60: Results page - per-pass results as grouped match tables (complete apart from the browser check)
The per-pass results on `/event/results` now use the match pages' table (the shared `_pass_table.html`):
for every pass with results, a "Pass N" heading (it said "Rotation N") and one table Archer | Score |
Percentile | Handicap | Winner whose rows are grouped by match in the overview's order, each match a
`<tbody class="match">` and a CSS rule (`tbody.match + tbody.match td { border-top: 3px double }`)
drawing a thick double line between one match and the next; a bye match is a group of one row with
Winner "-", unscored matches are left out, and percentiles follow the display rule. The route builds
the groups with `pass_table_rows(event, event.match_results(idx, match))`. The old
`_results_table.html` (Opponent and "Won?" columns) had no other user and was deleted. The pairwise
results and leaderboard sections are unchanged. Tests: five new route tests (a Pass 1 table in
overview order, one group per match with the stylesheet rule, values equal to the Event's results
under the display rule, a bye group and unscored matches left out, "Pass N" headings with no
Opponent/Won? columns) and two migrated ones (the page now has "Pass 2" not "Rotation 2"; the
five-bye integration test now counts the single-row groups, five of them, one per archer). Suite:
825 passed. Browser check below with task 59.

### Task 61: Stage 2 submit button renamed (complete)
The Stage 2 button (simple and advanced setup) now reads "Continue to Stage 3" instead of "Start
event", since Stage 3 (pairings) now sits between it and the start of the event; the only button that
starts the event is Stage 3's "Confirm pairings and start event". Two tests (button text in both
modes, and that no setup page other than Stage 3 says "start event"). Suite: 827 passed.

### Task 62: Starting and to-date handicap in the outputs model, leaderboard and archer results pages (complete)
`h2h/outputs.py` gained `_to_date_handicaps`: each archer's total score over the completed passes,
divided over `n_pass` times the number of passes they shot (byes included, sit-outs not), turned into a
handicap with `stats.equivalent_handicap` on their own target; None if they have no completed pass or
the total is 0. `LeaderboardRow` gained `starting_handicap` and `to_date_handicap`, and
`ArcherResults` gained `to_date_handicap` and `arrows_shot` (its `handicap` field is the starting
one). The Results page's leaderboard is now Rank | Archer | Points | Passes decided | Starting handicap
| To-date handicap (the starting one as entered, 15.0 shown as 15; the to-date one to one decimal
place or "-"), and each Archer results heading reads "<name> - total score <N> - starting handicap
<H> - to-date handicap <D>". The feedback asks for the handicaps in the exports; putting them on the
two pages too keeps pages and exports matching (Assumption 47). The to-date handicap is by
construction the full-round handicap once every arrow is shot: a test checks it against a
`handicap_from_score` over a one-pass round of all 60 arrows for two archers on different targets (a
10-zone face at 20 yd and a 5-zone face at 50 yd). Tests: to-date equals the equivalent handicap of the
total after 1, 2 and 3 passes, leaderboard and archer results agree, whole-round equality, None cases
(no pass, sat out, total 0), bye pass counted, half-scored pass changes nothing, plus the migrated page
and integration tests. Suite: 833 passed. (The CSV and PDF exports get the columns in task 63.)

### Task 63: Exports - date-time stamp and starting/to-date handicap (complete)
Every export now says when it was made and carries both handicaps. `h2h/exports.py` functions take an
optional `now` (default the current local time); `SessionState` gained an injectable `clock` (default
`datetime.now`) that the routes read once per request, so the file name and the file's contents use the
same instant and tests can fix it. Leaderboard CSV: `Rank,Archer,Points,Passes decided,Starting
handicap,To-date handicap,Exported`. Archer-results CSV: `Archer,Starting handicap,To-date
handicap,Pass,Opponent,Score,Percentile (%),Handicap of score,Exported` (the old `Handicap` column, the
entered one, is now `Starting handicap`; the two handicap columns repeat the archer's values on each of
their rows; the to-date cell is empty if there is none; `Exported` is `YYYY-MM-DD HH:MM:SS` on every
row). The PDF has "Exported YYYY-MM-DD HH:MM:SS (local time)" under its title, the two handicaps in the
leaderboard table, and "<name> - total score N - starting handicap H - to-date handicap D" as each
archer's heading. File names are `leaderboard_YYYYMMDD-HHMMSS.csv`, `archer-results_...csv` and
`results_...pdf`. I chose a final `Exported` column over a comment line at the top of the CSV so it stays
a plain table that spreadsheets and `pandas.read_csv` read without options (Assumption 46). Tests: the
export test file was rewritten for the new formats (fixed clock: header and stamp on every row,
handicaps equal to the outputs model and repeated per archer, to-date equal to the whole-round value,
awkward names, partial pass, zero total, default clock, PDF text incl. the stamp and both headings with
a note that a long heading may wrap inside its cell, filenames carrying the stamp equal to the stamp in
the contents, a real-clock filename pattern, redirects, links, liveness), and the integration test. Suite:
839 passed.

### Task 64: Handicap moving average - event model (complete)
`Event` gained `update_handicaps` (default False), `n_lookback` and `start_weight` (whole numbers >= 1,
validated with a ValueError when updating is on, ignored and not kept when off). The fixed per-archer
distributions computed at construction are gone: `Event.handicap_for(archer, rotation=None)` gives the
handicap an archer has for a pass - the entered one when updating is off or they have no earlier scored
pass, otherwise `(start_weight * H0 + m * H_recent) / (start_weight + m)` with `m = min(n_lookback, passes
they scored in earlier rotations)`, `H_recent` the equivalent handicap of their last `m` scores over `m *
n_pass` arrows on their own target (150 if that total is 0, which has none; the equivalent handicap is
cached per archer, total and `m`), clamped to 0-150 - and `Event.distribution_for(archer, rotation=None)`
builds (and caches per archer and handicap) the distribution for that handicap. `record_match` scores a
pass with the distributions of that pass's rotation, so a pass keeps the handicap it was scored with, and
because the handicap depends only on rotations before the pass, correcting the current pass's scores
never changes it. The chart payload already called `distribution_for(a)` so it follows the current
pass without a change. With updating off everything is byte-identical (all 839 earlier tests passed
unchanged before the new ones were added). Sat-out passes add nothing and bye passes count, since only
scored results are counted. Tests (25): off equals the plain distribution and the settings are ignored;
the formula for passes 1 and 2, only the last `n_lookback` passes used, fewer passes than the lookback,
the defaults reading every arrow so far; a zero total taken as 150 and the 0-150 clamp; sat-out vs bye;
two archers on different targets; the current pass's handicap unchanged by re-saving and a recorded
percentile unchanged by later passes; the percentile and the curves for a later pass using the updated
handicap; and validation. Suite: 864 passed.

Browser check of tasks 59 and 60 (subagent, headless Edge via Selenium, commit 9176374, port 5076):
- **Task 59: PASS.** A normal match page (six loaded, every pass) has 0 `closest` checkboxes and no
  "closest to the middle" or "Tie-break" text. Entering 90 and 90 for Ann and Ben (same handicap and
  bowstyle) returns the same page with "Percentile and score are tied. Tick which archer's arrow was
  closest to the middle, then save again.", both scores kept and now exactly two unticked boxes with
  the explanation; ticking Ann, then Ben, then Ann leaves only the last ticked; saving with Ann ticked
  gives the This pass table (Ann Yes, Ben No) and the "decided by closest to the middle" note with the two
  boxes visible and Ann's ticked; changing the scores to 92 and 90 removes the boxes and the note.
  Labels read "<name> score (0-120):" with no handicap, h1 names only, and the This pass table has the five
  headings with distinct percentile texts. Task 59 is complete.
- **Task 60: one real bug found, fixed.** Pass tables had the right headings and 2 `tbody.match` groups of 2
  rows, "Pass N" headings, no Opponent/Won? columns and no "Rotation"; a bye match is its own group with
  Winner "-". But the computed `border-top` showed my rule `tbody.match + tbody.match td` puts the 3px double
  line on EVERY cell of a later match, so a second double line cut between the two archers of the
  second match (Pass 1 read as {Cat/Dan} | {Ben} | {Ann}). It is now `tbody.match + tbody.match tr:first-child
  td` (only the first row of each later match), with a test that the stylesheet has that selector and not the
  old one. The corrected rule is re-verified in the browser in the final walkthrough (task 66).
- The agent also noted the Stage 2 button still read "Start event" at that commit (task 61 came after it).

### Task 65: Stage 2 toggle and parameters for updating handicaps (complete apart from the browser check)
In advanced setup only, Stage 2 has an event-wide "Update handicaps during matches" Yes/No choice (No by
default) with, while Yes is selected (a small script shows them), two number inputs "n<sub>lookback</sub>
(passes)" and "Start weight (passes)", both min 1 and defaulting to `total_arrows // n_pass` (3 for 36 arrows,
5 for 60), each with a one-line explanation; simple setup shows none of it. `SessionState` gained
`update_handicaps`, `n_lookback` and `start_weight`, set by `start_stage2(archers, update_handicaps,
n_lookback, start_weight)` (which validates them as whole numbers >= 1 only when updating applies and the
setup is advanced), cleared by `start_stage1` and `reset`, and passed to the Event by `start_event`. The route
rejects anything else with "Lookback must be a whole number of at least 1." / "Start weight must be a whole
number of at least 1." (no raw identifiers in the messages), stores nothing, and refills the form with the
typed values and the Yes choice. Posting No or omitting the field leaves updating off and ignores any
parameter text; a forced request in simple setup is ignored. Nothing on the scoring pages shows the
settings or an updated handicap (a test checks the match, overview, results and archer pages, and that the
leaderboard's starting handicaps are still the entered ones). Tests (19): the toggle and defaults for 36 and
60 arrows, simple Stage 2 without it, Yes stored and the Event's `handicap_for` moving after pass 1, No/omitted,
ten invalid-value cases with refill, reset and a new Stage 1 clearing and the defaults following the event
size, the forced simple-mode request, page visibility, and an advanced event played over HTTP whose pass-2
percentile equals the one from the updated distribution and differs from the entered-handicap one. Suite:
883 passed.

### Task 66: Integration checks, browser walkthrough and docs for Feedback 6 (complete)
Three scenarios were added to `tests/test_integration.py` over the real routes: a 4-archer advanced
event with handicap updating on (n_lookback 2, start weight 3) in which every recorded percentile equals
the one from the distribution of the handicap that pass was scored with, at least one handicap has moved by
pass 3, the to-date handicap of each archer equals `archeryutils`'s whole-round handicap for their 36-arrow
total, the leaderboard page, archer results, both CSVs and the PDF agree with the model and with each
other, and every export carries the same fixed stamp in its file name and contents; names-only match pages
with the tie boxes absent until an exact tie and present after it (and gone again once the scores are
untied); and the Results page's per-pass tables grouped in the overview's order with distinct percentile
texts for each scored pair. README.md was updated for the Stage 2 button and the updating choice (with the
formula), the names-only match pages, the Handicap column and percentile precision, tie boxes only on a
tie, grouped per-pass results, the starting and to-date handicaps and the stamped exports. Suite: 886
passed.

Real-browser walkthrough (subagent, headless Edge 154 via Selenium, commit 28f2561 exported with `git
archive`, port 5077, through the page's own forms and buttons; scenario 1 ran twice): PASS on every step, no
bugs, console clean (favicon 404 and CDN tracking-prevention warnings only).
- **Stage 2:** the button reads "Continue to Stage 3"; the "Update handicaps during matches" Yes/No radios sit
  above the archers table with No selected and both number inputs hidden; Yes shows both with 3 and 3 (36
  arrows, 12 per pass), No hides them again; Yes with lookback 1 and start weight 2 went through Stage 3.
- **Match pages:** on 12 page views the h1 is the two names, labels read "<name> score (0-120):", no handicap
  text and no `closest` checkbox until the tie; the This pass table is exactly Archer | Score | Percentile |
  Handicap | Winner (e.g. Dan 95, 1.4%, 59.3, No; Cat 105, 2.7%, 48.7, Yes).
- **Percentile display:** ordinary pairs show one decimal (1.4% / 2.7%); a pair re-saved at 100 and 95 (both
  near 0) showed "0.000%" and "0.002%" in the table and the overview, i.e. more places until they differ; a
  pair far below 1e-20 stays "0.0% / 0.0%" as specified.
- **Tie:** Ann and Ben (identical handicap and target) meeting in pass 1, scoring 100 and 100, got the tie warning
  and, for the first time on that page, the two boxes; ticking Ben saved Ben Yes / Ann No with the note and
  Ben's box ticked.
- **Results page:** the leaderboard has the six columns (e.g. Ben 3 points, starting 30, to-date 41.4); the Pass 1-3
  tables have the five columns with rows in match pairs; the computed `border-top` of the first row of the
  second match is 3px double and every other row is 1px solid in all three passes (the earlier bug is fixed);
  the screenshot reads clearly as pairs.
- **Archer results and exports:** headings such as "Ben - total score 330 - starting handicap 30 - to-date
  handicap 41.4"; downloaded files `leaderboard_20261003-214842.csv`, `archer-results_...csv` and
  `results_...pdf`, whose `Exported` column values (one per file) and PDF line "Exported 2026-10-03 21:48:47
  (local time)" equal the stamp in the file name; the CSV headers are the agreed ones; the PDF has both handicap
  headings (the leaderboard's "Starting handicap" heading wraps to two lines in its narrow column, a cosmetic
  point only).
- **Graph view:** the legend lists the two names only ("Dan", "Ben"), with no "(handicap" anywhere.
- **Simple setup:** no updating control at all, the same button text, and a tie in pass 1 brings the boxes up
  (0 before, 2 after).
Task 60's corrected double rules and task 65's toggle are verified by this walkthrough, so those tasks are
complete too.

## Feedback 6 summary (for anyone picking this up)
All of `Specification/feedback.md` "Feedback 6" is implemented (prd tasks 57-66, all `completed`):
- **Scoring pages:** no handicap beside an archer's name (labels, heading and chart legend are names only,
  Assumption 41); the This pass table gains a Handicap column (the handicap the pass score implies);
  percentiles gain decimal places until the pair's two texts differ (up to 20; a genuine tie such as both
  100% stays at one place); the tie-break boxes appear only when the percentile and score tie.
- **Results:** per-pass results use the same table as the match pages, with a thick double line between
  matches (a "Pass N" heading each); leaderboard and archer results show starting and to-date handicap (the
  to-date one is the handicap implied by the total over all arrows shot so far, equal to the full-round
  handicap after the last pass).
- **Exports:** every CSV and the PDF carry the date and time (file name, a final `Exported` CSV column, a line
  in the PDF) and both handicaps; the old CSV `Handicap` column is `Starting handicap`.
- **Stage 2:** the submit button reads "Continue to Stage 3".
- **Handicap moving average:** in advanced setup an "Update handicaps during matches" choice (default No)
  with `n_lookback` and Start weight (both default to the passes per archer); before each pass an archer's
  handicap is `(start_weight x entered + m x recent) / (start_weight + m)`, `m = min(n_lookback, passes
  shot)`, and it sets the distribution that pass is judged against; it is not displayed.
Decisions worth a second look, all in `Specification/AISpec.md` section 7 (Assumptions 41-50): **41** the
chart legend lost its handicaps too (restore the `legend` label in `h2h/chart_data.py` if wanted); **42** "both
100%" is read as a genuine tie, so a pair like 99.97 and 99.98 shows two places; **43** the tie boxes can only
appear after a tie is found on saving, so the scorer cannot pre-tick them; **44** "per pass handicap" is the
pass score's handicap, not the handicap in use for the pass; **46-47** the export stamp is local time and the
CSV carries it as a final column, and the to-date handicap is also on the pages and repeated per row in the
archer-results CSV; **49** the weighting formula and the `n_lookback` default (the feedback gives none), which
make the updating self-referential: an archer who improves faces a higher bar. A defect found by the browser
check and fixed: the double-rule CSS selector put the line on every row of a later match, not only its
first. Not touched: everything under "Future Plans - DO NOT IMPLEMENT YET" (nicer UI, maths explainer, user
guide, publication). Final suite: 886 tests passing.


## Feedback 7 - Legend handicap, per-pass starting handicap, default lookback

Scope: every item under `Specification/feedback.md`'s "Feedback 7" heading (prd tasks 67-72). Its list
numbers its items 1, 2, 2, 3; they are taken as four items (Assumption 55). `Specification/AISpec.md`
was updated first (sections 1, 5.2c, 5.3, 5.4a, 5.6 and Assumptions 51-55; Assumption 41 is partly
superseded), then `prd.json`.

Assumptions made (full text in `Specification/AISpec.md` section 7):
- **51** - the chart legend shows "Name (handicap H)" again, where H is the handicap the plotted curve is built
  from (the entered one as entered when handicaps are not updated, the current pass's one to one decimal
  place when they are); the heading and score-box labels stay names only.
- **52** - the default `n_lookback` is a fixed 4 (not "passes minus one"); the start weight's default is
  unchanged.
- **53** - when handicaps are updated, every table that shows a pass's handicap also shows a "Pass starting
  handicap" column (match page, Results page, Archer results page, archer-results CSV, PDF); with updating off
  the column is absent.
- **54** - confirmation that the plotted distributions change between passes (tests and a browser check), and
  the consequence that earlier passes' markers are drawn against the current curve.

### Task 70: Default n_lookback is 4 (complete)
`models.DEFAULT_N_LOOKBACK = 4` is what Stage 2's `n_lookback` input is pre-filled with (the Start weight
default stays `total_arrows // n_pass`: 3, 5 or 10 for 36, 60 or 120 arrows in 12-arrow passes). Nothing else
changed: the Event already caps the lookback at the passes an archer has shot (so 4 in a 36-arrow event simply
uses both earlier passes) and validation is unchanged. For a 60-arrow event of five 12-arrow passes the final
pass now has `m = 4`, every earlier pass, as the feedback wants (5 gave the same). Tests: the default-value
tests were migrated (4 for 36, 60 and 120 arrows; start weight 3, 5 and 10; the defaults follow the event size
after a new Stage 1), plus submitting the untouched defaults for 60 arrows stores 4 and 5, a custom lookback
still overrides and an invalid one is still rejected, and three model tests (the final pass of a 60-arrow event
uses all four earlier passes with weight (5 H0 + 4 H) / 9, a sixth pass with lookback 4 drops the first pass,
and in a 36-arrow event the 4 is capped at the 2 passes shot). Suite: 892 passed.

### Task 67: Chart legend shows each archer's handicap again (complete apart from the browser check)
`build_pair_chart_data` restored the `legend` string in each archer's payload entry: "Name (handicap H)", with
H the handicap the plotted curve is built from. With handicap updating off that is the entered handicap in the
Feedback 5 format (22.5 stays 22.5, 15.0 shows 15); with updating on it is `Event.handicap_for(archer)` for the
current pass to one decimal place, so the legend and the plotted curve always agree (Assumption 51). The
chart script labels each curve with that text (the marker lines are still out of the legend). The match
page's heading and score-box labels stay names only (Feedback 6). Tests: payload legends for entered handicaps
22.5, 15.0 and 7.25 and for the other archer, the updating case (the entered handicap to one decimal place
before any pass, the updated one afterwards and different), the chart script using the payload's legend text, and
the match page (graph view off: no handicap anywhere after the nav bar; graph view on: names-only heading and
labels, legends in the payload, and no "Name (handicap H)" in the page outside the payload). The earlier
names-only legend tests were replaced. Suite: 895 passed. The legend is checked in a real browser with the
rest of the Feedback 7 browser checks (tasks 71 and 72).

### Task 68: Pass starting handicap column in the match page and Results page tables (complete apart from the browser check)
`outputs.PassTableRow` gained `start_handicap` (the handicap the archer's distribution for that pass was
built from, `Event.handicap_for(archer, rotation)` to one decimal place, worked out rather than stored - it
depends only on earlier, fixed passes), and the shared `_pass_table.html` partial shows it as a "Pass starting
handicap" column between Percentile and Handicap whenever `event.update_handicaps` is on; with updating off the
partial is unchanged (Archer | Score | Percentile | Handicap | Winner). The match page's This pass table and the
Results page's per-pass tables both use it, so both get the column, and the Results page's match grouping and
double rules are untouched. Tests (8): with updating on, six headings on the match page and a pass-1 start of
the entered handicaps (30.0, 40.0) with a different pass-2 start for the archer whose pass 1 was poor; the Results
tables each showing their own pass's value, grouped by match; no column and no "Pass starting handicap" text
anywhere when updating is off; the shown value never changing after later passes or a correction to the current
pass; each row's recorded percentile equal to the one from the distribution of the shown handicap; and three
`pass_table_rows` unit tests (value filled for pairs, a bye row, and the entered handicap when updating is off).
Suite: 903 passed.

### Task 69: Pass starting handicap in the Archer results page, archer-results CSV and PDF (complete apart from the browser check)
`outputs.ArcherResultRow` gained `start_handicap` (`Event.handicap_for` for that pass) and `ArcherAverages`
gained its mean. When the event updates handicaps: the Archer results page's per-archer tables get a "Pass
starting handicap" column between Percentile and Handicap (one decimal place) and their Average row averages it;
the archer-results CSV gets a `Pass starting handicap` column between `Percentile (%)` and `Handicap of score`
(ten columns, each row's value the model's one-decimal text, the stamp unchanged in the last column); and the
PDF's per-archer tables and Average rows get the same column. With updating off all three are exactly as before
(five table columns, the previous nine CSV columns, no such text in the PDF), so the CSV's schema depends on the
event setting (Assumption 53). The leaderboard and its CSV, the to-date handicap and the stamp are unchanged.
Tests (9): the rows' values equal `handicap_for` for each pass with pass 1 equal to the entered handicap and pass
2 different, and the mean; the entered handicap with updating off; the page's headings and cells (six columns
with the label-spanning Average row showing the mean, five when off); the CSV header and values with updating on
(and exactly nine columns off, and the unchanged leaderboard CSV); the PDF text (the heading once per archer
table on, absent off) and its Average row ending with the mean start handicap then the mean handicap; and an
end-to-end route test over HTTP for an advanced updating event. Suite: 912 passed.

### Task 71: Confirm the plotted distributions change between passes when handicaps are updated (confirmed by tests; browser confirmation below)
Answer to Feedback 7 item 2: **yes.** The chart is built from `Event.distribution_for(archer)` for the current
pass, which uses `Event.handicap_for` for that pass, so with "Update handicaps during matches" on, an
archer's plotted curve is different in each pass after they have shot, and with it off it is the same in every
pass. This has been so since Feedback 6; Feedback 7 adds evidence. Five HTTP-level tests on an advanced
two-archer, three-pass event (fetching the chart payload embedded in the match page before each pass is
scored): with updating on, each archer's curve differs between pass 1, 2 and 3 on the scores both cover,
equals `Event.distribution_for(archer, that pass)` point by point, and Ann's pass-2 curve (after a poor pass 1)
sits to the left of her pass-1 curve; with updating off the curves are identical on shared scores; the legend
handicap (one decimal place) equals `Event.handicap_for` for the pass and the curve equals the distribution
built from it, so the legend and the plot cannot disagree; the pair-history page (`/event/pair/0/1`) also plots
the current pass's curve and its legend moves; and the payload carries markers for passes 1 and 2 against a
single curve built from pass 2's handicap. One detail the tests exposed: whole curves differ in length between
passes even with updating off, because the x-range grows to include every score shot so far (Feedback 5), so
"the curve changed" has to be judged on the scores both curves cover. **Worth knowing:** the vertical markers of
earlier passes (the "show previous passes" box) are drawn against the CURRENT pass's curve, not the curve each
was judged against (Assumption 54); I have not changed that, since it was not asked, but it can mislead when the
handicap has moved a lot. Suite: 917 passed. The real-browser reading of the curve datasets and legends in
successive passes is part of the Feedback 7 walkthrough (task 72).

### Task 72: Integration checks, browser walkthrough and docs for Feedback 7 (complete)
Two scenarios were added to `tests/test_integration.py` over the real routes (a 4-archer, 60-arrow advanced event
of five 12-arrow passes, the Stage 2 inputs left at whatever the page pre-fills): with updating on, the pre-filled
values are 4 and 5, the final pass's handicap for each archer is `(5 H0 + 4 H_recent) / 9` over all four earlier
passes, and the Results page's five per-pass tables, the Archer results page's four tables and Average rows, the
archer-results CSV, the PDF and the chart legend all show the pass starting handicaps that equal
`Event.handicap_for` for each pass; with updating off no "Pass starting handicap" appears in any table, the CSV
(nine columns) or the PDF and the legend shows the entered handicaps. I also mutation-checked the new tests:
removing the table cell, making the legend ignore updating, and changing the default lookback back to 5 each broke
4, 4 and 5 tests respectively (files restored). README.md was updated for the legend, the Pass starting handicap
column and the default `n_lookback` of 4. Suite: 919 passed.

Real-browser walkthrough (subagent, headless Edge 154 via Selenium, commit 9775646 exported with `git archive`,
port 5078, through the page's own forms and buttons): PASS on every step, no bugs, console clean (favicon 404 and
CDN tracking-prevention warnings only).
- **Default lookback:** after choosing Yes on a 60-arrow Stage 2 the two inputs read n lookback 4 and Start weight 5.
- **Confirmation (item 2) - the plotted distributions change between passes:** in a 5-pass event with
  Ann (handicap 30) under-shooting and Dan (handicap 55) over-shooting, the chart's curves moved every pass and
  in the expected direction (legend handicap, curve mean):

  | Pass | Ann | Dan |
  |---|---|---|
  | 1 | 30.0, 115.5 | 55.0, 99.5 |
  | 2 | 35.3, 113.2 | 52.1, 102.2 |
  | 3 | 38.9, 111.4 | 49.8, 104.1 |
  | 4 | 41.3, 110.0 | 47.8, 105.7 |
  | 5 | 43.0, 109.0 | 46.0, 107.0 |

  Within a pass the legend, mean and peak were identical after a reload and after saving the scores. With updating
  off (scenario 2) the legend read "Ann (handicap 30)" in every pass and Ann's curve mean was identical (115.51473);
  Dan's differed by 0.001 only because the chart's display window is shared by the pair and shifts with the
  opponent, not because of the handicap.
- **Legend (item 1):** every match page showed exactly two items "Name (handicap H)" (one decimal while updating,
  as entered when not).
- **Pass starting handicap (item 3):** the This pass table, the Results page's five pass tables (six headings), the
  Archer results tables (with an averaged cell, e.g. Ann's Average row 96.0, 0.1%, 37.7, 58.3) and the
  archer-results CSV (`...,Percentile (%),Pass starting handicap,Handicap of score,Exported`) all show the same
  values as the legend (Ann: 30.0, 35.3, 38.9, 41.3, 43.0); pass 5 fits `(5 x 30 + 61.9 + 60.2 + 58.4 + 56.5) / 9 =
  43.0`, i.e. all four earlier passes; the PDF has the column once per archer table (the raw text wraps it as "Pass
  starting / handicap"); the leaderboard and its CSV are unchanged; with updating off nothing of it appears on any of
  18 pages or in the exports.
- **Double rules:** still only on the first row of the second match (3px double; other rows 1px solid).
- **Markers:** ticking "Show previous passes' scores too" in pass 3 gave six markers drawn on the same current curve
  (Ann's curve mean unchanged by ticking), the behaviour noted in Assumption 54.
Tasks 67 and 71's browser confirmations are covered by this walkthrough, so those tasks are complete too.

## Feedback 7 summary (for anyone picking this up)
All of `Specification/feedback.md` "Feedback 7" is implemented (prd tasks 67-72, all `completed`):
1. **Legend handicap back:** the chart legend reads "Name (handicap H)" again, where H is the handicap the plotted
   curve is built from - as entered when handicaps are not updated, the current pass's (one decimal place) when they
   are. The heading and score-box labels stay names only.
2. **Confirmed: the plotted distributions change between passes** when handicaps are updated (and not otherwise),
   with five HTTP-level tests and the browser table above; the legend shows the change.
3. **Pass starting handicap:** when handicaps are updated, every table that shows a pass's handicap (the match page,
   the Results page's per-pass tables, the Archer results tables, the archer-results CSV and the PDF) also shows a
   "Pass starting handicap" column, the handicap that pass's distribution was built from; with updating off it is
   left out (so the CSV's columns depend on the setting).
4. **Default `n_lookback` is 4** (a fixed default; the start weight's stays the passes per archer).
Decisions worth a second look, all in `Specification/AISpec.md` section 7 (Assumptions 51-55): **51** the legend
shows the handicap the curve is built from (the current pass's updated one) rather than always the entered one;
**52** the default lookback is the fixed number 4, not "passes minus one" (the same for a 60-arrow event; a longer
one looks back over only its last four passes, a shorter one over all it has); **53** the new column is named "Pass
starting handicap" (the plain "Starting handicap" already means the entered one) and sits before "Handicap"; **54**
the confirmation, and a consequence you may want to know about: the markers of earlier passes are drawn against
the current pass's curve, not the curve each was judged against (I have not changed this); **55** the feedback
list's numbering (1, 2, 2, 3) is read as four items. Not touched: everything under "Future Plans - DO NOT
IMPLEMENT YET". Final suite: 919 tests passing.

## UI redesign planning - `UI-prd.json` created and section 8 gaps closed (2026-10-04)

Scope: `Specification/UI-prd.json` was created from `Specification/UISpec.md` section 8 (tasks UI-0 to UI-22,
with `phase`, `depends_on`, `gate`, `needs_review` and `completed` fields; `gate` only on UI-1, `needs_review`
on UI-9, UI-16 and UI-20). Reviewing it found twelve gaps or ambiguities in section 8. Each one was closed with an
assumption in both `UISpec.md` (new decisions D11-D18 in section 3, plus the affected sections) and
`UI-prd.json`. No code was changed and no implementation was started. `prd.json` is unchanged.

Assumptions made (decision numbers refer to `UISpec.md` section 3):
1. **UI-0 already partly done.** The `ui-redesign` branch and the `prototype-flask` tag already exist, so UI-0
   checks them and does not recreate them. "Docs present" means `UISpec.md`, `deploymentConstrains.md`,
   `AISpec.md` and `UI-prd.json`.
2. **Gate scope.** Every task after UI-1 depends on the gate, including the Python-only tasks UI-2 to UI-5
   (UISpec section 2 now says "before any further work").
3. **UI-1 tooling.** UI-1 creates only `web/package.json` (pinned `pyodide`) and `web/scripts/pyodide-gate/`
   (`scenario.py`, `run-gate.mjs`, committed `golden.json`), and the Vite scaffold moves to UI-6. The one
   `scenario.py` runs both natively and in Pyodide and drives the existing modules directly, because `bridge.py`
   does not exist yet.
4. **Draw function location (D17).** The draw moves to a new whitelisted module, `h2h/draw.py`, which both
   `state.py` and `bridge.py` import. The core modules stay untouched, the draw survives the retirement of
   `state.py` in UI-22, and UI-2 and UI-3 edit different files. UI-3 adds `tests/test_draw.py`. As a result,
   UI-6 now also depends on UI-3, and the bundle whitelist includes `draw.py`.
5. **Items with no owning task.** Each now has an owner:
   - Rename and `events:index` upkeep go in UI-8 (storage) and UI-9 (Home and header).
   - The corrupt-value recovery goes in UI-9.
   - The backup prompt on completion goes in UI-14: the completion alert has "Download backup" and a reminder,
     to meet deploymentConstrains 3, rule 4.
   - Two related gaps were also closed:
     - **D11:** no command set `status: complete`. `record_match` now sets it when `Event.is_complete`. The
       match route guard also allows `complete`, so final-pass matches stay editable as in the Flask app.
     - **D12:** document fields have owners. The storage layer sets `revision` and `updated_at`, the UI may
       change only `name`, and the bridge changes everything else.
   - **D13:** with several in-progress events, the Resume card shows the most recently updated one.
   - **D18:** the import size limit is 10 MB.
6. **Calculator fixtures.** UI-5 now includes `calculator` cases (indoor, indoor with compound, outdoor, one
   invalid input), and UI-10 checks against them.
7. **`markerLabelBoxes`.** No existing test uses it (it appears only in `h2h/static/match_chart.js`). UI-16
   writes new Vitest tests: labels do not overlap, sit beside their marker, and stay inside the chart area.
8. **Accessibility threshold.** The UI-19 scan (`@axe-core/playwright`) requires zero serious and zero critical
   violations.
9. **Phase 6 review ordering.** UI-20 depends on UI-19, so the Phase 6 review always covers both tasks. This is
   a phase-ordering dependency, not a code dependency.
10. **Deployment (UI-21).** UI-21 depends on UI-20, so it runs after the Phase 6 review. CI uses network access
    for Pyodide (D15: Pyodide comes from jsDelivr pinned `v314.0.7`, not self-hosted). The agent first verifies
    locally: the CI commands, and the production build served from a `/Handicapped-H2Hs/` sub-path. It then
    stops and asks the owner to push and merge, which the loop prompt forbids the agent to do itself.
11. **Retiring Flask (UI-22).** "Move or delete" becomes delete (the tag and git history keep the files). The
    files are named explicitly. In `test_handicap_calculator.py` only the Flask route tests go, and the pure
    lookup tests stay. Before each test file is deleted, the logbook must map it to the tests that cover its
    behaviours. UI-2's legacy-comparison tests in `test_bridge.py` are rewritten to build the reference `Event`
    directly.
12. **Open items in UISpec section 11.**
    - **D14:** completed events are kept until the user deletes them.
    - **D16:** `pyproject.toml` is unchanged and the lazy `fpdf` import is not part of this plan. UI-7 records
      the start-up time spent on fpdf2 so the owner can decide later.

Validation: `UI-prd.json` parses as JSON, every `depends_on` id exists, and every dependency points to an
earlier task in the file, so there are no cycles. The loop's "first eligible task in file order" rule therefore
follows file order.

## UI-0 - Baseline and docs (2026-10-04)

What changed: `.gitignore` gains `web/node_modules/`, `web/dist/` and `web/public/py/`. No application code
changed.

Verification:
- `git branch --show-current` prints `ui-redesign`; `git tag --list prototype-flask` prints `prototype-flask`
  (annotated tag on commit 6bfb59c, which is `main`'s head and an ancestor of `ui-redesign`). Both already
  existed, so neither was recreated.
- **Baseline: `uv run pytest` gives 919 passed, 0 failed (7.3 s), native Python 3.14.0.**
- `git check-ignore -v` matches `web/node_modules/x`, `web/dist/x` and `web/public/py/x` to the new rules and does
  not match `web/public/other.txt`, so other files under `web/public/` stay tracked.
- `Specification/UISpec.md`, `deploymentConstrains.md`, `AISpec.md` and `UI-prd.json` all exist.

Notes for future tasks: native Python is 3.14.0 and Pyodide v314.0.7 ships 3.14.2, so UI-1 compares across a
patch-version difference as well as the numpy difference. `/Prompts` is git-ignored (commit 6bfb59c), so
`Prompts/UILoopPrompt.md` is not in the repository even though `README.md` lists `Prompts/`; this is the owner's
choice and is left alone. `uv run` warns that the shell's `VIRTUAL_ENV` points elsewhere and uses the project
`.venv`, which is the intended behaviour.

## UI-1 - Pyodide compatibility gate (2026-10-04): PASSED

What changed (all new; no `h2h/` file touched):
- `web/package.json` (only `pyodide` pinned to `314.0.7`) and `web/package-lock.json`.
- `web/scripts/pyodide-gate/scenario.py`: runs natively (`uv run web/scripts/pyodide-gate/scenario.py` writes
  `golden.json`) and inside Pyodide (the runner imports it and calls `result_json`). It drives the existing modules
  directly: `rotation.build_schedule`, `models.Event`, `record_match` (with a tie-break, a score of 0 and a
  corrected score), `advance`, `outputs.pass_table_rows`, `leaderboard`, `archer_results`, pairwise results, both
  CSVs, the PDF, `chart_data.build_pair_chart_data`, and the calculator (`calculator_rounds`,
  `calculator_round`, `handicap_for_round_score`). It also captures the tie-break, final-pass advance and
  out-of-range score messages.
- `web/scripts/pyodide-gate/run-gate.mjs`: loads Pyodide 314.0.7 under Node, loads numpy and micropip,
  `micropip.install`s `archeryutils` and `fpdf2` at the versions recorded in `golden.json`, writes the seven
  whitelisted `h2h` modules into the Pyodide file system, runs the scenario, and compares with `golden.json`.
  It exits with 1 on any mismatch or a missing `%PDF-` header.
- `web/scripts/pyodide-gate/golden.json` (native output, committed).

Verification:
- `node web/scripts/pyodide-gate/run-gate.mjs` prints **GATE PASSED** and exits with 0:
  - Environments: native Python 3.14.0 / numpy 2.5.3 / win32; Pyodide Python 3.14.2 / numpy 2.4.6 / emscripten.
    Both have archeryutils 3.0.0 and fpdf2 2.8.9.
  - Every int, bool, string and None is equal and of the same type. **All 492 floats are bit-identical (largest
    relative difference 0)**, so there is no numeric drift from Pyodide's older numpy to record.
  - Both PDFs start with `%PDF-1.3` and have the same page count and drawn content as native.
  - Timings (Node 24.19.0, desktop, wheels cached): Pyodide loaded in 1.0 s; packages ready in 3.1 s; h2h modules
    imported in 1.4 s; scenario ran in 0.2 s; 5.6 s in total.
- The comparison was mutation-checked natively by feeding `compare_json` altered copies of the golden output:
  - Flagged: a float changed by a relative 1e-8, an int changed, an int turned into a float, a string changed,
    a list shortened and a changed PDF hash.
  - Not flagged: a float changed by 1e-10 (within tolerance) and a changed `environment` (not compared).
  - The PDF summary's decompressed stream contains the title and the export time, its hash changes when an
    archer's name changes, and it is the same on repeated runs.
- Regenerating `golden.json` natively gives a byte-identical file.
- `uv run pytest`: 919 passed. pytest does not collect anything under `web/`.

Assumptions:
1. **Two scripted 4-archer events instead of one.** One uses simple setup (shared 20 yd / 60 cm with an indoor
   Compound archer, a tie-break, a score of 0, a corrected score). The other uses advanced setup (four
   per-archer faces: 10 zone, 10 zone 6 ring, 5 zone, Worcester; 6-arrow passes; handicap updating on). One
   event cannot cover the simple and advanced paths, and the second costs almost nothing.
2. **The gate installs the exact native versions** (`archeryutils==3.0.0`, `fpdf2==2.8.9`, read from
   `golden.json`), so the comparison isolates Pyodide itself. The deployed app uses the loose bounds of UISpec
   4.3. Pyodide's own Pillow 12.2.0 and fonttools 4.62.1 differ from native (12.3.0, 4.66.1), but neither is
   used for a built-in-font PDF.
3. **The PDF is compared by summary, not raw bytes**: header, page count and SHA-256 of the decompressed
   streams. The raw bytes contain fpdf2's creation date and depend on the zlib build.
4. **The comparison runs in Python** (`scenario.compare_json`, inside Pyodide) so ints and floats stay
   distinct. Only JSON strings cross the JS/Python boundary.
5. **The modules are written with `pyodide.FS.writeFile`**, not unpacked from an archive. The result is the
   same; the hashed zip bundle arrives in UI-6.

Spec discrepancies:
- UISpec 8 says the scenario "prints one JSON result". In this design the native run writes `golden.json` and
  the Pyodide run returns its JSON to the runner, which prints the comparison report. Same outcome; no spec
  change proposed.

Notes for future tasks:
- The first run needs network access. Pyodide's own wheels (numpy, micropip, Pillow, fonttools) come from
  jsDelivr and are cached in `web/node_modules/pyodide` (git-ignored); archeryutils, fpdf2 and defusedxml come
  from PyPI on every run.
- Importing the h2h modules took 1.4 s in Pyodide, most likely archeryutils round data and fpdf2. UI-7 should
  measure the fpdf2 share (D16).
- deploymentConstrains 4, rule 2 asks for a README note pinning the Pyodide version. It belongs with the README
  rewrite (UI-22) or earlier if the owner prefers.

## UI-2 - Document and replay (2026-10-04)

What changed (new files only; no core module or existing test touched):
- `h2h/bridge.py` holds the schema-version-1 event document (described in the module docstring) and:
  - `schedule_for(setup)`, which rebuilds the schedule as `SessionState.start_stage1` does.
  - `rebuild_event(doc)`, the UISpec 5.3 replay: it builds the `Event` from `setup`, `archers` and
    `assignment`, records every stored match of each pass in match order, and advances past every pass before
    `current_pass`.
  - `validate_document(raw)`, which returns the `ok`/`error` envelope (code `validation`, message
    "Invalid event document: ..."). It checks the structure, types, ranges and stage consistency, drops unknown
    keys, then replays the scores through the core. The core's own messages therefore reject a score out of
    range, a tie with no closest archer, or an earlier pass left unscored. `status` must be `complete` exactly
    when `Event.is_complete` (D11).
  - The private envelope helpers `_ok`/`_error`, which UI-4 will reuse.
- `tests/test_bridge.py` (56 tests). It plays events through the legacy `SessionState` path (Stages 1-3 with a
  seeded draw, then `Event.record_match` and `advance`) and builds the document from the same inputs and draw. It
  then checks the replay after a JSON round trip: `Event.results`, the current pass, the archers, `is_complete`,
  the leaderboard and the archer results must all be identical. Scenarios:
  - a full simple event that includes a closest-to-the-middle tie;
  - a part-scored pass;
  - a corrected score;
  - five archers with byes sat out (sit-out schedule) and with byes shot;
  - advanced per-archer targets with updating on and off (every per-pass handicap is compared too).
  The validation tests cover valid documents at every stage (fresh, Stage 2, running, complete), returned
  unchanged and without mutating the input, plus cleaning and 41 malformed variants.

Verification:
- `uv run pytest tests/test_bridge.py`: 56 passed. `uv run pytest`: **975 passed** (919 + 56).
- Mutation check on `rebuild_event`. Each of these bugs fails at least one replay test:
  - ignoring `closest` (3 failed);
  - ignoring the assignment (7);
  - never using the sit-out schedule (1);
  - ignoring handicap updating (1);
  - replaying only the first match of each pass (7).
  The first version of the tests used draw seed 11, which shuffles 4 archers into the entry order, so the
  4-archer tests could not catch a dropped assignment (only 2 failed). The seed is now 4 (no archer keeps their
  place for 4 or 5 archers), and `_legacy` asserts that the draw is not the entry order.

Assumptions:
1. **Order of results within a pass.** The document keys scores by match index, not by the order they were
   saved in: JavaScript orders integer-like object keys numerically, so saving order could not survive anyway.
   The replay records each pass's matches in index order. If matches were saved out of order, `Event.results`
   holds the same results in a different order within a pass. No output depends on that order (outputs sort by
   pass, `match_results` by match order, pairwise results are sorted), and
   `test_saving_order_within_a_pass_changes_nothing_that_is_shown` checks it. Where matches were saved in index
   order, the results are identical lists, as UI-2 requires.
2. **Replay calls `advance()` instead of setting `current_rotation_index`** (UISpec 5.3 says set it, then
   advance). The effect is identical, and `advance` also checks that every earlier pass is fully scored.
3. **`setup.stage` is 0 to 3** (0 for a new event, 3 once Stage 3 is confirmed).
   - `status` is `setup` exactly while the stage is below 3.
   - Below stage 2, `archers` is empty, `assignment` null and handicap updating off. This mirrors
     `SessionState.start_stage1` clearing later stages.
   - Handicap updating needs advanced setup, as in `SessionState.start_stage2`, which stores the effective
     value.
4. **Strict types.** Counts, scores' keys, `face_cm` and `revision` must be JSON integers (not booleans);
   handicaps any finite number (normalised to float, since JSON from JavaScript turns 35.0 into 35); stored
   scores any number, with whole-number and range checks left to the core during the replay (normalised to int
   on success).
5. **Status consistency is rejected, not repaired.** `complete` without a complete event, or `running` with
   one, is a validation error rather than a silent fix. The only writer is the app itself, so a mismatch means
   corruption.
6. **No `(id, revision)` cache in `bridge.py`.** UISpec 5.1 forbids module-level mutable state there, so the
   performance cache of UISpec 5.3 belongs in the worker (UI-7) if it is needed.

Spec discrepancies: none beyond assumptions 1 and 2.

Notes for future tasks: UI-4 adds the commands to `bridge.py` and needs `apply_stage1` to reset `archers`,
`assignment`, updating and `stage` exactly as `validate_document` expects (assumption 3). New-document defaults:
stage 0, 4 archers, 60 arrows, 12 per pass, simple, byes shot, 20yd / 60 cm, updating off.

## UI-3 - Draw refactor (2026-10-04)

What changed:
- New `h2h/draw.py` (decision D17), with no Flask and no state. It holds:
  - `pairings_signature(schedule, assignment)`;
  - `draw_assignment(schedule, n_archers, rng, current=None)`, which returns the new assignment and prefers
    pairings that differ from `current`, up to `_MAX_REDRAW_ATTEMPTS` (50) tries;
  - the `_MAX_REDRAW_ATTEMPTS` constant.
  This is the code moved out of `SessionState`, unchanged.
- `h2h/state.py` (surgical, +10/-24 lines):
  - `redraw_pairings` now calls `draw_assignment(self.schedule, len(self.pending_archers), self.rng,
    self.assignment)`;
  - `_pairings_signature` stays as a one-line delegate, because `tests/test_state.py` calls it;
  - the now-unused `_MAX_REDRAW_ATTEMPTS` moved to `draw.py`;
  - docstrings updated.
- New `tests/test_draw.py` (54 tests) tests the function directly, so the draw stays covered after
  `test_state.py` is retired (UI-22). It checks:
  - the result is a permutation (2 to 11 archers, several seeds);
  - the first draw is one shuffle;
  - redraws change the pairings for 4 and 6 archers, 5 with byes shot and 5 sitting out (25 redraws each);
  - two archers stop after exactly 50 attempts with a valid draw;
  - the signature ignores the order within a pair but not who meets whom;
  - the same seed gives identical draws and redraws through `SessionState` and through `draw_assignment`
    (5 setups, 3 seeds);
  - `draw.py` imports neither Flask nor `state`.

Verification:
- `uv run pytest tests/test_draw.py`: 54 passed.
- `test_state.py`, `test_app.py`, `test_event_routes.py`, `test_integration.py` and `test_handicap_calculator.py`
  are unmodified (`git status` shows only `h2h/state.py` changed): 301 passed.
- `uv run pytest`: **1029 passed** (975 + 54).
- Behaviour unchanged: the pre-refactor `state.py` (from `git show HEAD`, loaded as a temporary module and then
  deleted) and the new one gave identical first draws, four redraws and the random source's state afterwards for
  1400 combinations (200 seeds; 2, 3, 4, 5, 7 and 12 archers; byes shot and sat out).
- Mutation check on `draw.py`. Two bugs fail tests: dropping the preference for new pairings (2 failed) and
  one extra attempt (1 failed). Ignoring the bye in the signature is not caught, and cannot be by any input: in a
  rotation everyone not in a pair has the bye or sits out, so equal pairs already mean an equal bye. That part of
  the signature is redundant (moved code, kept as it was), and the related test was renamed to say what it checks.

Assumptions: the function is named `draw_assignment` and the module constant keeps its original private name.
The bridge (UI-4) calls `draw_assignment(schedule_for(setup), n_archers, random.Random(seed), current)`.

Spec discrepancies: none.

## UI-4 - Bridge commands (2026-10-04)

What changed:
- `h2h/bridge.py` gains every command of UISpec 5.4, each returning the `ok`/`error` envelope:
  - setup: `options`, `new_document`, `apply_stage1`, `apply_stage2`, `redraw`, `pairings`, `start_event`;
  - scoring: `overview`, `match`, `record_match`, `advance`;
  - results: `results`, `archer_results`, `pair_chart`, `export`, `calculator`;
  - plus `validate_document` from UI-2.
  It also gains the error codes `tiebreak_required`, `state` and `internal`, and `call(command, payload_json)
  -> str`, the one JSON-text entry point the worker will use (UI-7). `call` refuses NaN and turns anything
  unexpected (an unknown command, bad arguments, a bug) into an `internal` envelope.
  No core module was touched. The draw uses `h2h.draw.draw_assignment` with `random.Random(seed)`.
- `tests/test_bridge.py` gains 86 command tests (142 in the file):
  - a happy path for every command;
  - the existing messages for Stage 1, Stage 2 (with `row`/`field`), scores, closest and the calculator;
  - `tiebreak_required` (nothing saved; then decided by the closest archer; the stored `closest` cleared when a
    re-save no longer ties);
  - 16 out-of-order `state` refusals, which leave the input unchanged;
  - D11 (`complete` on the last save of the final pass, kept on a re-save);
  - the display text checked against `outputs`/`exports`;
  - mutating commands return a new document, leave the input untouched, and keep `revision`/`updated_at`;
  - every command round-trips through `call` as JSON with `allow_nan=False`, with the called set equal to the
    UISpec 5.4 list;
  - `call` turns failures into `internal` envelopes.
- New `tests/test_bridge_ported.py` (138 tests). A subagent ported the logic-level assertions of
  `test_event_routes.py` and `test_integration.py`, and I reviewed the result. Each test names its source with
  a `# ports file::test` comment. Mapping of behaviour groups to ported tests, for UI-22:
  - Stage 1 validation and storage, shoot byes and schedule length, stage guards;
  - Stage 2 rows with row-numbered messages, advanced per-archer targets, the updating settings;
  - Stage 3 pairings, redraw and start;
  - overview and match view values (including byes, sit-outs and the percentile display rule);
  - saving and re-saving, the full tie-break flow, advancing;
  - per-archer maxima;
  - simple-setup targets (indoor Compound's reduced 10, outdoor, imperial);
  - whole events with byes shot and sat out;
  - the leaderboard, pairwise and pass tables;
  - archer results (a score of 0 gives "-", "bye", no completed pass);
  - the Pass starting handicap only when updating;
  - export file names, headers and content (PDF read with `pypdf`);
  - the chart payload (before and after scoring, earlier scores of a pair that has not met, curves and legends
    with and without updating).
  Not ported, because they belong to the UI: page rendering and form controls, form refilling, HTTP status
  codes, graph-view toggling, template, CSS and JS markup, reset and navigation links, and source scans of
  `app.py` and the templates. The calculator route tests are covered by `test_bridge.py`.

Verification:
- `uv run pytest`: **1253 passed** (1029 + 86 + 138). It was run three times without the ported file
  (1115, 1115, 1115) and twice with it. One run during the mutation checks had a single failure that never
  reproduced; it most likely overlapped with the subagent's concurrent test runs. Noted in case it reappears.
- `node web/scripts/pyodide-gate/run-gate.mjs` still prints GATE PASSED (the gate's modules are unchanged).
- Mutation check on the commands. Each of these bugs fails at least one test:
  - never setting `complete` (D11);
  - winner always the second archer;
  - `%.1f` for the entered handicap;
  - a wrong `field` (10 failed);
  - always storing `closest`;
  - converting the export time to the machine's time zone;
  - "next unscored match" including the match itself.
  The time-zone bug was missed at first because the test's `+01:00` offset equals this machine's BST, which
  made the conversion a no-op; the test now uses `+05:30`.
- Every function in `bridge.py` has a numpy-style docstring (checked by script).

Assumptions:
1. **`call(command, payload_json)` was added.** It is not in the UISpec 5.4 table, but it is the JSON-string
   boundary of UISpec 5.1 and the only place the `internal` code is produced. The worker (UI-7) calls only
   `call`.
2. **Parameter names** `new_document(event_id, now_iso)` and `calculator(kind, round_codename, compound, score)`
   replace `id` and `round`, which shadow Python built-ins (`round` is used inside the function). The JSON keys
   follow these names.
3. **Seeds:** `apply_stage2(doc, archers, updating, seed)` and `redraw(doc, seed)` take an integer seed from
   the browser, as the UI-4 task description says.
4. **Form values are read as the Flask routes read them** (text or numbers, converted the same way), so every
   message is the existing one. This includes Python's own `invalid literal for int() with base 10: 'abc'` for
   a non-numeric Stage 1 count, which Flask also showed. UI-11's number inputs should make it rare.
5. **Display values are strings formatted as the templates formatted them.** Examples: the entered handicap
   with `%g`, derived handicaps to one place or "-", "59.8%", "100 - 98", "<name> wins" or "Draw". Indices
   stay numbers, and `pair_chart` returns the raw chart payload, which Chart.js plots and the UI never
   reformats.
6. **What mutating commands return.** All return `{"document": new}`. `apply_stage1` adds
   `passes_per_archer` and `n_passes`, for the Stage 2 start-weight default and summary text. `record_match`
   adds the match view.
7. **`apply_stage2` error rows.** `row` is the 0-based row index, and the message keeps Flask's 1-based "Row
   n". `row` is null for the updating parameters. With several bad rows, the first problem in Flask's order is
   reported.
8. **`closest` is stored only when the pass was decided by it.** A re-save that no longer ties clears it.
   Replay is unaffected, because the core uses `closest` only on a tie.
9. **Redirects became errors.** Flask redirected for:
   - a match index outside the pass (now `validation`);
   - an event command before the start (now `state`, "The event has not started yet: confirm the pairings at
     Stage 3 first.");
   - setup commands after the start (now `state`, "The event has started, so its setup can no longer be
     changed.").
   Other stage refusals reuse `SessionState`'s `RuntimeError` messages. A refused advance (unscored pass, or
   the final pass) gives `state` with the core's message.
10. **`pair_chart` accepts any two different archers**, because the match view charts a pair before they first
    meet. Flask's pair-history page redirected for a pair who had not met. The Results UI (UI-17) should offer
    "View chart" only for rows of `results()["pairwise"]`.
11. **`export` uses the clock time of `now_iso` as written**, dropping any UTC offset rather than converting,
    because the exports say "(local time)". UI-18 must send the browser's local time, not `toISOString()`
    (which is UTC).
12. **A new event is named "New event"** (renamed by the UI, D12).

Behaviour differences from Flask (found by the porting; not proposed as spec changes):
- **Two archers named closest.** Flask refused two ticked boxes with "Tick only one archer as closest to the
  middle.". The bridge takes one archer, as UISpec 7.2 says ("choose exactly one"), so a list is refused with
  "The archer closest to the middle must be one of the two in this match." The ported test asserts this.
  - The subagent had first added a strict-xfail test asserting Flask's text. I removed it, because the
    difference is deliberate, and a strict xfail would read to later tasks as a known bug.
  - If you want Flask's exact message, the bridge can return it for a list of two in about three lines.
- **A missing Stage 1 field.** With no `n_archers` key, Flask showed the KeyError text "'n_archers'"; the bridge
  shows the int() message for an empty value. No test covered this before.

Notes for future tasks:
- **UI-11 / UI-12: derived values.** The Stage 1 "N passes per archer" line (optional) and the Stage 2
  start-weight default (passes per archer) must come from Python:
  - `apply_stage1` returns them on submit, but nothing returns them for a reloaded Stage 2 page, or live
    while Stage 1 is being edited;
  - the obvious fix is a small read-only command, or adding them to `pairings`/`options`. Decide in UI-11/12
    and log it; it is a presentation helper, not a rule change.
- **The "_bridge" text check.** `test_event_routes.py::test_no_leftover_reference_to_the_old_round_mode_form_in_the_app`
  forbids the text "_bridge" anywhere in `h2h/`. Avoid such names. UI-22 should move this check if it is still
  wanted.
- **`bridge.py` has not yet been imported inside Pyodide.** It is not in the UI-1 gate whitelist; UI-6 bundles
  it and UI-7 runs the fixtures through it there.

## UI-5 - Parity fixtures (2026-10-04)

What changed (tests only; no `h2h/` change):
- `tests/bridge_fixtures.py` is the generator. Each scenario drives an event through `bridge.call`, exactly as
  the browser will (JSON text in and out), with draw seed 4 (a redraw uses 5) and the fixed time
  `2026-10-04T15:30:12`. Every step is recorded as `{"command", "payload", "result"}`. Regenerate with
  `uv run python -m tests.bridge_fixtures`.
- `tests/fixtures/bridge/*.json`, eight files (about 780 kB):
  - `simple`: 4 archers, 3 passes, includes a tie;
  - `advanced`: per-archer 10 zone, 6 ring, 5 zone and Worcester faces;
  - `byes_shot` and `byes_sat_out`: 5 archers; the sat-out version uses the 3-pass sit-out schedule;
  - `handicap_updating`: 5 passes, lookback 4, start weight 5, with a score of 0;
  - `tie_break`: a refused tie, a closest archer outside the match, a decided tie, a re-save that clears it,
    and an unneeded closest archer;
  - `complete_event`: 5 passes, with refusals of every code along the way (not started, bad Stage 1, row 2
    handicap, unscored advance, out-of-range score, final-pass advance), completion, a re-save after
    completion and `validate_document`;
  - `calculator`: `options`, then indoor, indoor compound, outdoor and invalid input.
  Every event scenario ends with `results`, `archer_results`, one `pair_chart` and all three exports.
- `tests/test_bridge_fixtures.py` (13 tests):
  - each scenario regenerates to exactly the committed file (data and text);
  - no stale or missing files;
  - together the fixtures call all 17 commands and see the error codes `validation`, `tiebreak_required` and
    `state`;
  - each scenario contains what its name says;
  - the exports carry the fixed time;
  - the PDF summary ignores the creation time and unescapes text.

**One normalisation, which UI-7 and UI-18 must apply too.** A successful `export` of kind `results_pdf` has
its base64 `content` replaced by `pdf_summary(pdf)`:
`{"header": first 8 bytes, "pages": count of /Type /Page, "text": [every string drawn with Tj, in order]}`.
To compute the text:
- inflate each `stream ... endstream` (or keep it raw if it is not zlib);
- match `\(((?:\\.|[^\\)])*)\)\s*Tj`;
- unescape `\(`, `\)`, `\\` and `\r`;
- decode as Latin-1.
The raw PDF bytes cannot be compared: fpdf2 stamps its own creation time (`datetime.now`, UTC) in the info
dictionary, and compressed streams depend on the zlib build.

Verification:
- `uv run pytest tests/test_bridge_fixtures.py`: 13 passed. `uv run pytest`: **1266 passed**.
- Mutation check: changing derived handicaps to two decimal places in `bridge.py` failed 7 of the 13 tests (the
  six scenarios that show such handicaps, plus the text comparison); restored, no diff.

Assumptions:
1. **Each scenario is a complete event** ending in every output and export, so the fixture list's "final
   complete event" is `complete_event`, which adds the refusals and the after-completion re-save.
2. **Payloads are what a browser would send**: form values as text, the document from the previous step.
   Results are recorded after the JSON round trip of `call`.
3. **The calculator fixtures also hold `options`**, the round lists UI-10 needs.

Notes for future tasks: UI-7 replays every step's `command` and `payload` through the engine client and
compares with `result`: integers and strings exactly, floats within a relative 1e-9, and PDF results after the
normalisation above. Fixture files are LF; `read_text` handles a CRLF checkout.

Process note: UI-6 (web scaffold) was built by a subagent in parallel with UI-5, in `web/` only, because it
does not depend on UI-5. It is committed after UI-5, keeping file order.

## UI-6 - Web scaffold (2026-10-04)

Built by a subagent in parallel with UI-5 (in `web/` only); I reviewed the files and re-ran every check.

What changed:
- **Stack**, pinned exactly (`web/.npmrc` has `save-exact=true`; lockfile committed):
  - Vite 8.3.2, React 19.3.0, TypeScript 6.0.3, Mantine 9.6.3 (core, hooks, form, notifications, modals),
    react-router 8.4.0;
  - ESLint 10 (flat config, typescript-eslint, react-hooks, react-refresh) and Prettier 3.9 (print width 100);
  - Vitest 5 (jsdom, Mantine's test setup mocks) with Testing Library, Playwright 1.63 (Chromium), fflate.
  - Mantine's Vite setup came from mantine.dev: the Mantine MCP server indexes only components.
- **Files:**
  - `index.html` (lang en);
  - `vite.config.ts` with relative base `./` (deploymentConstrains 3, rule 7);
  - three TypeScript projects (app, node, test), all strict;
  - `src/main.tsx` (MantineProvider plus the core styles), placeholder `src/App.tsx`, `src/theme.ts`;
  - `src/env.d.ts`, `pyodide-requirements.txt`;
  - `tests/` (setup, a render helper, App test, bundle tests) and `e2e/smoke.spec.ts`.
  - The root `.gitignore` now also ignores `web/test-results/` and `web/playwright-report/`.
- **Scripts:** `dev`, `build` (Python bundle, then `tsc -b`, then `vite build`), `preview`, `typecheck`,
  `lint`, `format`, `format:check`, `test`, `e2e`, `gate` (the UI-1 gate).
- **Python bundle** (`scripts/build-py-bundle.mjs`):
  - It zips exactly the 9 whitelisted modules as `h2h/<module>` into `public/py/h2h-<hash>.zip`.
  - The hash is the first 12 hex characters of SHA-256 over names and LF-normalised contents. A CRLF Windows
    checkout and LF Linux CI therefore give byte-identical zips (also checked across four time zones).
  - Older bundles are removed.
  - `vite.config.ts` awaits the build and compiles the URL in as `__PY_BUNDLE__` ("py/h2h-<hash>.zip",
    relative to `index.html`). No runtime manifest can go stale. Current bundle: `h2h-74af6b56ce98.zip`, 45.6 kB.

Verification (I re-ran each after the subagent's clean `npm ci` run):
- `npm run build`, `typecheck`, `lint` and `format:check` all OK. Production JS is 263.5 kB (82.2 kB gzip),
  CSS 233.9 kB (34.2 kB gzip).
- `npm test`: 7 passed. The App renders its title. The bundle holds exactly the 9 modules and excludes decoy
  `app.py`, `state.py`, `templates/` and `static/`. The hash is stable, the same for CRLF and LF, and changes
  when a module changes. Old bundles are removed.
- `npm run e2e`: 1 passed. The production build is served under `/Handicapped-H2Hs/`, so relative URLs work on
  a sub-path.
- The UI-1 gate still passes.
- Screenshot reviewed (1440x900, light): the placeholder title and text, no console errors. A full screenshot
  matrix starts with the first real view (UI-9).

Assumptions:
1. **TypeScript 6.0.3 rather than 7.** typescript-eslint 8.71 requires `<6.1`, and Vite's react-ts template
   pins `~6.0`.
2. **MantineProvider lives in `main.tsx`.** Tests wrap components with `tests/render.tsx` in `env="test"`.
3. **Vitest runs `web/tests/**/*.test.{ts,tsx}`.** A Node-environment test opts in with
   `// @vitest-environment node`.
4. **`scripts/pyodide-gate/` is excluded from Prettier**, so the committed UI-1 gate files stay byte for byte.
5. **CI should use Node 24.** react-router 8.4 and Vitest 5 need Node 22.12 or later.

Spec discrepancies:
- **`404.html`.** UISpec 4.1 places it at the `web/` root, but Vite copies only `public/` into the build. The
  safest reading is `web/public/404.html` (served at the site root, as deploymentConstrains 3, rule 7 intends);
  UI-9 will do that.

Notes for future tasks:
- The worker must receive the bundle URL already resolved on the main thread
  (`new URL(__PY_BUNDLE__, document.baseURI)`), because a worker's relative fetch resolves against `assets/`.
- The dev server does not watch `h2h/`: restart it after a Python change.
- With TypeScript 6, global types must be listed in each tsconfig's `types`.

## UI-7 - Engine worker and client (2026-10-04)

What changed (`web/` only; no Python change):
- `src/engine/types.ts`: TypeScript mirror of the bridge's snake_case JSON (the envelope, the event document,
  every command's payload and result as a `Commands` table, so `call` is typed per command).
- `src/engine/host.ts`: the engine logic, independent of where it runs. It:
  - loads Pyodide, then numpy and micropip;
  - installs archeryutils, then fpdf2 (timed separately for D16);
  - unpacks the hashed bundle into `/home/pyodide/app` on `sys.path`;
  - answers each call with `h2h.bridge.call`, JSON text both ways.
  It reports progress (runtime, packages, pdf, app), then ready with timings, or fatal. It also holds
  `parseRequirements`, and the pinned `PYODIDE_VERSION` and `PYODIDE_CDN`.
- `src/engine/worker.ts`: the module Web Worker. It imports Pyodide's loader from jsDelivr v314.0.7 at run time
  (D15; the loader and its wasm always match), and takes the requirements from `pyodide-requirements.txt`
  (`?raw`).
- `src/engine/client.ts`: `EngineClient`, a typed `call(command, payload)` with request ids. It:
  - holds calls until the engine is ready;
  - times calls out (60 s) and engine start (180 s);
  - rejects with `EngineError` (`timeout`, `crashed` or `disposed`) when the engine crashes (worker `error`),
    reports a fatal error, or hangs, then replaces the worker on the next call or `start()` (the Retry
    button);
  - reports status (idle, loading with a stage, ready with timings, failed) to subscribers.
  `browserEngine.ts` creates the one app client and resolves `__PY_BUNDLE__` against `document.baseURI`;
  `useEngineStatus.ts` is a React hook over the status.
- `vite.config.ts`: `worker.format = "es"`. `.prettierrc.json`: `endOfLine: "auto"`, so `format:check` passes
  on a CRLF Windows checkout (autocrlf is on).
- Temporary placeholder `App.tsx`: starts the engine, shows its status, and once ready makes one `options`
  call and shows the bowstyles. UI-9's loading banner and shell replace it.
- Tests:
  - `tests/engine-client.test.ts`: 10 tests with scripted stand-in workers.
  - `tests/engine-parity.test.ts`: the real host in-process under Node Pyodide, every UI-5 fixture step sent
    through the client.
  - `tests/bridgeFixtures.ts`: the fixture loader, the TypeScript `pdfSummary` (fflate), `normaliseResult` and
    `compareJson` (integers, strings, booleans and null exact; other numbers within a relative 1e-9).
  - `tests/bridgeFixtures.test.ts`: 11 tests of the comparison rules.
  - `e2e/engine.spec.ts`: a real browser.
  - `e2e/screenshots.spec.ts`: the review screenshot harness. It is skipped unless `SCREENSHOT_DIR` is set;
    later tasks add their routes.

Verification:
- **Parity (Vitest, Node Pyodide 314.0.7):** all 8 fixtures reproduce step by step through the client. **698
  non-integer numbers compared, largest relative difference 0** (bit-identical to native, as in UI-1). The PDF
  summaries (header, pages, drawn text) match Python's.
- **Client (Vitest):**
  - several calls in flight each get the answer with their own id (answered out of order);
  - a timeout rejects and replaces the hung worker, and the next call succeeds on a new worker;
  - a crash rejects pending calls, and the next call restarts the engine and succeeds;
  - a fatal start (offline) fails the waiting call, and `start()` retries;
  - a start timeout, messages from a replaced worker ignored, dispose;
  - progress events: runtime, packages, pdf, app, ready (also checked with the real host).
- **Real browser (Playwright, Chromium, fresh context, production build under /Handicapped-H2Hs/):** the worker
  starts and answers `options` ("Bowstyles: Recurve, Compound, Barebow, Longbow."), with no page errors.
- `npm run typecheck`, `lint`, `build` OK; Prettier clean for these files; `vitest` 39 passed (5 files);
  `playwright` smoke and engine 2 passed.
- Screenshots (1440x900 and 390x844, light and dark) reviewed: the placeholder title, status "Engine ready in
  5.5 s" and the bowstyle line, wrapping cleanly at 390 px. Dark mode is not applied yet (the colour-scheme
  setting is UI-9, D8).

**Measurements (reported to the owner):**
- **First-load transfer: 12.1 MB in 23 requests**, slightly over the "about 11 MB" target. The largest
  downloads are pyodide.asm.wasm 3.44 MB, numpy 2.93 MB, python_stdlib.zip 2.51 MB, fonttools 1.12 MB, pillow
  1.03 MB, fpdf2 0.34 MB, pyodide.asm.mjs 0.26 MB and micropip 0.11 MB; the app JS/CSS, archeryutils and the
  45.6 kB bundle make up the rest.
- **Engine start (desktop, fast connection):** 9.7 s on the first run and 6.3 s on a second run, each with an
  empty browser cache, so the difference is CDN and network variation.
  - First run: Pyodide runtime 5.2 s, numpy, micropip and archeryutils 1.5 s, fpdf2 install and import 2.8 s,
    app bundle 0.2 s.
  - Under Node with cached packages: 3.6 s in total, of which fpdf2 is 1.7 s.
- **D16 (owner's decision):** fpdf2 and its dependencies (pillow, fonttools) are about 2.5 MB and 2.2-2.8 s of
  start-up. A lazy `fpdf` import plus installing fpdf2 on the first PDF export would bring the first load to
  about 9.6 MB, inside the target. The size and the share are now measured, as D16 asked.

Assumptions:
1. **Pyodide's loader is imported from the CDN at run time** (`import()` with `@vite-ignore`), not bundled from
   npm. The npm package is used for its types and for the Node tests only, which avoids Vite pre-bundling
   problems with Pyodide.
2. **A call timeout replaces the worker.** A Python call that never returns blocks the worker, so other calls
   in flight are rejected as `crashed`. The stored document is never involved.
3. **Calls wait for the engine** and get their timeout only once they are sent. Engine start has its own
   180 s limit, because a phone's first visit downloads about 12 MB.
4. **The engine test in `npm run e2e` downloads from jsDelivr and PyPI**, as CI will (D15).

Spec discrepancies: none.

## UI-8 - Storage layer (2026-10-04)

Built by a subagent in parallel with the end of UI-7 (only in `web/src/storage/`, its tests and the two new
packages). I reviewed the write path and re-ran the checks.

What changed:
- Packages: `idb` 8.0.3 (dependency) and `fake-indexeddb` 6.2.5 (devDependency), pinned exactly.
- `src/storage/migrations.ts`: database "handicapped-h2hs", version 1, one key-value store "keyval". Document
  schema migrations stay in Python.
- `src/storage/status.ts`: the observable storage status (idle, saving, saved with time, failed with reason
  "unavailable", "quota" or "error"), shaped for `useSyncExternalStore`.
- `src/storage/db.ts`, `EventStore`. Methods never throw; they return result objects.
  - `saveEvent(doc, expectedRevision | null, nowIso)` (D12). In one readwrite transaction it reads the stored
    document; returns a conflict, with the stored document, if its revision differs, the event was deleted or
    created elsewhere, or the stored value is corrupt; otherwise writes the whole document with
    `revision + 1` and `updated_at`, and updates `events:index`. Any error aborts the transaction, so the
    previous good document and index are kept.
  - `renameEvent` changes only `name`.
  - `deleteEvent` removes the event, its draft, its session route and its index entry in one transaction.
  - `loadEvent` returns found, missing, corrupt (with the raw value) or failed.
  - `listEvents` returns the index newest first, rebuilt from the `event:*` keys if it is missing or
    malformed; corrupt values are left out.
  - `importEvent` and the device records (`getValue`, `putValue`, `deleteValue`).
  - `navigator.storage.persist()` is called once, after the first successful write.
- `src/storage/autosave.ts`: drafts (get, set, delete), `DraftSaver` (500 ms debounce, flush, cancel), the
  session route per event, and settings (`color_scheme` light, dark or auto, default auto; `graph_view`
  default false; `last_event_id`) with defaults for missing or ill-typed fields.
- `src/storage/backup.ts`:
  - Export: one or all events as `{"format": "handicapped-h2hs-backup", "version": 1, "exported_at",
    "events"}`, with a file-name helper.
  - Import: files over 10 MB (D18) are refused before reading; non-JSON, a wrong format or a newer version are
    rejected. A backup envelope or a single event document is accepted.
  - Every event goes through the injected validator (in the app, `engine.call("validate_document")`) before
    anything is stored; a validator that throws stores nothing. Only valid events are stored; rejected ones
    are reported with the validator's message.
  - An existing id is never overwritten without the caller's explicit confirmation.

Verification:
- `npx vitest run tests/storage-*`: **42 passed**.
  - `storage-db` (17):
    - a stale revision, an id created elsewhere and an event deleted elsewhere are conflicts that write
      nothing;
    - a whole-document replace increments the revision and updates the index;
    - the index is rebuilt; rename changes only the name;
    - delete removes all four records;
    - nine kinds of corrupt value are reported without throwing;
    - a simulated quota failure (on the event put, and on the index put after the event was written, which
      checks the rollback) keeps the previous document and index and sets failed/quota, and the next good save
      clears it;
    - a generic error gives failed/error; no IndexedDB gives failed/unavailable, and a retry succeeds later.
  - `storage-autosave` (8): drafts, session and settings round trips; the debounced saver.
  - `storage-backup` (17): export and import identical; a real fixture document round trips; validation of
    mixed valid and invalid events; six whole-file rejections; 10 MB enforced before reading; a throwing
    validator; existing ids need confirmation; storage failure during import.
- `npx tsc -b`, `npx eslint src/storage tests` and Prettier: clean.
- Not tested here: old Safari private mode (it may report quota rather than unavailable). UI-20 covers storage
  failure end to end.

Assumptions:
1. **Revisions.** A new event is stored as `doc.revision + 1` (a `new_document` with revision 0 becomes 1);
   later saves use the stored revision + 1.
2. **Backup import keeps a new id's `revision` and `updated_at` exactly.** This is the one exception to D12,
   and it makes export followed by import identical. A confirmed overwrite gets
   `max(stored, imported) + 1` and the current time, so a tab still holding the old document sees a
   conflict.
3. **Corrupt-value detection is structural only** (object, integer `schema_version` and `revision`, `id`
   matching its key, a known `status`, object `setup`, string `name` and `updated_at`, numeric
   `setup.n_archers`). Full validation is `validate_document`. A corrupt value is never overwritten by a save,
   so its readable content can be exported first.
4. **The failure state ("NOT being saved") changes only on save, rename or an unavailable database.**
   Failures of drafts, settings, delete or import are returned to the caller, because "NOT being saved" would
   mislead there.
5. **`updateSettings` is a read followed by a write, not one transaction**, so two tabs changing settings at
   the same moment could lose one change. It is a device preference only.

Spec discrepancies: none.

## UI-9 - App shell (2026-10-04): complete, stopped for owner review

What changed (`web/` only):
- `src/main.tsx`:
  - starts the engine in the background, reads settings before the first render (no colour flash), and
    renders the providers: MantineProvider (`defaultColorScheme="auto"`, a colour-scheme manager stored in the
    IndexedDB `settings` record, D8), Services (engine and store), Settings, ModalsProvider, Notifications;
  - also loads the notifications CSS.
- `src/App.tsx`: the hash router (D2) with the UISpec 7.1 routes under the `Shell` layout. Unknown hashes go to
  `#/`, and `#/e/:id/results` goes to `leaderboard`.
- `src/app/`:
  - `services.tsx` (context for the engine and store);
  - `settings.tsx` (device settings written through to IndexedDB, plus the colour-scheme manager);
  - `currentEvent.tsx`, the event in the URL, or the last one opened. It:
    - commits changes write-before-show;
    - opens the two-tab conflict modal ("This event changed in another tab": Load latest / Overwrite with
      this tab);
    - after a storage failure, keeps the change in memory and shows the alert;
    - records the session route and `last_event_id`;
    - offers rename, delete and reload.
  - `guards.ts` (pure route guards);
  - `download.ts` (Blob plus `<a download>`).
- `src/components/`:
  - `Shell` (AppShell: 56 px header; 260 px navbar from `md`, burger drawer below it; content at most 1200 px);
  - `Header`: title, an event-name menu with Rename, Download backup and Delete event; the save indicator;
    the Graph view switch, shown once the event has started; and the colour scheme menu (light, dark,
    automatic);
  - `Navbar`: Home; the event's Setup (with progress), Current pass and Results, disabled with a tooltip until
    the event starts; Handicap calculator; About; and a footer line saying data stays in this browser;
  - `SaveIndicator`: "Saved HH:MM", "Saving..." or "Not saved", with `aria-live`;
  - `StorageFailureAlert`: the persistent red "This event is NOT being saved", with Download backup of the
    in-memory event;
  - `EngineBanner`: progress while Python loads (non-blocking), and a failure message with Retry and
    Reload;
  - `eventActions`: rename modal, delete confirmation naming the event, backup download;
  - `usePageTitle` (per-route `<title>`), and inline SVG icons (no icon package).
- `src/routes/`:
  - `Home`: New event (through the engine's `new_document`, stored, then Stage 1), Import backup (validated by
    the engine, with a replace confirmation for existing ids), the Resume card for the most recently updated
    in-progress event (D13; restores the session route), the saved-event cards (Open, Rename, Download backup,
    Delete), corrupt-value recovery cards (download what can be read, then delete), and an empty state;
  - `EventRoutes`: the event layout ("Event not found" with a link Home; corrupt-value recovery), the guard
    wrapper (redirect plus a notification), and placeholder views for the stages, the pass, a match, results
    and the calculator, naming the task that builds each;
  - `About`.
- `public/404.html`: a friendly page linking to `/Handicapped-H2Hs/`.
- Tests:
  - `tests/guards.test.ts` (12 tests);
  - `tests/App.test.tsx`, rewritten for the shell;
  - `e2e/seed.ts`, which seeds IndexedDB with real UI-5 fixture documents so shell tests need no engine;
  - `e2e/shell.spec.ts` (10 tests);
  - `e2e/engine.spec.ts`, now New event through the real engine;
  - `e2e/screenshots.spec.ts`, routes added;
  - `e2e/smoke.spec.ts`, new heading.

Verification:
- `npx tsc -b`, `eslint .`, `prettier --check .` and `npm run build`: clean. `npx vitest run`: 93 passed.
  `uv run pytest`: 1266 passed.
- Playwright (Chromium, production build under `/Handicapped-H2Hs/`): smoke plus shell, 12 passed. The engine
  test passed: New event goes through the real engine to Stage 1, Resume appears afterwards, and the first load
  was 12.2 MB. The shell tests cover:
  - a guarded route redirects (`setup/3` to `setup/2` with "Complete Stage 2 first."; `pass` before the start
    shows the not-started message);
  - an unknown id shows "Event not found" with a link Home; an unknown hash goes to `#/`; the empty state;
  - with two in-progress events, Resume shows the more recent and both are listed;
  - Resume after closing and reopening the tab restores the last route;
  - rename from Home and from the header shows in both places after a reload, with "Saved HH:MM";
  - a corrupt stored event offers download (`backup_<stamp>.json`) and delete while the other event still
    works;
  - delete needs confirmation in a modal naming the event (Keep it / Delete event);
  - navbar items not yet reachable are disabled;
  - `404.html` is served with its link.
- Screenshots: Home, Stage 2, Current pass, About and Event not found, each at 1440x900 and 390x844, light and
  dark, 20 in all. Home, pass, Stage 2 and About reviewed:
  - light and dark both apply;
  - the desktop navbar shows the event section and disabled items;
  - on phones the burger drawer and a truncated event name in the header work, cards stack in one column, and
    there is no horizontal scroll;
  - Graph view is shown only for a started event.
  - Cosmetic: the Delete button wraps onto its own line inside the event cards. Left for UI-19.
- A jsdom App test could not see Home's IndexedDB-driven empty state (fake-indexeddb under jsdom). That check
  lives in Playwright instead, against real IndexedDB.

Assumptions:
1. **Setup routes stay reachable after the start.** The UISpec 7.1 table says `setup/3` needs "not started",
   but 7.3 makes Stages 1-3 read-only summaries after confirmation, so the guard allows them and UI-11 to
   UI-13 lock editing. Pass, match and results need status running or complete.
2. **The navbar's event section shows the event in the URL, or else the last one opened.** The header's event
   menu and the Graph view switch appear only on event routes.
3. **After a storage failure the change is kept in memory and shown** (with the persistent alert and Download
   backup) rather than blocked, so a scorer in a private window can carry on and keep a backup. Creating a new
   event while storage is unavailable is refused with a notification; UI-20 covers storage-disabled mode end
   to end.
4. **The match index's range is checked by the bridge's `match` command in UI-15**; the guard checks only
   that it is a whole number.
5. **The colour scheme is stored in the IndexedDB `settings` record** through a custom Mantine manager, not
   Mantine's localStorage key (UISpec 6).
6. **Lint exemptions with reasons:** react-refresh in the context and action modules, and set-state-in-effect
   in the event loader and Home's refresh, both of which mirror IndexedDB.

Spec discrepancies:
- UISpec 7.1's `setup/3` guard ("not started") conflicts with 7.3's read-only summaries after the start;
  handled as in assumption 1.
- `404.html` lives in `web/public/` (see UI-6).

For the owner's review (UI-9 has `needs_review`), run from `web/`:
- `npm run build`, then `npm run preview -- --base /Handicapped-H2Hs/`, and open
  http://localhost:4173/Handicapped-H2Hs/ (or use `npm run dev`).
- Try New event, rename, delete, Download and Import backup, the colour scheme and resize to phone width.
- Stage, pass, results and calculator views are placeholders until UI-10 to UI-17.

## UI-9 owner review: decisions and the lazy PDF library (2026-10-04)

The owner reviewed UI-9 ("the skeleton looks good"; additions to follow after the core build) and decided:
1. **D16: load the PDF library only on a PDF export.** Done:
   - `h2h/exports.py` imports `fpdf` inside `results_pdf`, with a `TYPE_CHECKING` import for the annotation.
   - `web/src/engine/host.ts` no longer installs fpdf2 at start. The `pdf` load stage and `fpdf_ms` timing are
     removed. Before an `export` call with kind `results_pdf`, the host installs fpdf2 (pillow and fonttools
     come with it) once, caching the promise; after a failure a later export retries.
   - The engine banner now says "about 10 MB".
   - Verified:
     - pytest 1267 passed, including a new subprocess test that importing `h2h.bridge` does not import `fpdf`.
     - Vitest 93 passed. Under Node, Pillow and fonttools load only when the `results_pdf` fixture step runs,
       and parity holds.
     - Playwright: the engine test reports a **first load of 9.6 MB** (was 12.1-12.2 MB). It now asserts that
       no fpdf2, pillow or fonttools request is made before a PDF export. Shell and smoke tests: 12 passed.
   - Note for UI-15: the first PDF export waits for the install (about 2-3 s), so the Export PDF button needs
     a loading state.
2. **Setup pages are read-only after the start, until a reset.** This confirms UI-9 assumption 1, and UI-11 to
   UI-13 must lock editing. Multiple instances running in parallel are not supported.
3. **The "both archers closest" wording** may differ from Flask, as long as the UI makes clear that exactly one
   archer must be chosen as the winner. In practice this happens only when both archers shoot the pass's
   maximum score. UI-14 shows that message clearly.
4. **Stage 2's default start weight:** add a small read-only bridge command when UI-11/UI-12 need it.

## UI-10: Handicap calculator (2026-10-04)

What changed (all in `web/`):
- `src/engine/useBridgeQuery.ts`: a hook that runs a read-only bridge command and returns loading, ok (data)
  or error. It reruns when the payload changes (compared as JSON). Later views (pairings, overview, match,
  results) reuse it.
- `src/components/CalculatorForm.tsx`, with two parts:
  - `CalculatorForm`: round type (`SegmentedControl` Indoor / Outdoor), a searchable round `Select`, the
    compound `Checkbox` (indoor only, with the old page's explanation), a score `NumberInput` (numeric
    keypad, whole numbers, no negatives) and Calculate.
  - `CalculatorDrawer`, kept mounted so a typed calculation survives closing the drawer, for Stage 2 (D6).
  - The round lists and defaults come from `options().calculator`. The result is "Handicap: <text>", using
    the bridge's `text`. Bridge errors appear in a red `Alert`. Nothing is stored.
- `src/routes/Calculator.tsx`: the `#/calculator` view, replacing the placeholder.
- Tests:
  - `e2e/calculator.spec.ts`: 6 tests on one shared page, so the engine starts once;
  - `e2e/screenshots.spec.ts` gains the calculator route.

Verification:
- Playwright `calculator.spec.ts`: 6 passed.
  - The three valid fixture cases (indoor Portsmouth 550 is 41.4; compound 570 is 19.6; outdoor WA 720 70 m
    600 is 29.3) show "Handicap: <fixture text>".
  - Invalid input shows "Enter a valid score for the chosen round.".
  - The compound checkbox is visible for Indoor and absent for Outdoor.
  - The round list has 16 indoor and 76 outdoor options, with the fixture's first label.
- Shell and smoke tests 12 passed; Vitest 93 passed; `tsc -b`, eslint and prettier are clean; pytest 1267
  passed.
- Screenshots of the calculator at 1440x900 and 390x844, light and dark, reviewed:
  - the form sits in a bordered card with a maximum width of 560 px;
  - labels are visible and the checkbox description reads well;
  - on phones the form takes the full width with no horizontal scroll;
  - dark mode applies throughout.
  - Nothing to fix. Input font size on phones (16 px) is left to UI-19 with the other views.

Assumptions:
1. **The invalid-input test leaves the score empty, not "abc" as in the fixture.** The `NumberInput` refuses
   letters, and the bridge rejects an empty score with the same message.
2. **The calculator remembers one round per type**, so switching Indoor and Outdoor keeps each choice, as the
   old page did with its two lists.
3. **The score field allows only whole, non-negative numbers.** These are input conveniences only; any other
   rejection is the bridge's.

Notes for later tasks:
- UI-12 opens `CalculatorDrawer` from Stage 2.
- `options` waits for the engine. Stage 1 and 2 need its lists (distances, faces, bowstyles), so those forms
  show a loader until the engine is ready (UI-11).

## UI-11: Stage 1 (2026-10-04)

What changed (all in `web/`):
- `src/setup/SetupShell.tsx`: the setup shell, used by Stages 1 to 3.
  - A Mantine `Stepper` (Event, Archers, Pairings) whose steps can be clicked once reachable (the guard's
    rule). The descriptions are dropped below `sm` so the steps fit a phone.
  - A centred card at most 760 px wide, or the full width for Stage 2.
  - After the start, a notice: "The event has started, so its setup can no longer be changed...".
- `src/setup/Stage1.tsx`: Stage 1, with these fields and behaviours.
  - **Fields:**
    - number of archers and total arrows (`NumberInput`, numeric keypad, two columns on desktop);
    - arrows per pass (`Slider` over divisor indices, with marks and the value shown in the label);
    - Shoot byes? (`SegmentedControl` with the old explanation, shown only for an odd count of 3 or more);
    - setup mode (Simple / Advanced);
    - in Simple mode, distance (grouped, searchable `Select`) and face size from `options`; in Advanced mode
      the old note.
  - **Values** start from the draft, or else from the stored setup (the `new_document` defaults). Every change
    is saved as a draft after 500 ms.
  - **Continue:**
    - calls `apply_stage1` and commits (write before show);
    - discards the Stage 1 draft and opens Stage 2;
    - bridge errors appear in a red `Alert`;
    - it shows a loading state while the engine starts, and the selects show "Loading..." until `options`
      arrives. The number fields, slider and mode work meanwhile.
  - **Read-only after the start** (owner decision 2 of the UI-9 review): every field is `readOnly` or
    `disabled`, and there is no Continue.
- `src/setup/divisors.ts`: the old `stage1.html` script's rules as pure functions (`divisors`,
  `snapToDivisor`, `controlTotal`, `byesApply`). `src/setup/stage2Draft.ts`: Stage 2's draft shape and its
  values from a document.
- `src/app/useFormDraft.ts`: an event's draft is now a record with one entry per form (`stage1`, `stage2`,
  later `match:<pass>:<match>`) in the single `draft:<id>` value. The hook provides `save` (debounced),
  `discard` (removes only this form's entry) and `keep` (stores another form's entry unless it exists).
- `src/app/guards.ts`: `setupLocked(doc)`. `src/routes/EventRoutes.tsx`: `setup/1` renders Stage 1.
- `e2e/seed.ts`: `fixtureDoc` reads any scenario and the `new_document` step; `readStored` reads a key; `seed`
  now clears the database first, so tests sharing a page don't see each other's drafts.

Verification:
- Vitest 99 passed, including 6 new tests in `tests/divisors.test.ts` (divisors, `parseInt || 1`, keeping the
  preference, nearest divisor with ties to the smaller, returning to the preference, byes rule).
- Playwright `stage1.spec.ts`: 8 passed, on one page shared serially so the engine downloads stay cached.
  - **Snapping:** 60 then ArrowRight gives 15, back gives 12; 50 shows 10; 4 then 48 shows 12 again.
  - **Byes control:** shown for 3 and 5, hidden for 1, 2, 4 and 8.
  - **Modes:** Simple shows "20 yd" and "60 cm" with Metric and Imperial groups; Advanced hides both and shows
    the note.
  - **Draft:** survives a reload, read back from IndexedDB.
  - **Bridge messages:** "Need at least 2 archers, got 1." and "Arrows per pass (1) must evenly divide total
    arrows (0).".
  - **Valid submit:** stores stage 1 with the values, deletes the draft and opens Stage 2.
  - **Changing after Stage 2:** see assumption 2 below.
  - **Started event:** read-only.
- Shell, smoke, calculator and engine tests pass (27 in all); the first load is 9.7 MB. `tsc`, eslint and
  prettier are clean; pytest 1267 passed.
- Screenshots of Stage 1, and of Stage 1 read-only on a started event, at 1440x900 and 390x844, light and dark,
  reviewed. Fixed two things:
  - the phone Stepper was clipped ("Pairings" ran off the right edge): descriptions are now hidden below `sm`;
  - the read-only notice was a near-black box in dark mode: it is now blue.
  - Otherwise: two columns on desktop and one on phones, slider marks readable (all divisors labelled up to
    12 divisors, otherwise the ends only), dark mode correct.
  - Left for UI-19: the header's "Graph view" switch label wraps onto two lines at 390 px.

Assumptions:
1. **Continue with unchanged values moves to Stage 2 without calling `apply_stage1`.** That command clears
   Stages 2 and 3 (as `SessionState.start_stage1` did), so looking back at Stage 1 and pressing Continue would
   otherwise wipe the archers.
2. **Changed values after Stage 2 ask first.** A confirm modal says Stage 2's archers and the pairings will be
   cleared; on confirm, the stored archers are kept as Stage 2's draft (unless Stage 2 already has one), so
   nothing typed is lost. The modal is presentation only; the bridge still decides what is cleared.
3. **The slider labels every mark only when there are at most 12 divisors.** Otherwise only the ends are
   labelled, so marks don't overlap. The current value is always shown in the label.
4. **A total below 1 is treated as 1 by the control.** The old script's `parseInt || 1` gave an empty slider
   for a negative total. The bridge still rejects the value.
5. **No derived "passes per archer" summary line is shown before submit.** UISpec calls it "welcome", and
   `apply_stage1` returns `passes_per_archer` and `n_passes` only on submit; computing it in TypeScript would
   duplicate logic. A read-only bridge command could add it later if the owner wants one.

## UI-12: Stage 2 (2026-10-04)

What changed:
- **New bridge command `stage2_info(doc)`** (owner decision 4 of the UI-9 review). It is read-only and needs
  Stage 1; it still answers after the start, for the summary. It returns what the Flask route passed to the
  Stage 2 page:
  - `n_archers` and `setup_mode`;
  - the shared target's `distance_label`, `face_cm` and `indoor`, from `TargetSetup`;
  - `default_start_weight`, which is passes per archer (`total_arrows // n_pass`, as the route's
    `default_passes`);
  - `default_n_lookback`.
  - Python changes:
    - `h2h/bridge.py`: the command, registered in `_COMMANDS`;
    - `tests/test_bridge.py`: 2 new tests, and the every-command test calls it (its expected set is the 5.4
      commands plus `stage2_info`);
    - `tests/bridge_fixtures.py`: records it after `apply_stage1` in every scenario, so the fixtures still use
      every command. The fixtures were regenerated: insertions only, nothing else changed.
- `web/src/setup/Stage2.tsx`: the Stage 2 view.
  - **Layout:** a table with one row per archer (#, Name, Bowstyle, Handicap; Advanced adds Face type, Face
    size and Distance) in a `Table.ScrollContainer`, or one card per archer below `sm` (`useMatches`, so only
    one of them is rendered). The intro text matches the Flask page (in Simple mode it states the target and
    whether it counts as indoor). Enter in a name moves to the next row's name.
  - **Advanced mode:** an "Update handicaps during matches" No / Yes control, with the old explanation,
    reveals Lookback (default 4) and Start weight (default passes per archer from `stage2_info`). Untouched
    advanced fields take the Flask form's defaults (face type `10_zone`, 60 cm, 20 yd); a cleared select is
    sent empty, so the bridge rejects it.
  - **Errors:** the bridge message in a red `Alert`. The row named by the bridge's `row` is highlighted (light
    red background, red outline, `data-invalid`), and the field named by `field` gets the error style. Errors
    in the updating parameters mark those inputs.
  - **Calculator:** a "Handicap calculator" button opens the UI-10 drawer. The drawer is rendered outside the
    `<form>`: React events bubble through portals, so the calculator's submit would otherwise submit Stage 2.
  - **Continue:** calls `apply_stage2` with a seed from `crypto.getRandomValues`, commits, discards the draft
    and opens Stage 3. The draft is saved as the user types. The values start from the draft, else the stored
    archers, else empty rows, always one row per archer.
  - **Read-only after the start:** fields are read-only, there is no Continue and no calculator; "Back to
    Stage 1" stays.
- `web/src/setup/drawSeed.ts`, shared with Stage 3's Redraw. `web/src/engine/types.ts` gains `Stage2Info`.
  The `setup/2` route renders Stage 2.
- Tests: `web/e2e/stage2.spec.ts`, 8 tests on a shared page. `e2e/screenshots.spec.ts` seeds an advanced event
  and adds Stage 2 (simple, advanced, read-only).

Verification:
- pytest 1269 passed. After regenerating the fixtures and the bundle, Vitest 99 passed, including the
  Node-Pyodide parity run over all the fixture steps (now with `stage2_info`).
- Playwright `stage2.spec.ts`, 8 passed:
  - **Rejected submit:** row 3's handicap of 200 shows "Row 3: handicap must be between ... got 200.". Every
    typed name, bowstyle and handicap is still there, row 3 has `data-invalid` and its handicap is
    `aria-invalid`.
  - **Enter:** moves to the next name.
  - **Advanced mode:** clearing archer 2's face type, archer 3's face size or archer 4's distance is each
    refused with a "Row N:" message and that row highlighted.
  - **Updating parameters:** the control is absent in Simple mode; Lookback 4 and Start weight 3 (18 arrows /
    6) appear only for Yes.
  - **Layout:** a table at 1440 px and cards ("Archer 1" to "Archer 4") at 390 px.
  - **Draft:** survives a reload.
  - **Calculator drawer:** gives 41.4 for Portsmouth 550, and closing it keeps the typed archers without
    submitting Stage 2.
  - **Valid submit:** stores stage 2, the archers and a permutation assignment, deletes the draft and opens
    Stage 3.
- Shell, smoke, calculator and Stage 1 tests pass (34 in all). `tsc`, eslint and prettier are clean.
- Screenshots of Stage 2 simple, advanced and read-only at 1440x900 and 390x844, light and dark, reviewed:
  - the advanced table fits 1440 px without scrolling (the face-type select shows its full label);
  - phone cards stack with visible labels;
  - the read-only summary shows the stored archers;
  - dark mode is correct.
  - Noted, not changed: the read-only summary keeps the "Enter each of the 4 archers..." intro, since it also
    states the target. Phone input font size is left to UI-19.

Assumptions:
1. **Inputs in the desktop table are labelled by `aria-label`** ("Name, archer 1"), with the column header as
   the visible label. Cards use visible labels.
2. **Advanced defaults are not stored until submit:** an untouched field shows and sends the Flask default.
   A cleared field is stored as "" in the draft.
3. **No "Back to Stage 1" confirmation.** Going back loses nothing: Stage 2's draft stays, and Stage 1 asks
   before clearing archers (UI-11).

## UI-13: Stage 3 (2026-10-04)

What changed (all in `web/`):
- `src/setup/Stage3.tsx`: Stage 3, built from the bridge `pairings` command.
  - **Table:** Pass | Matches | Sitting out, using the Flask page's wording: "Ann vs Ben",
    "Ann (bye - shoots alone)", sitting-out names joined by ", " or "-". Only names are joined; nothing is
    computed.
  - **Redraw pairings:** calls `redraw` with a fresh `crypto.getRandomValues` seed and commits the new
    document. The table reloads from `pairings`, because the query reruns on the new revision.
  - **Confirm pairings and start event:** calls `start_event`, commits and opens `#/e/:id/pass`.
  - **Back to Stage 2:** a link, always shown.
  - **After the start:** a read-only summary ("The pairings for every pass, as drawn when the event
    started.") with no Redraw or Confirm. Together with UI-11 and UI-12, all three setup stages are read-only
    once the event has started.
- `src/routes/EventRoutes.tsx`: `setup/:stage` renders Stage 1, 2 or 3; the setup placeholders are gone.
- Tests: `e2e/stage3.spec.ts`, 5 tests on a shared page with a 240 s timeout for engine restarts after a
  reload. `e2e/screenshots.spec.ts` seeds a five-archer event with byes sat out and adds Stage 3 and Stage 3
  read-only.

Verification:
- Playwright `stage3.spec.ts`, 5 passed:
  - **Redraw:** changes the table text and the stored assignment.
  - **Reload:** shows the same draw.
  - **Byes:**
    - with byes shot, pass 1 shows "Ben vs Eve" and "Ann (bye - shoots alone)", with "-" sitting out;
    - with byes sat out, pass 3 shows "Ann vs Cat" with "Ben, Dan, Eve" sitting out (the fixture's
      `pairings` result).
  - **Back to Stage 2:** opens the editable form.
  - **Confirm:** stores status `running` and opens the pass overview. Stages 1 to 3 then show the read-only
    notice: the same pairings, no Redraw or Confirm, Stage 2's name read-only, and no Continue on Stages 1
    and 2.
- Whole Playwright suite apart from screenshots: 40 passed. Vitest 99 passed; pytest 1269 passed; `tsc`,
  eslint and prettier are clean.
- Screenshots of Stage 3 (five archers, byes sat out) and Stage 3 read-only at 1440x900 and 390x844, light and
  dark, reviewed:
  - the table fits 390 px without scrolling;
  - each match is on its own line within a pass;
  - on phones the buttons wrap onto two lines, with Confirm (primary) on its own line;
  - the dark-mode stripes are readable.
  - Nothing to fix.

Assumptions:
1. **"Back to Stage 2" stays after the start,** linking to the read-only summary, as do the Stepper's steps.
2. **There is no confirm modal before starting.** The button says what it does, and UISpec 7.3 asks for no
   modal here (D7's confirmation is for Advance).

## UI-14: Pass overview (2026-10-04)

What changed (all in `web/`):
- `src/scoring/PassOverview.tsx`: `#/e/:id/pass`, built from the bridge `overview` command.
  - **Heading:** "Pass N of M", with "12 arrows per pass. Open each match to enter its scores.", a `Progress`
    bar and "x of y matches scored".
  - **Desktop table:** Match | Score | Percentiles | Winner | Status | Actions.
    - Match is "Ann vs Ben", or "Ann (bye - no opponent, shoots alone)", as in `rotation.html`.
    - Score, percentiles and winner are the bridge's text, unchanged.
    - Status is a `Badge` ("Scored" / "Not scored"); Actions is "Enter scores" or "View / edit".
    - Clicking a row opens the match.
  - **Phones:** below `sm`, one card per match with the same values and a full-width action button.
  - **Sitting out:** "Sitting out this pass: ...".
  - **Advance to next pass:** disabled until the pass is complete, with the hint "Enter scores for every
    match in this pass first.". Clicking opens a confirm modal (D7): "Advance to pass N+1?", Advance / Stay
    on this pass. Confirming calls `advance` and commits.
  - **Final pass:** says "This is the final pass. Score every match to complete the event." until the stored
    status is `complete` (D11). It then shows the "The event is complete" alert with View results, the three
    downloads, Download backup and "This event is saved only in this browser. Download a backup to keep it
    safe.".
  - **"View results so far":** a link until the event is complete.
- `src/components/exports.ts` (`downloadExport`, `localIso`, `EXPORTS`) and `src/components/ExportButtons.tsx`.
  The completion alert's downloads already call the bridge `export` command, passing the browser's local time
  as `now_iso` and decoding the base64 PDF to bytes, then offer the file through the existing `downloadFile`
  (Blob and `<a download>`). UI-18 adds the Results menu and the download tests.
- `e2e/seed.ts`: `fixtureDoc("command@n")` picks the n-th such step (-1 for the last).
- Tests: `e2e/overview.spec.ts` (7 tests) and `tests/exports.test.ts` (1). `e2e/screenshots.spec.ts` gains a
  complete event.

Verification:
- Playwright `overview.spec.ts`, 7 passed:
  - **Advance before the pass is complete:** disabled with the hint at 0 and at 1 of 2 scored, enabled once
    pass 1 is complete.
  - **The modal:** Stay keeps pass 1 (`current_pass` 0 stored); Advance shows "Pass 2 of 3" with 0 of 2
    scored (`current_pass` 1 stored).
  - **Completion alert** on the final, complete pass: View results, the three downloads, Download backup and
    the reminder, and no Advance.
  - **Complete status:** a complete event is stored as `complete` and Home shows "Complete".
  - **Backup:** Download backup gives `backup_<stamp>.json` containing the event.
  - **Values:** the table's Match, Score, Percentiles and Winner equal the fixture's final `overview` output.
  - **Row click:** opens `pass/match/1`.
- Whole Playwright suite apart from screenshots: 47 passed. Vitest 100 passed; pytest 1269 passed; `tsc`,
  eslint and prettier are clean.
- Screenshots of the pass at the start and of a complete event at 1440x900 and 390x844, light and dark,
  reviewed. Fixed two things:
  - on phones the 6-column table scrolled sideways and hid Status and Actions, so phones now get match cards;
  - "View results so far" duplicated "View results" once the event was complete, so it is hidden then.
  - The completion alert reads well in both schemes (teal light variant).

Assumptions:
1. **Export downloads are wired here, not left as placeholders.** It is a thin call to the bridge, and the
   completion alert should work at the UI-16 review. UI-18 still owns the Results menu, the fixture comparison
   and the `pypdf` test.
2. **The "stored status becomes `complete` after the last match is saved" test lives in UI-15.** Saving needs
   the match view; here it is shown with the fixture's complete document (status `complete`, set by
   `record_match`, D11).
3. **Phones show match cards** instead of a sideways-scrolling table (UISpec 7.4: no horizontal scroll, and
   tables of more than five columns don't fit at 390 px).

## UI-15: Match view without chart (2026-10-04)

What changed (all in `web/`):
- `src/scoring/MatchPage.tsx`: `#/e/:id/pass/match/:i`, built from the bridge `match` command; saving calls
  `record_match`.
  - **Heading:** "Ann vs Ben", or "Ann - bye, no opponent", with "Pass N of M · Back to overview".
  - **Score boxes:** one per archer, labelled "<name> score (0-<max>)" with the archer's own maximum. No
    handicap is shown; the first box is autofocused; the numeric keypad is used; Enter saves. The box does
    not filter values: decimals, negatives and out-of-range numbers go to the bridge, which answers with its
    messages.
  - **Tie-break** (owner decision 3 of the UI-9 review):
    - a `Radio.Group` "Tie-break: closest to the middle", so exactly one archer can be chosen, explained as
      "Choose that one archer: they win the pass";
    - shown only after a `tiebreak_required` answer (yellow `Alert` with the bridge message, typed scores
      kept) or when the saved result was decided by it, with that archer chosen;
    - `closest` is sent only while the control is shown;
    - the "Tick only one archer" case can't happen with radios.
  - **After a save:**
    - an inline "Scores saved." with "Next unscored match" (from the view's `next_unscored_match`) and "Back
      to overview";
    - "Save scores" becomes "Save changed scores", with the old page's note about replacing scores;
    - the "This pass" table, with "Percentile and score were tied; decided by closest to the middle." when it
      applies.
  - **Layout:** two columns from `md`. The right column shows a muted hint when Graph view is off, and a
    placeholder panel when it is on (the chart is UI-16). A bye match is single-column with one box, no
    winner, no chart column and the old explanation.
  - **Drafts:** typed values are saved as the draft entry `match:<pass>:<match>`, which is discarded after a
    successful save. Matches on the final pass stay editable after completion (D11).
- `src/scoring/PassTable.tsx`: the pass table (`_pass_table.html`): one `tbody` per match with a thick double
  line between matches, and "Pass starting handicap" only when updating is on. It uses compact spacing, so 5
  columns fit at 390 px. The Results Passes tab (UI-17) will reuse it.
- `src/engine/useBridgeQuery.ts`: an optional `keepPrevious`, so a save that makes the `match` query rerun
  doesn't unmount the form. The match page accepts a kept answer only if it is for the same match index: the
  first version showed match 0's form under match 1 after "Next unscored match", which the test caught.
- `e2e/seed.ts`: `fixtureSteps(scenario, command?)`. `e2e/engine.spec.ts`: the transfer counter ignores
  requests that finish after the page closed; this race showed up once as a failure.
- The serial engine specs (calculator, Stage 1, Stage 2) now use a 240 s timeout like the later ones: under
  parallel load, engine start exceeded the 30 s default once.
- Tests: `e2e/match.spec.ts`, 13 tests; screenshots of a new match and a saved match.

Verification:
- Playwright `match.spec.ts`, 13 passed, on the `tie_break` fixture's two equal archers.
  - **Tie-break scenarios** (as in `test_event_routes.py`):
    - no control on a fresh match or one saved by score;
    - a tie without a choice is refused with the bridge message, the typed 90 and 90 are kept, the control
      appears with nothing chosen, and nothing is stored;
    - choosing Ann saves the match: winners No / Yes, the decided note shown, Ann still chosen after a reload,
      and the overview's winner is Ann;
    - editing a closest-decided match to untied scores drops the note and the control;
    - a refused re-save into a tie keeps the stored 100 / 60 and shows the control.
  - **Invalid scores:** 999 gives "Score must be between 0 and 120..."; 90.5 gives "Score must be a whole
    number, got 90.5.".
  - **Labels** are exactly "Ben score (0-120)" and "Ann score (0-120)", with no "handicap" text in the form.
  - **Bye:** one input, winner "-", no chart column, no chart panel even with Graph view on.
  - **Draft:** survives a reload.
  - **Persistence:** saved scores survive closing the tab and opening a new one.
  - **Completion:** saving the last match of the final pass stores status `complete`, and Home shows
    "Complete" (moved here from UI-14). A final-pass match of a complete event can be edited and saved, and
    the status stays `complete`.
  - **This pass table** equals the `record_match` result's rows exactly; "Next unscored match" opens match 1
    with an empty form.
- Whole Playwright suite apart from screenshots: 60 passed, twice in a row; the first load is 9.7 MB. Vitest
  100 passed; pytest 1269 passed; `tsc`, eslint and prettier are clean.
- Screenshots of a new match and a saved match at 1440x900 and 390x844, light and dark, reviewed:
  - desktop two-column layout with the Graph view hint on the right;
  - on phones the hint sits below the table.
  - Fixed: the 5-column This pass table scrolled sideways at 390 px; it is now compact and fits.

Assumptions:
1. **The tie-break is a radio pair, not two checkboxes.** UISpec 7.2 says "choose exactly one", and the owner
   only requires that a single winner is clearly chosen. The bridge's "Tick ... then save again" wording
   still appears in the alert.
2. **The score box does not stop decimals or negatives,** so the bridge's messages are what the user sees
   (UISpec: the UI never validates rules itself). Mantine's `NumberInput` still refuses letters.
3. **Graph view on shows a placeholder panel** until UI-16 adds the chart.

## UI-16: Chart (2026-10-04)

What changed (all in `web/`):
- `package.json`: `chart.js` 4.5.1, pinned exactly and installed from npm (D9). It is tree-shaken: only the
  line controller, line and point elements, linear scale, filler, legend and tooltip are registered. The app
  bundle is 877 kB (277 kB gzip), including Mantine and React.
- `src/chart/chartSetup.ts`: the port of `h2h/static/match_chart.js`.
  - `pairDatasets(data, all, colors)`: both curves (legend from the payload's `legend`) and one dashed marker
    per score shot; only the current pass, or every pass with `all`.
  - `nearestCurveX`: the custom interaction mode, with the original reasoning kept in its doc comment.
  - `drawMarkerLabels` (the `markerLabels` plugin's `afterDatasetsDraw`): the same placement rules. Rotated
    "P<n>" labels; the first archer prefers the left and the second the right; a side is avoided if it falls
    outside the plot or crosses another marker line; an overlapping label moves down. The boxes are kept on
    `chart.markerLabelBoxes`, and mirrored to the canvas's `data-marker-labels` attribute for browser tests.
  - The only change from the old code: the left or right preference is keyed to the dataset's archer ("a" or
    "b") rather than to its colour, since colours now follow the theme. The behaviour is the same.
- `src/chart/MatchChart.tsx`:
  - `MatchChart` draws the `pair_chart` payload with Chart.js. It is responsive (aspect ratio 1.6) and
    redraws when the markers or the colour scheme change. Series colours: the Flask blue `#4c72b0` and red
    `#c44e52` in light mode, lighter `#7a9fdc` and `#e2777a` in dark mode. Axis and grid colours follow the
    scheme.
  - `PairChartPanel` has the "Score distributions" heading, the "Show previous passes' scores too" checkbox,
    the chart (data only from the bridge `pair_chart`) and "How the winner is decided" in a collapsible
    `Accordion` (the old explanation). UI-17 will reuse it in the Pairwise modal.
- `src/scoring/MatchPage.tsx`: the right column shows `PairChartPanel` when Graph view is on, or the muted
  hint when it is off. On phones it sits below the inputs. A bye match has no chart.
- Tests: `tests/chart.test.ts` (9 Vitest tests), `e2e/chart.spec.ts` (3), and a chart screenshot with Graph
  view on and every pass shown.
  - The stage 2 draft test and the match tests now wait up to 240 s after a reload, since the engine restarts
    and took longer than 5 s once under parallel load.

Verification:
- Vitest 109 passed. `tests/chart.test.ts` drives the label plugin on a stand-in chart (jsdom has no canvas)
  and checks `chart.markerLabelBoxes`:
  - two markers one score apart, in both orders: no overlap, each label 3 px beside its own line, neither
    crossing the other line, all inside the plot;
  - equal scores: the first archer's label on the left, the second's on the right;
  - markers at either edge put their label on the inside;
  - eight clustered markers stack without overlapping and stay inside;
  - curves and hidden markers are ignored.
  - `pairDatasets` over every `pair_chart` payload in the UI-5 fixtures plots the payload as it is (curves are
    the payload arrays themselves, legends, marker x equal to the scores, "P<n>", marker height `y_max`) and
    marks only the current pass unless asked.
- Code inspection: the chart receives `PairChart` only from `useBridgeQuery("pair_chart", ...)`. TypeScript
  only builds Chart.js datasets and pixel positions for labels; there are no statistics in TypeScript.
- Playwright: whole suite apart from screenshots, 63 passed, twice in a row. `chart.spec.ts`:
  - Graph view on shows the chart and off shows the hint;
  - the previous-passes checkbox changes the labels from P2, P2 to P1, P1, P2, P2 and back;
  - the explanation opens.
  - `match.spec.ts` already shows a bye has no chart, with Graph view on.
- pytest 1269 passed; `tsc`, eslint and prettier are clean.
- Visual check of the chart screenshots at 1440x900 and 390x844, light and dark (Cat, handicap 50, against
  Ben, handicap 20, all passes shown):
  - the two series are clearly distinct in both schemes, and the legend names each archer with the handicap;
  - labels sit beside their lines inside the plot;
  - axes are readable on dark;
  - on phones the chart sits below the table at full width.
  - An earlier sample with two archers of equal handicap drew identical curves (red under blue). That is the
    data, not a fault; equal scores then put the two labels either side of the shared line, as intended.

Assumptions:
1. **The label tests drive the plugin on a stand-in chart.** Vitest under jsdom cannot create a real Chart.js
   canvas, so the stand-in provides `chartArea`, `scales.x`, `ctx.measureText` (7 px per character) and the
   datasets. The real chart's boxes are also checked in the browser through `data-marker-labels`.
2. **Dark-mode series colours are lighter tints of the same blue and red,** so they read on a dark background
   and the two archers stay distinguishable.
3. **The axis range is the payload's `x_min` and `x_max`,** which `chart_data` already widens to include every
   marker, as the Flask chart did.

## 2026-10-04 Owner review of UI-10 to UI-16 and spec update

The owner accepted every assumption in the UI-16 report and asked for the spec to be updated to match their
UI-9 review decisions. Changes to `Specification/UISpec.md`, made at the owner's request:
- D16 and section 4.3: the `fpdf` import is lazy and fpdf2 is installed on the first PDF export; first load is
  about 9.7 MB. The closing rules (section 12) say the same.
- Section 5.4: a `stage2_info(doc)` row (read-only Stage 2 defaults, added in UI-12).
- Section 6, rule 2: running the same event in several tabs at once is not supported; the conflict modal is
  a safety net only.
Already in the spec and unchanged: setup is read-only after the start (7.3, Stage 3) and the tie-break picks
exactly one archer (7.1, Match page).

## UI-17: Results tabs (2026-10-04)

What changed:
- `web/src/results/Results.tsx`: `ResultsView` at `#/e/:id/results/:tab` with Mantine `Tabs` (Leaderboard,
  Pairwise, Passes, Archers); changing tab changes the hash route. Data from the bridge `results` and
  `archer_results`, shown as the bridge's text.
  - Header: "Event results", then "Event complete." or a "Continue scoring (pass n of N)" link, and a
    Download `Menu`.
  - Leaderboard: the Flask explanation with completed passes, and the six-column table.
  - Pairwise: the Flask text and table; with Graph view on, a "View chart" button per row opens the UI-16
    `PairChartPanel` in a `Modal`. "No pairs have shared a rotation yet." when empty.
  - Passes: an `Accordion` with one item per pass in `results.passes`, the latest open; each uses `PassTable`
    (thick double line between matches). "No pass has been scored yet." when empty.
  - Archers: the Flask explanation, the "No pass has been completed yet..." text when no pass is complete,
    one `Card` per archer (name, then "Total score - starting handicap - to-date handicap"), and the passes
    table with a bold Average row, or "No completed pass for <name> yet."
  - Page titles "Results: <tab>".
- `web/src/components/ExportButtons.tsx`: `DownloadMenu` (the three exports, through the existing
  `downloadExport`). UI-18 adds the download tests.
- `web/src/routes/EventRoutes.tsx`: the results route renders `ResultsView`; the now-unused `Placeholder`
  is removed (every view is built).
- Tables at phone width: minimum widths lowered so headers wrap instead of forcing a scroll
  (`PassTable` too).
- Tests: `web/e2e/results.spec.ts` (6); results routes added to `e2e/screenshots.spec.ts` (with an
  `openChart` flag and a short wait so the modal is captured after it fades in).

Verification:
- Playwright `results.spec.ts`, 6 passed:
  - simple and handicap_updating scenarios: every cell of every tab (leaderboard, pairwise, every pass table,
    every archer table with its Average row, archer headings, captions) equals the recorded bridge
    `results` / `archer_results` output exactly; the handicap_updating run covers the "Pass starting
    handicap" column;
  - each tab opens from its hash route, selected, with its page title;
  - the Passes tab opens the latest pass only, and an earlier one opens on click;
  - "View chart" is absent with Graph view off, one per row with it on, and opens the chart for that pair
    in a dialog that closes with Escape;
  - before any completed pass the Archers tab shows the "No pass has been completed yet..." text, and Passes
    says no pass has been scored.
- Code inspection: the results components only place bridge strings in cells; there is no number
  formatting or statistics in TypeScript (the only numbers interpolated are counts the bridge returns,
  `completed_passes`, `n_passes`, `current_pass_number`).
- Full Playwright suite apart from screenshots: 69 passed. Vitest 109 passed. pytest 1269 passed. `tsc`,
  eslint and prettier clean.
- Screenshots reviewed at 1440x900 and 390x844, light and dark, for every tab, the pairwise chart modal,
  and the Archers tab before any completed pass:
  - desktop: the tabs fill the width, tables are readable, the modal chart is clear in dark mode;
  - fixed: a second Download button on the Leaderboard tab duplicated the header's; now only the header has
    it;
  - fixed: the modal screenshot was taken mid-fade (screenshot spec now waits);
  - fixed in part: tables forced sideways scroll on phones through fixed minimum widths; with those lowered
    the headers wrap, but the five-column pass and archer tables still overflow by about 20 px at 390 px.
    UI-19 has a test for exactly this and will fix it (smaller spacing or font on phones).

Assumptions:
1. **One Download menu, in the view header,** rather than also on the Leaderboard tab (UISpec 7.3 lists
   both; the leaderboard is the default tab, so they appeared side by side).
2. **The archer heading splits the Flask single line** into the name as a heading and "Total score ... -
   starting handicap ... - to-date handicap ..." below it; the values are unchanged.
3. **Passes tab items are the passes the bridge returns** in `results.passes` (the passes with scores).

## UI-18: Exports (2026-10-04)

What changed:
- The downloads were already wired: the completion alert's buttons (UI-14) and the Results Download menu
  (UI-17) both call `downloadExport`, which sends `export` with `now_iso` from the browser clock
  (`localIso`, local time without an offset), decodes base64 PDF bytes, and downloads through a `Blob` and a
  temporary `<a download>` link (`src/app/download.ts`). No UI code changed in this task.
- `web/e2e/exports.spec.ts` (7 tests): each of the three files from the Results Download menu and from the
  completion alert. The page clock is fixed (`page.clock.setFixedTime`) at the fixtures' export time,
  2026-10-04 15:30:12 local, so the file name and contents must equal the UI-5 `export` fixture exactly:
  - CSVs: name and text identical;
  - PDF: starts with `%PDF-`, and its `pdfSummary` (header, page count, every text line, the same
    normalisation as the fixtures) equals the fixture's.
- `tests/test_bridge.py::test_pdf_export_opens_with_pypdf_and_holds_the_report`: pypdf opens the bridge's
  PDF; its extracted text equals that of `exports.results_pdf` for the same event and time, and contains the
  title, "Exported 2026-10-04 15:30:12", every leaderboard name and every archer heading.

Verification:
- Playwright `exports.spec.ts` 7 passed (the first PDF also exercises the lazy fpdf2 install, D16); full
  Playwright suite apart from screenshots 76 passed.
- pytest 1270 passed; Vitest 109 passed; `tsc`, eslint and prettier clean.
- No screenshots: nothing the user sees changed.

Assumptions:
1. **Fixing the page clock** makes the comparison exact rather than "apart from the timestamp"; the
   timestamp itself is then checked too.

## UI-19: Responsive and accessibility pass (2026-10-04)

What changed:
- Tooling:
  - `@axe-core/playwright` 4.13.0, pinned, added as a web dev dependency (`web/package.json` only; no
    `pyproject.toml` change);
  - Playwright projects `webkit` (Desktop Safari) and `mobile` (iPhone 13: WebKit, touch, 390 px) beside
    `chromium`.
- `web/e2e/routes.ts`: the 22 review routes (with expected page titles) and `openRoute`, shared by the
  screenshots and the new checks. `openRoute` now waits for the app shell before waiting for the engine
  banner to go: the old order could pass before the banner had appeared (seen on WebKit).
- `web/e2e/a11y.spec.ts`: per route, loaded once:
  - the page title;
  - every number field has `inputMode` numeric or decimal;
  - an axe scan in light and in dark with zero serious or critical violations;
  - on desktop projects, no page overflow at 1440, 1280, 768 and 390 px, and every table of at most five
    columns fits its container at 390 px;
  - on the mobile project, no page overflow, every interactive target at least 44 px tall (a checkbox,
    radio or switch measured by its label row; links inside a sentence exempt) and input text at least
    16 px.
- Fixes in the app:
  - `src/theme.ts`, for contrast:
    - primary shade 8, so white text on blue buttons reaches 4.5:1;
    - dimmed text gray 7 in light and dark 1 in dark (the defaults were 3.3:1);
    - in the light scheme, darker text on light-variant badges, alerts and the active nav link (green
      Complete was 3.8:1, the teal Scored badge 4.3:1, the nav description 4.1:1);
    - links always underlined (axe link-in-text-block);
    - modal and drawer close buttons named "Close";
    - `respectReducedMotion`.
  - `src/styles.css` (new):
    - under prefers-reduced-motion, no CSS transitions or animations (UISpec 7.5);
    - below 36em, table cell padding 5 px, so five-column tables fit at 390 px;
    - below 48em, inputs 44 px with 16 px text, and buttons, action icons, close buttons, the burger, nav
      links, tabs, menu items, stepper steps, checkbox, radio and switch rows, and standalone links at
      least 44 px.
  - Loaders have `role="status"` (an `aria-label` on a span with no role is not allowed); the Stage 1
    slider thumb is labelled "Arrows per pass"; "Event not found" sets its page title; the link in the
    match error alert takes the alert's colour; the header "Graph view" label no longer wraps on phones.
- Tests adjusted: `overview.spec.ts` and `stage3.spec.ts` now open their shared page at 1440x900, like the
  other desktop specs, because on the mobile project they correctly got the phone cards instead of the
  tables they assert on.

Verification:
- `a11y.spec.ts` on chromium, webkit and mobile: 66 passed.
- Full suite apart from screenshots: chromium 98 passed. WebKit and mobile: 144 passed on the first run,
  with 2 failures from the viewport assumption above (6 more in those serial files did not run); after the
  fix both files pass on mobile (12) and the a11y run passed on all three.
- Vitest 109 passed; pytest 1270 passed; `tsc`, eslint and prettier clean.
- Screenshots of all 22 routes at 1440x900, 1280x720, 768 and 390 px wide, light and dark (176) reviewed:
  - every view fits without sideways scroll;
  - archer and pass tables fit at 390 px;
  - phone inputs and buttons are taller;
  - the darker blue and captions read well in both schemes;
  - the chart and results pages are unchanged in layout.
  - Fixed after review: the header "Graph view" label wrapped on phones.
  - Left as is: on phones the event-card Delete button sits on its own line under Open, Rename and
    Download backup. It is readable and keeps the destructive action apart.

Notes:
- While the WebKit and mobile run was going, `web/node_modules` lost most of its packages (32 entries
  left, `@playwright/test` gone), from something outside this session. `npm ci` restored it from the
  lockfile.
- A full run of the three projects takes about 15 minutes locally; CI (UI-21) may want to shard it, or run
  WebKit and mobile only on `main`.

Assumptions:
1. **"Mobile" in UISpec 7.4 means below 48em (768 px)** for the 44 px and 16 px rules; at 768 px and above,
   Mantine's default sizes stay.
2. **The mobile project is an iPhone,** since the 16 px rule exists for iOS Safari.

## UI-20: Resilience tests (2026-10-04)

What changed:
- `web/e2e/resilience.spec.ts` (9 tests, each in its own browser context):
  - an engine that cannot start (Pyodide's CDN blocked on a first visit): the "The scoring engine could not
    start" alert with Retry and "Reload the page"; the stored event is byte-for-byte unchanged; back online,
    Retry starts the engine and the pass view loads;
  - close and reopen the tab at Stage 1, Stage 2, Stage 3 and mid-score: a new tab at the bare URL shows the
    Resume card; Resume returns to the same route with the typed value restored from its draft (Stage 3:
    the same pairings and assignment), and no saved score changes;
  - a forced reload straight after pressing Save: the earlier saved score is intact, the new match is
    either fully saved or not at all, and the stored event still opens through the engine;
  - two tabs on one match: the second tab's save shows "This event changed in another tab" with "Load
    latest" and "Overwrite with this tab"; each choice is tested and the stored scores are those chosen;
  - storage unavailable (IndexedDB refusing to open, as in a private window): New event shows the
    persistent "This event is NOT being saved" alert, whose Download backup gives a JSON backup holding the
    new event.
- Behaviour fixed (UISpec 6 and 7.6):
  - **The storage alert had no Download backup when nothing could be stored.** It only backed up the
    loaded event, and with storage unavailable no event ever loads. The storage layer now keeps the
    document a failed save was writing on the failed status (`unsaved`, `src/storage/status.ts` and
    `db.ts`), and `StorageFailureAlert` backs that up, or else the loaded event. For a failed save of a
    loaded event this is also more useful: the backup now holds the change that was not saved, not only
    the last stored version. Vitest covers both (a quota failure and no IndexedDB).
  - **Retry did not bring a view back.** A view whose bridge query failed because the engine failed
    stayed on its error after Retry restarted the engine. `useBridgeQuery` now runs the command again once
    the engine is ready, if its answer was an engine failure (not a refusal by the command).
  - Long unbroken text in alerts (the engine error names the CDN URL) wraps instead of overflowing on
    phones (`styles.css`).

Verification:
- `resilience.spec.ts` 9 passed on chromium, webkit and mobile (each run on its own).
- Full suite apart from screenshots: chromium 107, webkit 107, mobile 107 passed.
- Vitest 110 passed; pytest 1270 passed; `tsc`, eslint and prettier clean.
- Screenshots of the storage-unavailable alert and the engine failure at 1440x900 and 390x844, light and
  dark: both alerts read clearly; Retry and Reload are visible; fixed the URL overflowing the alert on
  phones.
- No scenario lost a saved score.

Issues and notes:
- **WebKit, many engine starts in one browser:** when one context opened and closed many tabs (each tab
  starts its own Pyodide), WebKit eventually failed to start the engine within the 180 s limit ("The engine
  took too long to start"). With a context per test this did not recur. Separately, the engine-failure test
  timed out on WebKit only when it ran after the other tests in the same browser, and passed on its own
  (including 3 repeats); it now runs first in the file. I take both to be resource limits of WebKit under
  Playwright on Windows rather than app faults, but a real Safari check (deploymentConstrains 8, item 4)
  should include a Retry after an offline first visit.
- Running the same event in two tabs is not supported (owner decision); the conflict modal is the safety
  net and is what these tests check.

Assumptions:
1. **"Engine failure" is simulated as a first visit with no network to the Pyodide CDN,** the case
   UISpec 7.6 names. A worker crashing mid-session goes through the same failed state and banner.
2. **"Resumes at the right route" is checked through the Resume card on a fresh tab at the bare URL,**
   UISpec 6 rule 4.

## UI-21: CI and GitHub Pages, local part (2026-10-05) - IN PROGRESS, waiting for the owner

What changed:
- `.github/workflows/ci.yml`: on every push and pull request, on ubuntu-latest:
  - `uv run --locked pytest` (setup-uv reads `.python-version`);
  - Node 24, then `npm ci`, `typecheck`, `lint`, Vitest, `build`;
  - Playwright browsers (chromium and webkit, with OS dependencies), then `npm run e2e` (all three projects,
    served by `vite preview` from `/Handicapped-H2Hs/`);
  - the Playwright report and test results are uploaded as an artifact on failure.
  - Network access for Pyodide and its packages comes with GitHub-hosted runners (D15).
- `.github/workflows/pages.yml`: on push to `main` (and manual dispatch), builds `web/dist` and deploys it
  with `upload-pages-artifact` and `deploy-pages`. Both jobs carry `if: github.ref == 'refs/heads/main'`, so
  a manual run from another branch deploys nothing.
- Action versions pinned to the current major releases, checked against the GitHub API on 2026-10-05:
  checkout v7, setup-node v7, setup-uv v10, configure-pages v6, upload-pages-artifact v5, deploy-pages v5,
  upload-artifact v7.
- Vite `base` was already relative (`./`, UI-6), and Playwright already serves the build from
  `/Handicapped-H2Hs/`.
- `web/e2e/full-event.spec.ts`: one event through the UI from New event:
  - Stage 1 (4 archers, 36 arrows, 12 per pass by the slider), Stage 2 (four archers), Stage 3 confirm;
  - every match of the three passes scored, with a reload part-way through pass 2 (the saved match is still
    scored), Advance confirmed each time;
  - the completion alert's three downloads (stamped names, CSVs naming every archer, the PDF starting
    `%PDF-`);
  - a reload of the finished event, and Home showing it Complete.

Verification (local, the same commands as `ci.yml`, with `CI=1`):
- `uv run --locked pytest` 1270 passed.
- `npm ci`, `npm run typecheck`, `npm run lint` clean; Vitest 110 passed; `npm run build` built.
- `npm run e2e`: 324 passed (108 tests on each of chromium, webkit and mobile; the 528 screenshot tests
  skip without `SCREENSHOT_DIR`), in 8.8 minutes, including the full event from the `/Handicapped-H2Hs/`
  sub-path.
- First load, measured by `engine.spec.ts` on the local production build: 9.7 MB in 15 requests.

Still to do (the owner's actions, then the remaining checks):
1. Push `ui-redesign`; check `ci.yml` passes in GitHub Actions.
2. In the repository settings, set Pages to deploy from "GitHub Actions".
3. Merge to `main`; check the site at the Pages URL loads under `/Handicapped-H2Hs/`, runs a full event,
   exports files and survives a reload; record first-load size and time here.

## CI fix: the Playwright step timed out in GitHub Actions (2026-12-24) - DONE

Follows UI-21. State found:
- **Pages deploys work.** The two failed `pages.yml` runs (2026-10-05 11:45 and 11:52) failed at
  `configure-pages` with "Get Pages site failed ... Not Found": Pages was not yet set to "GitHub
  Actions". That was fixed in the settings; the 12:00 run deployed. Owner checklist item 2 of UI-21 is
  done.
- **`ci.yml` never passed.** Every run was cancelled at the 60-minute job limit. Step times from the
  GitHub API: pytest, type check, lint, Vitest and build all pass in under 2 minutes; the Playwright step
  ran from about 2 minutes in until the cancellation, about 58 minutes.
- **No failure detail survived.** The CI reporter was `github` alone, which reports at the end of the
  run, so the cancellation lost everything. It also never wrote `playwright-report/`, so the upload step
  would have uploaded no report even on a normal failure.
- `pages.yml` does not depend on `ci.yml`, which is why the site deployed while CI was red.

Diagnosis (local, Windows, 16 cores, `CI=1`, `--workers=2` to match the 4-vCPU GitHub runner, where
Playwright defaults to half the cores):
- chromium: 108 passed in 5.2 min.
- webkit and mobile together: 215 passed, 1 flaky, in 14.1 min (sum of test times: webkit 10.5 min,
  mobile 13.9 min). The flaky test was mobile `results.spec.ts` "each tab is reachable by its hash
  route" (a `toBeVisible` timeout, passed on retry).
- So about 19 min for the whole suite on 2 workers locally, with no hang. A GitHub runner is slower per
  core than this desktop, so the likely cause is that all three projects in one job did not fit in 60
  minutes. WebKit is the slow part (see the UI-20 note on WebKit engine starts). This is unconfirmed
  until a run with per-test output; a hang specific to Linux WebKit or to fetching Pyodide from the CDN
  on the runner is still possible.

What changed:
- `.github/workflows/ci.yml`:
  - Split into a `checks` job (pytest, type check, lint, Vitest, build; 15 min limit) and an `e2e` job
    with a matrix of one job per Playwright project (chromium, webkit, mobile). All four run in parallel.
  - `fail-fast: false`, so a failing browser does not cancel the others.
  - Each e2e job installs only the browser it needs (mobile is iPhone 13 emulation, so WebKit). It has
    a 40 min job limit, with a 30 min limit on the Playwright step so the report upload still runs.
  - The upload runs on failure or cancellation, named `playwright-report-<project>`.
  - The e2e jobs need no Python: the build only copies the `h2h` sources.
  - The repository is public, so the extra parallel jobs cost nothing on GitHub-hosted standard runners.
- `web/playwright.config.ts`:
  - CI reporter is now `list` (one line per test as it finishes, so the log shows progress and any test
    that is stuck), plus `github` (annotations) and `html` (`playwright-report/`, for the upload).
  - CI retries cut from 2 to 1: with 240 s engine waits, two retries of one stuck test could add 8 min.

Verification:
- `ci.yml` parses as YAML (jobs `checks`, `e2e`; matrix chromium, webkit, mobile); Prettier clean.
- `playwright.config.ts`: `tsc -p tsconfig.node.json`, eslint and Prettier clean.
- Not yet run in GitHub Actions. Next: push `fix-ci` and read the run.
  - If all three e2e jobs pass, record their times here and open the PR to `main`.
  - If one times out, the `list` output names the test that was running.

Issues and notes:
- The `ubuntu-latest` label moved to Ubuntu 26 from 2026-10-19 (notice in the October runs). If
  `playwright install --with-deps` fails on it, pin `runs-on: ubuntu-24.04` for the e2e jobs.
- Not done, but worth considering once CI is green: run `pages.yml` only after `ci.yml` passes on
  `main` (e.g. `on: workflow_run`), so a failing build cannot deploy.
- The mobile flaky test above is left as it is for now. Look at it if it fails in CI too.

Assumptions:
1. **Every push still runs all three browsers.** The jobs run in parallel and cost nothing for a public
   repository, so there was no need to drop WebKit or mobile from pushes to branches.
2. **Workers left at Playwright's default** (half the cores, so 2 on the runner). More workers on 4
   vCPUs, each starting its own Pyodide, would likely make the WebKit engine-start timeouts worse.

First CI run of `fix-ci` (run 51574845529): `checks` failed at pytest, 7 failed and 1263 passed.
- The failures were `test_regenerating_a_fixture_reproduces_the_committed_file` for every scenario
  except `calculator`. Floats in the regenerated fixtures differed from the committed files in the
  last one or two digits, e.g. `0.05444999997020001` against `0.0544499999702` (relative difference
  about 1e-16).
- The same test passed in GitHub Actions on 2026-10-05, and passes locally. The likely cause is a
  change of runner CPU or image (Ubuntu 26 from 2026-10-19): NumPy picks different SIMD code for
  different CPUs, which can change the last bit of a float.
- The test demanded exact equality, but UISpec 8 sets a relative tolerance of 1e-9 for these
  fixtures, which the web parity tests already use (`REL_TOLERANCE`, `web/tests/bridgeFixtures.ts`).
- Fix:
  - `tests/bridge_fixtures.py` gains `compare_json` and `REL_TOLERANCE = 1e-9`, a port of the web
    tests' `compareJson`. Integers, strings, booleans and None must be equal; non-integer numbers may
    differ by 1e-9 relative.
  - The test compares the regenerated fixture with the committed one through it. It still checks that
    the committed file is exactly `fixture_text` of its contents, so the file format cannot drift.
  - New test `test_compare_json_allows_float_noise_but_catches_real_differences`.
- Local: pytest 1271 passed.

Result (2026-12-24):
- `fix-ci` CI run 51576376191 passed on all four jobs:

  | Job | Whole job (min) | Playwright step (min) |
  |---|---|---|
  | checks | 1.4 | - |
  | e2e (chromium) | 7.0 | 6.3 |
  | e2e (webkit) | 7.3 | 6.4 |
  | e2e (mobile) | 8.5 | 8.0 |

  The pull request run (51578077276) also passed.
- Merged to `main` as PR #3 (64d3ae8); the following Pages deploy (51579729518) succeeded.
- The three browser projects take about 21 min in total on GitHub runners, so one job should have
  fitted in 60 min. The old single job's overrun is therefore not fully explained by speed. It may have
  been the WebKit slowdown when one browser runs many engine starts (UI-20 note), which separate jobs
  avoid. The old logs held no per-test output, so this stays unconfirmed. The `list` reporter will show
  it if it recurs.
- UI-21 in `UI-prd.json` is left incomplete. Its CI item is now met, and Pages deploys from `main`.
  Still to do: the owner checks that the deployed site runs a full event, exports files and survives a
  reload, and the first-load size and time on the deployed site are recorded here.

## UI-21: CI and GitHub Pages, GitHub part (2026-12-24) - DONE

Completes the UI-21 entry of 2026-10-05; the CI fix entry above covers the `ci.yml` part.

What changed:
- No application change. `UI-prd.json`: UI-21 marked completed.

Verification against the deployed site, https://dolphin-archery.github.io/Handicapped-H2Hs/ (deploy run
51579729518, commit 64d3ae8):
- Method: `e2e/full-event.spec.ts`, `e2e/engine.spec.ts` and a timing spec, run from this machine with
  `baseURL` set to the Pages URL and no local server. Each test uses a fresh browser context, so nothing
  was cached. The temporary config and timing spec were deleted afterwards.
- All 9 tests passed: 3 specs on each of chromium, webkit and mobile (iPhone 13 emulation).
  - On each project, the full event (New event, Stages 1 to 3, every match of three passes, a reload
    part-way, Advance, the completion alert's CSV and PDF downloads, a reload of the finished event)
    passed.
  - "New event" through the engine passed, with no page errors and no fpdf2 in the first load.
- First load: 9.7 MB in 15 requests on every project, the same as the local build.
- First-load time (desktop, owner's network, nothing cached):

  | Project | App visible (s) | Engine ready, Stage 1 open (s) |
  |---|---|---|
  | chromium | 3.7 | 9.2 |
  | webkit | 0.5 | 5.1 |
  | mobile | 0.4 | 5.0 |

  Chromium ran first and paid the first DNS and TLS set-up to github.io and jsDelivr. The timings are
  from one run each and will vary with the network.

Issues and notes:
- A real iPhone or Safari check (deploymentConstrains 8, item 4) has still not been done. WebKit under
  Playwright is the closest stand-in.
- `pages.yml` still deploys without waiting for `ci.yml` (see the CI fix entry).

## UI-22: Retire the Flask UI (2026-12-24) - DONE, waiting for the owner's sign-off

Owner's approval, given in chat on 2026-12-24 before any file was deleted: "complete the outstanding
@Specification/UI-prd.json tasks" (UI-21 and UI-22).

What changed:
- Deleted (the `prototype-flask` tag and git history keep them):
  - `h2h/app.py`, `h2h/state.py`, `h2h/templates/`, `h2h/static/`, `main.py`;
  - `tests/test_app.py`, `tests/test_event_routes.py`, `tests/test_integration.py`, `tests/test_state.py`.
- `tests/test_bridge.py`: the reference event is built with the core modules instead of the legacy
  `SessionState` path. The new `_reference` builds:
  - the `rotation` schedule (the sit-out schedule for odd archers not shooting byes);
  - one `draw_assignment` with `random.Random(seed)`;
  - a `models.Event` of the archers in drawn order.

  Before `state.py` was deleted, `_reference` was checked against `SessionState` for all five setups
  the tests use (simple 4 archers; 5 archers with byes shot and sat out; advanced with updating on and
  off). The assignment and every `Event` attribute were identical. "legacy" is renamed "reference" in
  the test names and docstrings.
- `tests/test_draw.py`: `test_the_same_seed_gives_the_same_draws_through_the_session_and_directly`
  becomes `test_the_same_seed_gives_the_same_draw_and_redraws`. Two runs from the same seed give the same
  draw and chain of redraws, which the bridge relies on. It uses the same 15 parameter cases.
- `tests/test_handicap_calculator.py`: the Flask route tests are deleted; the 11 tests of the pure lookup
  functions are kept.
- `tests/test_exports.py` (9 route tests) and `tests/test_outputs.py` (1 page test): their Flask tests are
  deleted (see the spec discrepancies).
- `tests/test_bridge_ported.py`: 2 new bridge-level ports of behaviours no remaining test covered:
  - `test_exports_are_live_saving_the_last_match_of_a_pass_changes_them`;
  - `test_every_listed_calculator_round_gives_a_finite_handicap_for_a_mid_range_score`.
- `tests/helpers.py`: kept, reduced to the target constants and `record_whole_rotation`.
- `README.md` rewritten: it points to the deployed site, explains the method in a paragraph, gives the
  repository structure, the development, test and deploy instructions, and the licence (unchanged).
- `UI-prd.json`: UI-22 is left `completed: false` until the owner signs off (its last test).

Coverage of each deleted test file:

| Deleted tests | Covered by |
|---|---|
| `test_app.py` (2) | Index redirect: `web/e2e/shell.spec.ts` (unknown hash goes Home) and `smoke.spec.ts`. Stats import without Flask: the whole suite imports `h2h` without Flask, and `test_bridge.py`, `test_draw.py` and `test_outputs.py` assert their modules are Flask-free. |
| `test_event_routes.py` (160 functions, 190 cases): 120 ported | `test_bridge_ported.py`, each test tagged `# ports test_event_routes.py::<test>` (UI-4 entry). |
| `test_event_routes.py`: 40 not ported, page rendering and form behaviour | `web/e2e/stage1.spec.ts` (Shoot byes? only for odd archers, Simple/Advanced fields, the bridge's messages, drafts), `stage2.spec.ts` (a rejected submit keeps every value and highlights the row, advanced fields, Lookback/Start weight only when updating), `stage3.spec.ts`, `overview.spec.ts` (table values and columns), `match.spec.ts`. |
| `test_event_routes.py`: graph view toggle, winner explanation, chart labels | `chart.spec.ts` (Graph view on/off, the explanation, the previous-passes markers), `results.spec.ts` ('View chart' only with Graph view on), `web/tests/chart.test.ts` (marker labels), and the pair chart legend tests in `test_bridge_ported.py`. |
| `test_event_routes.py`: reset page and links | Retired with the Flask UI: the web app has no Reset (UISpec 7.1). Deleting an event asks for confirmation (`shell.spec.ts`). |
| `test_event_routes.py`: source and template scans | Flask-only, with nothing left to scan: the handicap bounds defined once, the "_bridge" text check, markup not duplicated across templates, the old mode endpoint, posting a whole rotation, "advanced/basic mode" wording. The bounds now reach the UI only through `options`; `test_bridge.py::test_options_lists_what_the_forms_offer` asserts 0 and 150. |
| `test_event_routes.py`: pair chart for an unshared pair; archer results linked from every page | The pair chart of a pair that has not met in `test_bridge_ported.py`; the navbar (`shell.spec.ts`). |
| `test_integration.py` (35): 32 ported | `test_bridge_ported.py` (`# ports test_integration.py::<test>`). |
| `test_integration.py`: 3 not ported | The graph view flow: `chart.spec.ts`. The reset flow: retired (as above). The calculator over HTTP: the calculator tests in `test_bridge.py`, `calculator.spec.ts` (each fixture case) and the new finite-handicap port. |
| `test_state.py` (34 functions, 38 cases) | Stage 1 schedule, validation, re-submission and target setup: `test_bridge.py` `apply_stage1` tests and `test_bridge_ported.py` (including the unknown setup mode). Stage 2 archers, advanced targets, updating: the `apply_stage2` tests. The draw and redraw: `test_draw.py` and `test_bridge.py::test_redraw_changes_the_pairings_and_nothing_else`. Out-of-order steps: `test_commands_out_of_order_are_refused_with_a_state_error`. Defaults: `test_options_lists_what_the_forms_offer` and `test_new_document_is_a_valid_fresh_document`. Byes and sit-out schedules: `test_rotation.py` and the replay tests. The event built from the draw: the replay tests. Graph view defaults and reset: now a device setting in the web app (UI-9), and reset is retired. |
| `test_handicap_calculator.py` route tests (11 functions, 17 cases) | The calculator tests in `test_bridge.py` (the core value to one place, the messages), `calculator.spec.ts`, and the new finite-handicap port. |
| `test_exports.py` route tests (9 functions, 12 cases) | File names and types: `test_bridge_ported.py::test_exports_have_the_flask_file_names_types_and_header_rows` and `exports.spec.ts`. The stamp in the name and the content: `test_bridge.py` CSV export test and the fixtures. No BOM: `test_exports.py::test_csv_is_plain_utf8_without_a_byte_order_mark_and_numbers_are_plain`, with the bridge passing the text through. Nothing before an event: the `export-early` case of the out-of-order test. Links on the results pages: `exports.spec.ts`. Live exports: the new port. The wider updating CSV: `test_bridge_ported.py` Pass starting handicap tests. The default clock: the browser supplies the time (`full-event.spec.ts` checks the stamped names). |
| `test_outputs.py` page test (1) | `test_bridge_ported.py` (the Pass starting handicap column and average only when updating) and `results.spec.ts`. |

Verification:
- No file in `h2h/` or `tests/` imports Flask or `h2h.state`.
- `git tag --list prototype-flask` prints `prototype-flask`.
- `uv run pytest`: 978 passed. That is 1271 before, minus 295 Flask-era tests, plus the 2 ports:

  | File | Before | After |
  |---|---|---|
  | `test_app.py` | 2 | 0 |
  | `test_event_routes.py` | 190 | 0 |
  | `test_integration.py` | 35 | 0 |
  | `test_state.py` | 38 | 0 |
  | `test_handicap_calculator.py` | 36 | 19 |
  | `test_exports.py` | 32 | 20 |
  | `test_outputs.py` | 45 | 44 |
  | `test_bridge_ported.py` | 138 | 140 |

  Every other file is unchanged.
- `node web/scripts/pyodide-gate/run-gate.mjs`: GATE PASSED.
- `web/`: `typecheck`, `lint`, Vitest (110 passed) and `build` all clean.
- Playwright was not run locally. No web code or bundled module changed, so the bundle is the same. CI runs the full e2e suite on push.

Spec discrepancies:
- **`tests/helpers.py` is on UI-22's delete list,** but seven Flask-free test files import `PORTSMOUTH`, `WA18`,
  `OUTDOOR_70M` and `record_whole_rotation` from it. It is kept, minus everything that used Flask or
  `SessionState`.
- **UI-22 did not list the Flask tests inside `test_exports.py`, `test_outputs.py` and `test_draw.py`.** They
  had to go to meet "no file in tests/ imports Flask or h2h.state". They are mapped above.
- **`pyproject.toml` still lists `flask`,** now unused, and `notebook`. They are unchanged, as UI-22 and decision
  D16 require. Removing `flask` is the owner's call; `THIRD_PARTY_NOTICES.md` would then need regenerating.
- Pre-existing, not changed: `tests/test_pair_chart_data.py` imports `METRE` without using it.

## UI-22 sign-off and unused dependencies removed (2026-12-24) - DONE

- The owner signed off UI-22 in chat ("Signed off"). `UI-prd.json`: UI-22 marked completed, so all 23 UI
  tasks are now complete.
- The owner asked for unnecessary dependencies to be removed and the notices updated. Each was checked
  by searching for imports in `h2h/`, `tests/`, `scripts/`, `web/` and `Initial Testing/examples.ipynb`.
  - `pyproject.toml`:
    - `flask`, `pandas` and `scipy` removed: nothing imports them now the Flask UI is gone.
    - `notebook` moved from the project dependencies to the `dev` group. Only the exploration notebook
      `Initial Testing/examples.ipynb` needs it, and `uv sync` still installs it by default.
    - `pyproject.toml` was edited by hand and re-locked with `uv lock`. Every remaining package kept its
      locked version; `uv.lock` only loses entries (111 to 104 packages). A first attempt with
      `uv remove`/`uv add` re-resolved the Jupyter packages to newer versions, so it was reverted.
  - `web/package.json`:
    - `@mantine/form` removed (production, never imported), with its dependencies `@standard-schema/spec`,
      `fast-deep-equal` and `klona`.
    - `@testing-library/user-event` removed (dev, never imported).
    - `@testing-library/dom` stays: it is a required peer of `@testing-library/react`.
  - `THIRD_PARTY_NOTICES.md` regenerated after a clean `npm ci`. It loses exactly the four packages above,
    and `--check` passes. The Python part is unchanged: the browser's packages (archeryutils, numpy,
    fpdf2 and fpdf2's dependencies) did not change.
- Verification:
  - `uv run pytest`: 978 passed. The Pyodide gate passed.
  - `web/`: `typecheck`, `lint`, Vitest (110 passed) and `build` all clean.
  - Playwright chromium with `CI=1`: 108 passed in 3.8 min.
- Notes:
  - On this Windows machine the repository is in a folder where uv cannot hardlink from its cache ("The
    cloud operation cannot be performed on a file with incompatible hardlinks"). Installs that add packages
    need `UV_LINK_MODE=copy`. A failed install had left `jsonpointer` half-installed in `.venv`; it was
    reinstalled.
  - `Specification/deploymentConstrains.md` section 2 still lists pandas and scipy among the packages tested
    in Pyodide on 2026-10-03. That is a record of a test, so it is left unchanged.

## Feedback 8: spec and tasks (2026-12-24) - DONE

- The owner asked to continue with Feedback 8. Three choices about "simple mode select round" were asked
  first, and the owner took the recommended option each time:
  - only rounds shot at one distance on one face (Assumption 56);
  - choosing a round prefills Total arrows, which stays editable (Assumption 59);
  - compound versions of rounds are hidden and given to Compound archers automatically (Assumption 57).
- `AISpec.md`: intro, 5.1 (simple setup by round), 5.2 (distinguishable names), 5.2a (round targets,
  compound twins, legacy targets), 5.4a (end handicap), 5.6 (shared passes in the results pair chart), and
  Assumptions 56 to 63. Assumptions 22, 23 and 31 carry notes on what supersedes them.
- `UISpec.md`: header toggle, 7.2 and 7.3 for every Feedback 8 item, schema version 2 in 5.2, and a Phase 8
  plan (UI-23 to UI-30). The "no name uniqueness rules" line in section 12 now points to AISpec 5.2.
- `prd.json`: tasks 73 to 76 (engine). `UI-prd.json`: UI-23 to UI-30 (UI, with UI-30 a review stop).

## 73 and UI-27: simple setup by round (2026-12-24) - DONE

Done together in one commit: the engine change breaks the old Stage 1 form, so splitting them would leave a
commit whose Stage 1 cannot submit.

- `h2h/models.py`:
  - `simple_round_groups()` and `simple_round_arrows()`: the rounds simple setup offers, built from every
    `archeryutils` round set at import time. A round is offered if all its passes share one distance,
    diameter, scoring system and indoor flag; its compound twin (codename with `_compound` inserted and the
    same distance and diameter) is hidden. 86 rounds in 10 groups with the pinned archeryutils.
  - `RoundSetup(codename)`: refuses a round that is not offered, and gives the round, its compound twin,
    target, indoor flag, face size and distance label. `resolve_target` gives Compound archers the twin's
    target and everyone else the round's own, both exactly as archeryutils defines them.
- `h2h/bridge.py`:
  - Schema version 2: a simple target is `{"round": codename}`. A version 1 document is accepted and
    returned as version 2 with nothing else changed; its legacy `{"distance_key", "face_cm"}` target
    stays valid and computes as before (`shared_target`). A version 1 document holding a round is refused.
  - `options()` adds `rounds`, `round_arrows` and `defaults.round`. `new_document` defaults to Portsmouth.
  - `apply_stage1` reads `round` ("Choose a round." when empty). It also sets the schema version to 2,
    because stored events are not validated on load, so a version 1 event re-set up could otherwise hold
    a round under version 1.
  - `stage2_info` adds `round_name` and `compound_round_name` (both null for a legacy target).
- Web:
  - `types.ts` follows the payloads.
  - Stage 1: a grouped, searchable Round select replaces Distance and Face size. Choosing a round sets
    Total arrows from `round_arrows`, and the arrows-per-pass control snaps as for any change of the total.
    A started legacy event shows "Target: 20 yd on a 60 cm face (set up before rounds could be chosen)."
    An unstarted one starts with an empty select and a note naming the old target. A draft saved before
    this change, which has no round, is filled in from the document.
  - Stage 2's description names the round and, where there is one, the compound version.
- Tests:
  - `test_target_resolution.py` (new section):
    - the round list includes and excludes the rounds the task names;
    - every offered round is single-target;
    - every offered round resolves to its own or its twin's archeryutils target, for every bowstyle;
    - WA 40m Compound is listed, not a twin;
    - Portsmouth by round gives the same distribution as the legacy 20 yd / 60 cm setup.
  - `test_bridge.py`:
    - fixtures moved to schema 2;
    - new tests: schema 1 migration (same replayed event); Portsmouth round vs legacy results identical;
      `apply_stage1` on a version 1 document; invalid, hidden and blank rounds.
  - `test_bridge_ported.py`: the simple-target tests now use rounds. The compound test covers Portsmouth,
    WA 18, Bray II, Stafford (indoor at 30 m), WA 18m Triple, Worcester (no twin), Metric 80-50 and WA 70m.
  - Bridge fixtures regenerated. Apart from the schema version, the stored target, the Stage 1 form and
    the new `options`/`stage2_info` keys, no value changed.
  - `e2e/stage1.spec.ts`: covers the round select and its grouping, the Total arrows prefill (Bray I gives
    30, and the total stays editable), the round in the draft, the stored target and Stage 2's text, and
    the read-only legacy target.
- Verification:
  - `uv run pytest`: 1006 passed. The Pyodide gate passed.
  - `web/`: typecheck, lint and Vitest (110 passed) clean.
  - Playwright chromium, `stage1.spec.ts` and `stage2.spec.ts`: 18 passed.
  - Screenshots are taken together with the other Feedback 8 views in UI-30.
- Spec discrepancies: none. The AISpec group list was corrected after implementation to include the
  Miscellaneous and Archery Australia sets, which the "single-target only" rule also admits. Flagged to the
  owner in Assumption 56 in case the list should be trimmed.

## 74: Stage 2 rejects names that cannot be told apart (2026-12-24) - DONE

- `apply_stage2`: after every row's own checks pass, `_repeated_name_error` compares the stripped names
  with `casefold()`. The first repeat found is refused as "Rows 1 and 3 have the same name ('ann'). Use
  names that tell the archers apart, e.g. 'Alex W' and 'Alex T'.", reported with the later row and field
  `name`, so the Stage 2 page's existing row highlight applies. Names are stored as typed (trimmed).
- `validate_document` does not check names: a stored or imported event with repeated names still loads.
- Tests:
  - `test_bridge.py`, 3 new tests: a repeat in rows 1 and 3 ("Ann" and "ann ") is refused, naming both
    rows, with row 2 (0-based), field `name` and the document unchanged; "Alex W" and "Alex T" are
    accepted; a later missing handicap is reported before the repeat.
  - `e2e/stage2.spec.ts`: the message, the highlighted 4th row, its `aria-invalid` name, and the typed
    values kept.
- Verification: `uv run pytest` 1009 passed; lint clean; the new Playwright test passed on chromium.

## 75: End handicap in the exports once the event is complete (2026-12-24) - DONE

- `h2h/exports.py`: `_handicap_name(event)` is "End handicap" when `event.is_complete`, else "To-date
  handicap". `_named` renames that column in the leaderboard CSV, archer-results CSV and PDF leaderboard
  headers, and the PDF archer headings say "end handicap" instead of "to-date handicap". The values are
  unchanged.
- Tests:
  - `test_exports.py`: a new test checks that a running event (2 of 3 passes) still says to-date in both
    CSVs and the PDF, and that a complete one says end, with no "to-date" anywhere and unchanged values.
    The existing tests that export a complete event now expect "End handicap" (an `ended()` helper).
  - `test_bridge_ported.py`: the two export tests on complete events now expect "End handicap".
- Bridge fixtures regenerated: only the CSV header rows and the PDF bytes of the complete-event exports
  changed.
- Verification: `uv run pytest` 1010 passed; Vitest 110 passed.

## 76: the pair chart lists the passes the pair shared (2026-12-24) - DONE

- `h2h/chart_data.py`: `_shared_passes(event, a, b)` gives the rotation indices (ascending) where `a` and `b`
  shot a match against each other and both scores are recorded. `build_pair_chart_data` adds it as
  `shared_passes`; nothing else in the payload changes. `types.ts` gains the field.
- Tests (`test_pair_chart_data.py`, 2 new):
  - a pair that meets twice over two round-robin cycles lists only the first meeting until the second is
    scored, then both, in either argument order;
  - nothing scored gives none, a bye match is not shared, and a pair that never met has none.
- Bridge fixtures regenerated: only `shared_passes` was added to each `pair_chart` result.
- Verification: `uv run pytest` 1012 passed; typecheck clean; Vitest 110 passed.

## UI-23: winner highlight (2026-12-24) - DONE

- `PassTable.tsx`, used by the match page's This pass table and the Results Passes tab: the Winner cell is
  coloured `var(--mantine-color-green-text)` for "Yes" and `var(--mantine-color-red-text)` for "No",
  in semibold. These are Mantine's text colours, which switch between light and dark mode. A bye's "-"
  is plain. The text is unchanged, so colour is not the only signal (UISpec 7.5). The cell carries
  `data-winner` for tests.
- Tests:
  - new `tests/passTable.test.tsx` (Vitest): Yes is green, No is red, the dash is uncoloured;
  - `e2e/match.spec.ts`: after a save, the Yes cell's computed colour is green-dominant and the No
    cell's red-dominant.
- Verification: Vitest passed; lint clean; Playwright chromium `match.spec.ts` 14 passed. Screenshots
  are in UI-30.

## UI-24: Stage 3 Sitting out column only when needed (2026-12-24) - DONE

- `Stage3.tsx`: the Sitting out header and cells are rendered only when some pass has an archer sitting
  out (odd archers with byes sat out). Even events and odd events with byes shot show Pass and Matches.
- `e2e/stage3.spec.ts`:
  - the byes-shot case now expects no Sitting out column and 2 cells per row; the byes-sat-out case
    expects the column (it used to expect a "-" cell when byes were shot);
  - new test: a 4-archer event's headers are exactly Pass and Matches.
- Verification: lint and typecheck clean; Playwright chromium `stage3.spec.ts` 6 passed. Screenshots in UI-30.

## UI-23 follow-up: winner colours that pass the contrast check (2026-12-24) - DONE

- The first UI-23 version used Mantine's `--mantine-color-green-text`, which is only 3.44:1 on white;
  axe (4.5:1 needed) failed on the match-saved and results-passes pages. `PassTable.tsx` now sets the
  classes `winner-yes` and `winner-no` (`styles.css`): semibold, #237032 and #c92a2a in light mode,
  #69db7c and #ff8787 in dark mode (`[data-mantine-color-scheme="dark"]`), all above 4.5:1 on their
  backgrounds.
- `tests/passTable.test.tsx` now checks the classes; the bye cell has neither.
- Verification: `a11y.spec.ts` passes on every route (chromium); `match.spec.ts` colour test passes.

## UI-25: Graph view is a chip (2026-12-24) - DONE

- `Header.tsx`: the Graph view `Switch` is now an outlined Mantine `Chip` ("Graph view", size sm), so it
  reads as its own control rather than part of the header text. It still writes `graph_view` to the
  settings.
- Tests:
  - Mantine's `Chip` renders a visually hidden checkbox, so Playwright's `check()` cannot act on it.
    `e2e/seed.ts` gains `setGraphView(page, on)`, which clicks the visible label and asserts the
    checkbox state; `chart`, `match`, `results` specs and `routes.ts` use it.
  - New `chart.spec.ts` test: the chip is visible, its setting survives a reload, and the chart
    follows it.
- Verification: chromium `chart`, `match`, `results` and `a11y` specs passed (53 tests); lint,
  typecheck clean.
- Note: the chip's `data-testid` lands on the hidden input, so tests find the chip by its label.

## UI-26: bowstyle by typing (2026-12-24) - DONE

- `Stage2.tsx`: the bowstyle `Select` is `searchable` with a `startsWith` filter (option labels
  starting with the typed text, ignoring case) and `selectFirstOptionOnChange`, so "R" leaves only
  Recurve and Enter chooses it. The placeholder is "Choose or type...".
- `autoSelectOnBlur` was tried and removed. With it, a blur within Mantine's 0 ms timer tick
  re-clicked a stale highlighted option: it cleared a just-chosen bowstyle (allowDeselect) or replaced
  it with Recurve. This showed up as intermittent failures of the existing "rejected submit" test.
  The spec asks only for Enter, so typing a letter then Tab leaves the field unchanged.
- Tests (`e2e/stage2.spec.ts`):
  - typing R, c, B, L then Enter chooses each bowstyle in the table, and "b" then Enter in the phone
    card layout; the draft stores them;
  - new: tabbing into and out of a chosen bowstyle keeps it.
  - The typing test pauses 50 ms after opening the field and after the highlight appears. Mantine
    settles its keyboard index on 0 ms timers, and Playwright's keys arrive within that tick; a probe
    with 50 ms gaps (as a person types) always worked.
- Verification: `stage2.spec.ts` 11 tests passed twice in a row (`--repeat-each=2`); the bowstyle tests
  passed 3 times each.

## UI-28: End handicap on Results (2026-12-24) - DONE

- `Results.tsx`: the leaderboard column is "End handicap" when `event_complete`, else "To-date
  handicap"; the Archers tab headings say "end handicap" or "to-date handicap" likewise. Values are
  unchanged.
- `e2e/results.spec.ts`: the complete fixtures expect "End"; the `start_event` document expects
  "To-date".
- Verification: chromium `results.spec.ts` passed. Committed with UI-29, as both change
  `results.spec.ts`.

## UI-29: pairwise chart shows shared passes (2026-12-24) - DONE

- `chartSetup.ts`: `pairDatasets` takes an optional `shared` flag. Without "Show previous passes'
  scores too", it marks the passes in `pair_chart.shared_passes` instead of the current pass.
  `MatchChart` and `PairChartPanel` pass it through (default off); Results' Pairwise "View chart"
  sets it. The match page is unchanged.
- Tests:
  - Vitest (`tests/chart.test.ts`): for every fixture `pair_chart`, the shared default draws exactly
    two markers per shared pass, with the right labels and scores; at least one fixture has more than
    one shared pass.
  - Playwright (`results.spec.ts`): in `handicap_updating`, Ann and Cat met in passes 1 and 4; their
    Results chart shows P1, P1, P4, P4 with the checkbox unticked. The match page's default (current
    pass only) is still covered by `chart.spec.ts`.
- Verification: Vitest 112 passed; chromium `results` and `chart` specs passed; typecheck, lint and
  Prettier clean.

## UI-30: Feedback 8 review (2026-12-24) - AWAITING OWNER REVIEW

- Checks:
  - `uv run pytest` 1012 passed; Vitest 112 passed; typecheck, lint, Prettier clean; build (via
    Playwright) succeeded.
  - Pyodide gate: first failed with 8 mismatches, all intended changes from tasks 75 and 76 (the "End
    handicap" CSV headers, the PDF hashes, the new `shared_passes` key); all 492 floats bit-identical.
    `golden.json` regenerated with `uv run web/scripts/pyodide-gate/scenario.py`; the gate now passes.
  - Full Playwright suite (chromium, webkit, mobile): the first run had 3 failures, fixed in the tests
    (see below). The second run: 348 passed, 1 failed. The failure was the mobile Graph view reload test,
    where the app reported "The engine took too long to start" after the reload, under the load of the
    full parallel run. Alone, `chart.spec.ts` on mobile passed 12 of 12 (`--repeat-each=3`). CI runs
    each browser in its own job.
- Test fixes (no behaviour change):
  - `stage1.spec.ts` "typed values survive a reload": the round assertion after the reload now allows
    240 s, like the others, as the round list comes from the restarted engine.
  - `stage1.spec.ts` `chooseRound`: on webkit and mobile, the round dropdown flips above the field just
    after filtering; clicking before it settles made Playwright scroll the page, and Mantine then hid
    the detached dropdown. The helper now waits until the option is in the viewport. `stage1.spec.ts` on
    webkit and mobile: 60 of 60 passed (`--repeat-each=3`).
  - `chart.spec.ts` chip reload test: settings are written to IndexedDB without waiting, so the test
    polls the stored `graph_view` before reloading.
  - `routes.ts`: the Results chart route no longer ticks "Show previous passes' scores too", so the review
    screenshot shows the shared-pass default.
- Screenshots (1440x900 and 390x844, light and dark, plus 1280 and 768 from the screenshot spec):
  - Stage 1: a grouped Round select showing Portsmouth with the explanatory text; Total arrows 36.
  - Stage 2: the duplicate-name alert ("Rows 1 and 4 have the same name ('ann')...") with row 4
    outlined in red. On the phone, typing "b" in a bowstyle card leaves only Barebow, highlighted.
  - Stage 3: the five-archer draw (byes sat out) shows Sitting out; the four-archer event shows only
    Pass and Matches.
  - Match page: the Graph view chip sits beside the colour-scheme button, outlined when off and
    checked (tick, blue outline) when on. Winner Yes in green, No in red, readable in both schemes.
  - Results: the complete event's leaderboard says "End handicap"; Ann and Ben met only in pass 3, so
    their chart shows P3 for each with the checkbox unticked; the Passes tab colours the winners.
- Notes for the owner:
  - On the phone the header is tighter: the event name truncates ("Finish...") beside the chip, as it did
    with the old switch.
  - UI-30 stays `completed: false` until the owner has reviewed it.

## UI-26 amendment: leaving the bowstyle field chooses the best match (2026-12-24) - DONE

- Owner request after reviewing Feedback 8: Tab (or any way of leaving the field) should choose the
  bowstyle, not only Enter.
- `Stage2.tsx`: the bowstyle `Select` has an `onBlur` handler. It reads the text still in the box and
  `bestBowstyle(typed, bowstyles)` picks the first bowstyle starting with it, else the first containing
  it, ignoring case. Blank text, or text matching nothing, keeps the current value; locked setups are
  not changed. Enter still chooses the highlighted match as before.
- Why not Mantine's `autoSelectOnBlur`: it clicks Mantine's highlighted option index, which its 0 ms
  timers can leave stale, so it cleared or changed just-chosen bowstyles (UI-26 entry). The new handler
  uses only the typed text, so it has no timing dependence: the Tab test types and tabs with no pause.
- Spec: UISpec 7.2, 7.3 and the UI-26 plan line, and the UI-26 task in `UI-prd.json`, describe the blur
  behaviour (marked as the owner's amendment).
- Tests (`e2e/stage2.spec.ts`), new: "L" then Tab gives Longbow (focus moves on to Handicap); "comp"
  then a click elsewhere gives Compound; "bow" then Tab gives Barebow (substring); "xyz" then Tab keeps
  Compound; the draft stores them; "r" then Tab in a phone card gives Recurve.
- Verification: `stage2.spec.ts` on chromium, webkit and mobile, twice each: 72 passed. Vitest,
  typecheck, lint and Prettier clean.

## Feedback 9 to 12 specification (2026-12-24) - DONE (spec only, nothing implemented)

What changed:
- Branch `feedback-9-12-spec`. Feedback 8 was already implemented and merged (PR #5), so this round
  covers Feedbacks 9 to 12 only.
- `AISpec.md`: section 1 and 3 updated; new 5.9 (event format), 5.10 (single match mode), 5.11
  (teams); 5.1 points to them; section 6 gains `Team`, `MatchSettings`, `SingleMatch`, `Series`;
  Assumptions 64 to 78. Feedbacks 9 and 12 are presentation only, so they are in `UISpec.md`.
- `UISpec.md`: decisions D19 (KaTeX), D20 (maths figures), D21 (help preference), D22 (format modal);
  schema versions 3 and 4 (indicative); new bridge commands; routes `#/maths`, `#/e/:id/match`,
  `#/e/:id/series`; view specifications for New event, single match setup, scoring and results,
  teams, How it works and Help; implementation plan Phases 9 to 12.
- `prd.json`: tasks 77 to 81 (single match engine and bridge) and 82 to 86 (teams engine and bridge).
- `UI-prd.json`: UI-31 to UI-35 (maths page), UI-36 to UI-42 (single match), UI-43 to UI-48
  (teams), UI-49 to UI-51 (help). Order agreed with the owner: 9, 10, 11, 12. Each phase ends with
  a review task that needs the owner.

Owner's answers (2026-12-24), recorded as assumptions:
- Set system: World Archery sets judged by percentile; drawn set only when percentile and score
  are equal; 5-5 goes to a one-arrow shoot-off (percentile, score, closest to the middle).
- Cumulative system: winner by percentile of the match total; equal percentiles go to a shoot-off.
- Match length: World Archery defaults, editable.
- Rematch with updated handicaps: the handicap of the previous match's arrows only (the owner
  accepted that 15 arrows is noisy). Rematches form a series inside one event with a tally.
- Teams in both formats; team sizes 2 to 6; arrows per archer are per pass, default 3 for a team
  of 2 and 2 for larger teams; team single matches use World Archery team defaults (2 arrows per
  archer, first to 5, 4 ends); no handicaps derived from team scores and no handicap updating.
- Maths page: static figures plus one live demo; KaTeX approved as a new web dependency; covers
  the current rules (and single match and teams as they land); `archeryutils` only in the
  reference list.
- Help: one header toggle, remembered, off by default.

Assumptions made by the agent (owner may overrule):
- No default format in the New event modal (Assumption 64); set or cumulative not tied to bowstyle
  (65); only the latest set or end is correctable (70); a rematch keeps all settings (72); no
  in-match handicap updating (73); match length limits 1 to 30 (74); member names distinct across
  the event (78).
- The cumulative tie goes straight to a shoot-off without comparing totals, as the owner chose;
  this differs from the round robin, where score comes before closest to the middle (68).
- Schema version 3 for single match and 4 for teams, so each round migrates separately.

Spec discrepancies:
- `mathsExplained.md` sections 7.4 and 9 still describe a coin flip; UI-33 corrects them.
- `UISpec.md` decision D10 says names are not checked for uniqueness; Feedback 8 added the check
  (AISpec 5.2). D10 is left as history; section 12 already notes the change.

Verification: specification only. `prd.json` and `UI-prd.json` parse as JSON; existing entries are
unchanged (diffs are insertions only); CRLF line endings kept in every edited file.

## Feedback 9 to 12 specification: owner's amendments (2026-12-24) - DONE (spec only)

What changed, at the owner's request after reviewing the specification:
- Cumulative single match ties now follow the round robin: percentile, then total, then a
  shoot-off (which ends with closest to the middle). AISpec 5.10 and Assumption 68 (old text
  struck through); prd task 77.
- Assumption 71 records why rematch handicaps come from one match: the noise is intended, so the
  rematch adapts quickly to an archer shooting differently from their starting handicap.
- Teams: total arrows counts every arrow the team shoots, not each archer's. `team_size * k` must
  divide the total, giving `total_arrows / (team_size * k)` passes (10 for 60 arrows with teams of
  2 and k = 3); the k control offers only valid values and snaps. AISpec 5.11 and Assumption 75;
  UISpec 7.3 (Teams); prd task 83; UI-43.
- `mathsExplained.md` sections 7.4 and 9 (item 6): the coin flip replaced by the closest-to-the-middle
  tie-break. UI-33 no longer carries that correction.
- Feedback 12 gained "& About" (an overview of the modes and a link to the maths page) just before
  the previous commit, which included it without specifying it. Now specified: UISpec 7.1 and 7.3
  (About), new task UI-51 About page; the review task is renumbered UI-52.

Assumption: "match the round robin" is read as adding the total-score step before the shoot-off,
keeping the shoot-off the owner chose earlier as the final step.

Notes: `mathsExplained.md` has other stale statements not changed here (section 4.1 says outdoor
events use one fixed WA720 target; section 9 item 7 says the maximum is hard-coded to 10 per arrow;
section 10's code map names app functions). UI-33 builds the page from it, so these should be
checked then.

Verification: JSON files parse; CRLF kept in the Specification files.

## mathsExplained.md brought up to date (2026-12-24) - DONE

At the owner's request, the stale parts noted in the previous entry were corrected against the
current engine (`h2h/models.py`, `h2h/stats.py`):
- 2.2: the scale's range is 0 to 150 (factor about 174), not 0 to 100.
- 4.1: faces other than 10-zone; the maximum per arrow comes from the face; simple setup chooses a
  round (Compound archers get its compound version); advanced setup is per archer, 25 m or less
  indoor. The old "single fixed WA720 target outdoors" text is removed. 4.2 says where indoor or
  outdoor comes from.
- 6.2: the ceiling is n times the top ring, not always 10n.
- 7.5: the pairing draw and the leaderboard points; distributions are constant per pass only when
  handicaps are not updated.
- New 7.6: the moving-average handicap update (formula, defaults, a worked example: 36.4).
- 8: the to-date and end handicap; the equivalent handicap feeds later passes when updating is on.
- 9: item 4 (handicap constant unless updated) and item 7 (no hard-coded 10) corrected.
- 10: code map rows for target selection, maximum score, tie-break, draw, outputs and updating.
Single match and teams are not added yet; they belong in the document when they are built (UI-41,
UI-47 add them to the maths page).

## UI-31: Maths page shell and KaTeX (2026-12-24) - DONE

What changed:
- Added `katex` 0.19.1 (exact pin, owner-approved, D19); `THIRD_PARTY_NOTICES.md` regenerated (`npm ci`, then
  `uv run python scripts/generate_third_party_notices.py`; 65 lines added).
- `web/src/maths/Tex.tsx`: a `Tex` component (`katex.renderToString`, `throwOnError: true`, so invalid
  LaTeX fails the tests) that also imports KaTeX's stylesheet; the fonts are emitted into `dist/assets`
  by Vite, so nothing comes from a CDN.
- `web/src/routes/Maths.tsx`: the page (title, a one-line intro, the "Show the full explanation" /
  "Hide the full explanation" button with `aria-expanded`, `Collapse` holding a placeholder equation).
  Loaded with `React.lazy` and a `Suspense` loader from `App.tsx` at `#/maths`.
- Navbar item "How it works" after Handicap calculator; links from the chart's "How the winner is
  decided" panel ("Read how it works in full"), the About page's first paragraph and Home's empty state.
- `e2e/routes.ts` gained the `maths` route (so the a11y/layout and screenshot specs cover it);
  `e2e/maths.spec.ts` new; `tests/maths-tex.test.tsx` new.

Verification:
- `uv run python -m pytest`: 1012 passed. `npm run typecheck`, `lint`, `format:check`: clean.
  `npm test`: 115 passed (3 new: KaTeX markup, display mode, invalid LaTeX throws).
- `npm run build`: KaTeX is in the maths route only. `dist/assets/Maths-*.js` (260 kB, 78 kB gzip)
  contains "katex" (3 matches) and `Maths-*.css` holds the KaTeX stylesheet; `index-*.js` and
  `index-*.css` (main) contain none.
- Playwright, chromium, `maths.spec.ts`, `shell.spec.ts`, `chart.spec.ts`: 17 passed. The new tests: the
  navbar opens `#/maths`; the full explanation is hidden until the button is pressed and hidden again by
  "Hide the full explanation", with a `.katex` element visible when open; the page (with the
  explanation open) requests nothing outside the site's origin except `cdn.jsdelivr.net`, `pypi.org` and
  `files.pythonhosted.org` (the existing Pyodide and PyPI hosts).
- Screenshots (1440x900 and 390x844, light and dark, closed and open, 8 files) taken; I looked at
  desktop-dark-open and phone-light-open. Both show the heading, the intro, the button (label flips to
  "Hide...") and the typeset equation under "The full explanation"; the navbar highlights "How it works";
  the phone layout is a single readable column with no horizontal scroll. The page is a skeleton until
  UI-32/33, so the remaining six were not inspected individually.

Notes:
- `npm ci` was run in `web/` as AGENTS.md says for dependency changes.
- Files in the checkout use CRLF; edits keep each file's existing endings.

## UI-32: Maths page, simple explanation and static figures (2026-12-24) - DONE

What changed:
- `scripts/maths_figures.py` (run with `uv run python scripts/maths_figures.py`, `--check` to verify)
  computes the figure data through the engine (`h2h.models.RoundSetup`, `h2h.stats`,
  `h2h.outputs.percentile_pair_text`) for WA 18m, 12 arrows, handicaps 30 and 50, scores 108 and 95, and
  writes `web/src/maths/figures.json` (committed; added to `web/.prettierignore`). The target scatter is
  deterministic (36 arrows per handicap at the Rayleigh quantiles, golden-angle placement), so no random
  numbers. Display strings (means, percentiles, sigma) come from the script, so the page formats nothing.
- Components in `web/src/maths/`: `StaticChart` (Chart.js lines, optional shaded area and dashed marker,
  no interaction, themed from the scheme, canvas with `role="img"` and `aria-label`), `TargetDiagram`
  (hand-drawn SVG face with arrow dots, `role="img"`), `Figure` (`figure` and `figcaption`),
  `SimpleExplanation` (the text and four figures: arrow scatter, the two pass distributions, the two
  distributions moved to the same average, the percentile shading in two panels).
- Sections: What a handicap is; A handicap predicts a spread of scores; Why adding points does not work;
  The percentile method; Ties; Updating handicaps. No equations. Single matches and teams are not yet
  mentioned (those features do not exist yet; UI-41 and UI-47 add them). The live demo section is UI-34.
- Page width is now `42rem` (about 75 characters a line) for readable text.

Verification:
- pytest 1014 passed (new `tests/test_maths_figures.py`: the script reproduces the committed JSON to a
  relative 1e-9, and the data match the worked example in `mathsExplained.md` 7.2 and 6.3). Typecheck, lint,
  format check clean; Vitest 115 passed.
- Playwright chromium `maths.spec.ts`: 4 passed (and 4 screenshot tests with SCREENSHOT_DIR): each of the 4
  figures is visible with a non-empty caption and drawings with an accessible name; canvases have a size;
  the simple section has no `.katex` element; no off-site requests.
- Screenshots (1440x900 and 390x844, light and dark; I looked at desktop-light and phone-dark, full page):
  the text column is centred at a readable width; the two target faces show a tight blue scatter and a
  wider red scatter; both distribution charts read clearly with legends, axis titles and light fills; the
  percentile figure shows the area up to the score shaded with a dashed marker, side by side on desktop and
  stacked on the phone; captions are legible. In dark mode the chart text and grid are light and the
  figures remain readable; the target faces stay light grey (fixed colours) with coloured dots visible.
  Minor: in the desktop percentile figure the left panel's top y ticks (0.17, 0.15) sit close together.

Spec discrepancies and notes:
- `mathsExplained.md` quotes the handicap 30 pass mean as 110.85 (6.2) and 110.9 (7.1, 7.2); the engine
  gives 110.847, which one decimal place shows as 110.8. The page quotes the engine's text (110.8).
- The caption text of the first figure says "about two thirds of arrows" land within sigma_r (the
  Rayleigh tail 1 - e^-1 = 63%).

## UI-33: Maths page, full explanation (2026-12-24) - DONE

What changed:
- `web/src/maths/FullExplanation.tsx`: the derivation, built from `mathsExplained.md` and typeset with
  KaTeX, in twelve numbered sections: the big picture; handicap to group size (with a worked example);
  where one arrow lands (bell curve, Rayleigh distance, and an optional derivation with the ring-area
  argument); rings, arrow thickness and the line-cutter rule; the one-arrow distribution (worked table for
  handicap 30, the mean shortcut); the pass by convolution (the two-arrow table, mean and spread);
  percentiles, why they are fair, ties (percentile, then score, then closest to the middle) and the
  round robin; the moving-average handicap update (with the 36.4 example); score to handicap (the
  equivalent handicap and its caveat); the table of symbols; Limitations; a numbered References list.
- `web/src/maths/symbols.ts`: the symbol table's data (43 rows).
- `Tex.tsx`: display equations scroll sideways inside their own box (focusable only when they overflow);
  tables are labelled, focusable scroll regions. The page's `Maths.tsx` now holds `FullExplanation` in the
  `Collapse`.
- Symbols renamed against `mathsExplained.md` to avoid clashes: the per-direction spread is tau, the tail
  probability is q_k, the pass total is T_n. Single matches and teams are not covered yet (UI-41, UI-47).
- No code names: neither app functions or files, nor archeryutils outside the reference list.

Verification:
- pytest 1014 passed; typecheck, lint, format check clean; Vitest 117 passed (new
  `tests/maths-full.test.tsx`: every symbol in the page's equations, read from KaTeX's TeX annotation, is
  defined in the symbol table; no code names in the rendered simple and full text; "archeryutils" appears
  only in the reference list). The symbol check treats the subscript as significant only for sigma, mu and
  H (so sigma_r, sigma_n and H_0, H_r stay distinct) and otherwise matches by letter, so one row covers an
  index family such as q_k and q_{k-1}.
- Playwright chromium `maths.spec.ts`: 7 passed (new: the open page has no code names, the symbol table and
  References heading, headings never skip a level; at 390 px the open page does not scroll sideways and
  axe finds no serious or critical violations, light and dark). The axe test found two real problems that
  are fixed: wide scrollable equations and table containers were not keyboard reachable
  (`scrollable-region-focusable`).
- A first phone screenshot was 713 px wide: the long sigma_theta equation widened the page. Fixed by the
  scrolling box and by splitting that worked equation over two lines; the final phone screenshot is 390
  px wide.
- Screenshots (open state, 1440x900 and 390x844, light and dark; I looked at desktop-light sections 1 to 3
  and phone-dark sections 10 to 12): equations are crisp and centred, boxed results are outlined, tables
  are bordered with captions beneath, the symbol table reads cleanly on the phone, the numbered Limitations
  and References are legible.
- References checked on 2026-12-24 (HTTP): Lane 2013 PDF (jackatkinson.net) 200, application/pdf; Archery
  Geekery "Handicap System Maths" 200 and the page title matches; archeryutils GitHub repository 200;
  Park 2014 DOI 10.1177/1754337114539308 redirects to SAGE (403 to a script, as SAGE blocks bots) and
  Crossref confirms the title, author (Park), 2014 and the journal (Proc IMechE Part P). The page links the
  DOI form `https://doi.org/10.1177/1754337114539308`, not the `%2F` form in `mathsExplained.md`.

Spec discrepancies and notes:
- `mathsExplained.md` 7.1 says A wins "about 99.9%" on raw scores; the engine gives 99.84% (and 0.08%
  ties). The page says "more than 99.8%". `mathsExplained.md` 6.2 and 7.2 say 110.85 / 110.9 for the mean of
  a handicap 30 pass; it is 110.8497, written 110.85 in the full explanation and 110.8 in the simple one
  (computed with one decimal place by the engine's rounding). I suggest correcting 7.1 in the markdown.
- The page cites "Archery Geekery" for the equations (reference 2) but the simple explanation does not link
  it, per the spec that the page be complete without any link.

## UI-34: Maths page, live demo (2026-12-24) - DONE

What changed:
- `h2h/bridge.py`: new command `maths_demo(round_codename, handicap_a, handicap_b, n_arrows, score_a=None,
  score_b=None)` (numpy-style docstrings, helpers `_demo_handicap` and `_demo_archer`), registered in
  `_COMMANDS`. It uses `RoundSetup(...).target`, `stats.per_arrow_pmf`, `n_pass_score_distribution`,
  `percentile`, `decide_pass_winner` and `outputs.percentile_pair_text`, so the numbers are an event's.
  Returns the plot ranges (`chart_data._display_range`, widened to include a score), each archer's
  `handicap`, `mean`, `mean_text`, `distribution`, `score`, `percentile`, `percentile_text`, plus
  `winner` ("a", "b", "tie") and `summary` ("B wins on percentile.", "A wins on raw score." or the tie
  sentence). Validation errors: unknown round, handicap not a number in 0 to 150 (booleans, text and NaN
  refused), arrows not a whole number from 1 to the round's arrows, scores not whole numbers from 0 to
  the pass maximum. The compound variant is not used (the demo is not about bowstyle).
- `web/src/maths/Demo.tsx`: round `Select` (the Stage 1 list from `options`), two handicap inputs, two
  optional score inputs, arrows in the pass; the chart (reusing `StaticChart`, shaded areas and markers
  when scores are given), the averages and percentiles as text, and the winner `Alert`. While `options`
  or the answer is loading it shows a status line or skeleton; the rest of the page does not use the
  engine. `SimpleExplanation` takes the demo as a slot (heading "Try it yourself"), so its text never
  waits and Vitest renders it without the engine. Types added to `web/src/engine/types.ts`.
- `StaticChart` sets `data-peaks` on its canvas (the x of each curve's highest point) for the tests.
- Fixtures: `tests/bridge_fixtures.py` gained a `maths_demo` scenario (8 steps: no scores, one, both, a
  perfect tie, another round with a decimal handicap, three invalid inputs) and
  `tests/fixtures/bridge/maths_demo.json` was generated. The other fixtures were regenerated to check
  nothing else changed (only line endings differed) and restored from git. `test_bridge.py` (the round trip
  and the command list) and `test_bridge_fixtures.py` (the scenario lists that are for events) were
  updated, as the command-coverage tests require every command to appear.
- `Demo` loading text avoids the phrase "Getting the scoring engine ready", which the review-route helper
  waits for by exact text (a duplicate made it fail; found by `a11y.spec.ts`).

Verification:
- pytest 1031 passed (new `tests/test_maths_demo.py`: 16 tests; equality with `stats` called directly for
  distributions, means and percentiles, the worked example 18.9% and 62.6%, no scores, one score, a tie, 12
  invalid inputs, the JSON entry point). Typecheck, lint and format check clean; Vitest 118 passed (the
  bridge-fixture parity test now includes `maths_demo`).
- Playwright chromium `maths.spec.ts` (10 passed, plus the a11y spec's maths route): with the CDN for
  Pyodide blocked (engine never starts) the headings, text, the full explanation and its References are
  readable and the demo shows "Loading the demo"; with the engine, choosing WA 18m and entering scores 108
  and 95 gives "at percentile 18.9%" and "62.6%" and "B wins on percentile."; changing archer B's handicap
  to 40 changes `data-peaks` and removes 62.6%; no off-site requests.
- Screenshots (demo element, then whole page closed and open, 1440x900 and 390x844, light and dark); I
  looked at the demo on desktop-dark and phone-light. Desktop: the two inputs per row, the chart with
  both curves, shaded areas to 108 (blue) and 95 (red) and dashed markers, caption, the two result lines
  and the blue winner alert. Phone: single column inputs of normal height, the chart readable at 358 px
  with the legend stacked, the results and alert wrap cleanly; no horizontal scroll.

Notes and assumptions:
- Handicap inputs allow one decimal place (the app elsewhere works with decimals); arrows are capped at
  the round's arrows; a larger value typed is clamped by the field.
- The default round is the app's default simple round (Portsmouth), so the default demo curves differ from
  the WA 18m figures above it; choosing WA 18m reproduces those figures exactly.
- The demo does not store anything.

## UI-35: Feedback 9 review (2026-12-24) - AWAITING OWNER REVIEW

Checks (all on this branch, after UI-34):
- `uv run python -m pytest`: 1031 passed. `npm run typecheck`, `npm run lint`, `npm run format:check`:
  clean. `npm test`: 118 passed. `npm run build`: succeeded; KaTeX is only in the maths chunk
  (`Maths-*.js` 314 kB, 96 kB gzip, with its own CSS and fonts), the main `index-*.js` is 501 kB.
- Pyodide gate (`npm run gate`): GATE PASSED, 492 floats compared, largest relative difference 0.
- `THIRD_PARTY_NOTICES.md --check` and `scripts/maths_figures.py --check`: both up to date.
- Playwright, chromium, `maths.spec.ts`, `shell.spec.ts`, `chart.spec.ts`, `calculator.spec.ts`,
  `smoke.spec.ts`: 31 passed (the 4 screenshot tests are skipped without SCREENSHOT_DIR). The a11y spec's
  maths route also passed. webkit and mobile are left to CI after the owner pushes.
- Screenshots of the maths page at 1440x900 and 390x844, light and dark, with the full explanation closed
  and open, and of the demo, were taken (outside the repo, not committed) and reviewed across UI-31 to
  UI-34; what they showed is in those entries. In summary: the simple explanation reads as a single
  centred column with four figures and the demo; the full explanation opens below the button with
  centred equations, bordered tables and the symbol table; at 390 px nothing scrolls the page sideways
  (wide equations and tables scroll inside their own box); dark mode keeps charts and text legible.

What the owner should review (the content):
1. The wording of the simple explanation, especially "Why adding points does not work" (the argument is
   that the same points above or below average mean different things for archers with different
   spreads) and the claims "about twice as widely" and "3.5% wider per handicap point".
2. The full explanation's depth and the optional derivation in section 3; whether the tables of worked
   numbers (sections 2, 5, 6, 7) are too many for a phone.
3. The symbol table (43 rows) and the symbol renames against `mathsExplained.md` (tau for the per-direction
   spread, q_k for the tail probability).
4. The References (four entries, URLs checked, recorded in the UI-33 entry); the page links
   archerygeekery.co.uk only in the reference list.
5. Behaviour of the demo: default round Portsmouth, one-decimal handicaps, optional scores; the tie
   message ("the archer whose arrow is closest to the middle would win").
6. Not yet on the page (they do not exist yet): single match systems and team distributions (UI-41,
   UI-47); the simple explanation does not mention them.

Open items and discrepancies:
- `mathsExplained.md` 7.1 says "about 99.9%"; the engine gives 99.84% (the page says "more than 99.8%").
  The same file shows the handicap 30 mean as 110.85/110.9; the page says 110.85 in the full explanation
  and 110.8 in the simple explanation (from the engine, one decimal place of 110.8497). Suggest correcting
  the markdown.
- The UISpec asks for "about 70 characters" a line; the page is `42rem` wide (about 75 characters).
- To see it: `cd web; npm run dev`, then open `#/maths`.
## Task 77: Match-play decisions: sets, cumulative and shoot-off (2026-12-24) - COMPLETE

What changed:
- New `h2h/match_play.py` (added to `BUNDLE_MODULES` and the bundle whitelist test): pure functions
  `decide_set`, `set_match_state`, `decide_cumulative` and `decide_shoot_off`, with the small
  result types `SetDecision`, `SetMatchState` and `CumulativeDecision`. It imports only `h2h.stats`
  (distribution percentiles are computed by callers) and reuses `stats.PERCENTILE_REL_TOLERANCE`,
  `stats.decide_pass_winner` (the shoot-off chain, so `TieBreakRequired` is the existing one) and
  `stats.PassDecision`.
- Set: higher percentile wins 2 set points, then higher score, else a drawn set with 1 point each.
  `set_match_state` ends the match at `set_points_to_win` (the higher total if both have it) and
  reports a shoot-off as due when the totals are equal, at least one set was shot and both have at
  least `set_points_to_win - 1`.
- Cumulative: higher total percentile; equal percentiles go to the higher total (`decided_by`
  "total score", the one `decided_by` value the spec does not list); equal totals too: shoot-off.
- `tests/test_match_play.py`: 13 tests for the task's cases, the tolerance, short matches and the
  import rule.

Verification: `uv run python -m pytest`: 1025 passed. `npm run gate`: GATE PASSED (no scenario
change yet). `npm test` (Vitest): 112 passed. No bridge output changed, so no fixture regenerated.

Issues and notes:
- The task's example "5-4 then a drawn set gives 6-5" cannot arise from real sets: with 2 points for a
  win and 1 each for a draw the two totals always differ by an even number. The test builds the
  decisions by hand to check the totals rule, and says so.

Assumptions:
- With `set_points_to_win` of 1, no shoot-off is due before any set is shot (0-0 is level at
  `set_points_to_win - 1`), and a single drawn set (1-1) makes one due.

## Task 78: Single match and series model (2026-12-24) - COMPLETE

What changed:
- New `h2h/single_match.py` (in `BUNDLE_MODULES` and the bundle whitelist test) with `MatchSettings`,
  `SingleMatch`, `Series`, `ShootOff`, `MatchState` and `MatchStateError`. A new module rather than
  `models.py`, to keep the model files free for the team tasks; it reuses `resolve_target`,
  `max_arrow_score`, `RoundSetup`/`TargetSetup` from `models` and the distributions from `stats`.
- `MatchSettings(system, arrows_per_end, set_points_to_win, n_ends)`: whole numbers 1 to 30 with the
  messages "Arrows per set must be a whole number from 1 to 30, got N." (also "Arrows per end", "Set
  points to win", "Number of ends"); defaults 3 / 6 / 5 are constants (`DEFAULT_*`).
- `SingleMatch(settings, archers, target_setup, handicaps=None)`: exactly two competitors; per
  competitor a per-arrow pmf at the match's handicap, cached distributions of 1, `arrows_per_end` or
  `k * arrows_per_end` arrows. `record_end(scores, index=None)` enters the next set or end or corrects
  the latest (anything else, or anything once a shoot-off is entered, is a `MatchStateError`);
  `record_shoot_off(scores, closest)` (only when due; `stats.TieBreakRequired` on a full tie);
  `state()` derives set points, winner, `decided_by` ("sets", "total percentile", "total score",
  "shoot-off"), `shoot_off_due`; `match_handicap(i)` (None for 0 or nothing entered);
  `updated_handicaps()` (1 dp, 0 to 150, 150 for a total of 0).
- `Series(settings, archers, target_setup)`: `matches`, `modes` ("start", "same", "updated"), `rematch(mode)`
  (needs a decided latest match), `tally()` (matches won).
- `MatchStateError` subclasses `ValueError`; the bridge will map it to the `state` code and plain
  `ValueError` to `validation`.
- `tests/test_single_match.py`: 16 tests (settings limits, two competitors, score ceilings including a
  5-zone face, correction rules, shoot-off, cumulative decisions and running percentiles, match
  handicap, rematch modes, clamping, tally).

Verification: `uv run python -m pytest`: 1041 passed;
`npm run gate`, `npm test` run as for task 77 (the bridge is not touched, so no fixture changes).

Assumptions:
- Correcting the latest set or end is allowed even after the match is decided (it may reopen it), but
  not once a shoot-off has been entered (only the shoot-off is then correctable).
- Score errors name the competitor: "Ann's set score must be a whole number from 0 to 30, got 31."

## Task 79: Single match outputs and exports (2026-12-24) - COMPLETE

What changed:
- New `h2h/match_outputs.py` (added to `BUNDLE_MODULES` and the whitelist test; it imports only
  engine modules): `match_rows(match)` (set system: set, scores, percentiles, set points earned and
  running; cumulative: end, scores, running totals, running total percentiles), `shoot_off_row`,
  `match_handicap_texts`, `result_line` ("Ann won 6-2 on set points.", "Ann won on total percentile
  (87.3% to 40.1%).", "Ann won on total score (...); the total percentiles were equal.", "Ann won the
  shoot-off (higher percentile) after 5-5 on set points." / "... after equal totals."), `tally_text`
  ("Ann 2 - 1 Ben"), `handicap_used_text`, `match_results_csv(series, now)` and `match_report_pdf(series,
  now)`. Percentile text uses `outputs.percentile_pair_text`; the CSV, PDF table, stamp and Latin-1
  helpers are those of `h2h.exports`; fpdf2 stays lazily imported.
- CSV `match-results`: the header of AISpec 5.10; a row per competitor per set or end (percentile a
  plain number as in the other CSVs; last column running set points or running total); `Shoot-off`
  rows only for a match with one; `Match handicap` rows (individuals only) for a match with at least one
  set or end.
- PDF: title, stamp, settings line, the tally, then per match the handicaps used, the result line (or
  "Not decided yet."), its table, any shoot-off line and the match handicaps.
- `tests/test_match_outputs.py`: 11 tests (rows and result lines for 6-2, a shoot-off and cumulative,
  CSV header and rows, shoot-off rows, empty series, PDF via pypdf, lazy fpdf2).

Verification: `uv run python -m pytest`: 1052 passed; `npm run gate`: GATE PASSED; `npm test`: 112 passed.

Spec discrepancies / assumptions:
- AISpec says "decided_by: sets | total percentile | shoot-off"; the cumulative step after equal
  percentiles is reported as "total score" (the amended Assumption 68 says it is decided by the higher
  total).
- The task's "6-5 match after a shoot-off" cannot occur (see task 77 note: set points differ by an even
  number); the shoot-off case is tested from 5-5, which is when the shoot-off is shot.
- The `Match handicap` row has the handicap in the `Score` column (empty for a total of 0); the
  specification names no column for it.

## Task 80: Single match chart data (2026-12-24) - COMPLETE

What changed:
- `h2h/chart_data.py`: new `build_match_chart_data(match)`; it reuses `_display_range`, `_MARKER_MARGIN`
  and the pair chart's one-point-per-whole-score curves. Payload: `system`, `arrows` (arrows in the
  plotted distributions), `competitor_a` / `competitor_b` (`name`, `legend` "Name (handicap H)" with H
  as `{:g}`, `markers` `[{"label", "score"}]`), `distribution_a` / `distribution_b` (`[{"x","y"}]`),
  `x_min`, `x_max`, `y_max`.
- Set system: the one-set distribution and markers "S1".."Sn" for every set shot. Cumulative: the
  distribution of the arrows shot so far (one end's before any end is entered) and one "T" marker per
  competitor at the running total (none before the first end); after the last end it is the match
  total's distribution. The x-axis covers every marker with a margin.
- `tests/test_match_chart_data.py`: 4 tests (S1 to S3 on 3-arrow curves; T markers on the 6- and
  15-arrow curves; axis coverage with a 0 and a 30; JSON without NaN).

- `web/scripts/pyodide-gate/run-gate.mjs` loads its own module list (not `BUNDLE_MODULES`); `chart_data`
  now imports `single_match`, so the gate failed with ModuleNotFoundError until `match_play.py`,
  `single_match.py` and `match_outputs.py` were added to its `H2H_MODULES`.

Verification: `uv run python -m pytest`: 1056 passed; `npm run gate`: GATE PASSED (after that fix); `npm test`: 112 passed.

Notes: a shoot-off has no chart (AISpec 5.10); the payload ignores it.

## Task 81: Bridge: single match documents and commands (2026-12-24) - COMPLETE

What changed (`h2h/bridge.py`):
- Schema version 3 (`SCHEMA_VERSION = 3`, readable 1 to 3). Every document has `format`
  ("round_robin" | "single_match"); `validate_document` migrates a version 1 or 2 document to
  version 3 with `format` "round_robin", nothing else changed (the web storage migrations are
  untouched). A version 3 document needs a known `format`.
- Single match document: `setup` has only `stage` (0 to 2), `setup_mode`, `target` and `match`
  (`system`, `arrows_per_end`, `set_points_to_win`, `n_ends`; None before Stage 1); `archers` (the two
  competitors, empty before Stage 2) and `series` (empty before Stage 2, then one entry per match:
  `handicap_mode` "start" | "same" | "updated", `ends` as `[{"0": int, "1": int}]`, `shoot_off` None or
  `{"scores", "closest"}`). Rematch handicaps are never stored: `rebuild_series` replays the series, calling
  `Series.rematch` in the stored mode. Status: "setup" below stage 2, otherwise "complete" while the
  latest match is decided and "running" otherwise; `validate_document` replays and enforces this.
- Commands (all through `call`, ok/error envelope, `allow_nan=False`; the existing round robin commands are
  unchanged apart from refusing a single match document with a `state` error, and the reverse):
  `new_document(event_id, now_iso, format="round_robin")`, `apply_match_setup(doc, form)`,
  `apply_stage2(doc, archers, updating, seed)` (for a single match: two rows, `updating` and `seed`
  ignored, submitting starts the first match), `single_match(doc)`, `record_end(doc, index, scores)`,
  `record_shoot_off(doc, scores, closest)`, `rematch(doc, mode)`, `series_results(doc)`,
  `match_chart(doc, match_index)`, and the export kinds `match_results_csv` and `match_report_pdf`
  (`match-results_<stamp>.csv`, `match-report_<stamp>.pdf`). `options()` gained `formats` and `match`
  (systems, length limits 1 to 30, defaults 3 / 6 / 5).
- Errors: score and setting problems are `validation`; entries refused by the match state (decided, shoot-off
  due or entered, wrong index, rematch of an undecided match, no shoot-off due) are `state`; a tied shoot-off
  without `closest` is `tiebreak_required` (message "Percentile and score are tied. Tick which competitor's
  arrow was closest to the middle, then save again.").
- Refactor: `_checked_target` extracted from `_checked_setup` (shared by both document kinds); `_not_started`
  takes the expected format; `_format_error`. No behaviour change for round robins.
- Tests: `tests/test_bridge_single_match.py` (56 tests: document stages, migration, happy path, validation
  and state errors for every command, replay equals the model, rematches, exports, `call` round trip, 25
  malformed-document cases); `tests/test_bridge.py` updated (see below); fixtures `single_match.json`
  and `single_match_cumulative.json` added to `tests/bridge_fixtures.py` (every new command, and the
  validation, tiebreak_required and state codes), whose normalisation also summarises the match report PDF;
  `web/tests/bridgeFixtures.ts` mirrors that normalisation.
- Pyodide gate: `web/scripts/pyodide-gate/scenario.py` gained a `single_match` output (a set system series with a
  5-5 shoot-off needing closest, an updated rematch, a zero-total updated rematch giving 150, and a cumulative
  series on advanced targets with a same rematch: rows, result lines, handicaps, chart, CSV, PDF summary).
  Golden regenerated (`uv run web/scripts/pyodide-gate/scenario.py`): insertions only, 785 floats compared.

Intended changes to existing tests and fixtures:
- Every round robin fixture changed only by `"schema_version": 2` -> `3` and the new `"format": "round_robin"`
  key in each document; `calculator.json` also gained the `formats` and `match` keys of `options()`.
  Regenerated with `uv run python -m tests.bridge_fixtures`.
- `tests/test_bridge.py`: the `_document` helper builds version 3 documents with a format; the version 1 test
  now expects version 3 plus `format`; the "schema version 3 is not supported" case became version 4; the
  round-trip test also drives the new commands; two tests added (version 2 migration, unknown format).
- `tests/test_bridge_fixtures.py`: the "every scenario saves matches / exports three files" checks skip the two
  single match scenarios (they have their own commands).

Verification: `uv run python -m pytest`: 1116 passed. Bridge fixtures test included in that run. `npm run gate`:
GATE PASSED (the gate's own module list in `run-gate.mjs` already updated in task 80). `npm test` (Vitest): 114
passed (the two new fixtures replay through Pyodide). `npm run typecheck`, `npm run lint`, `npm run format:check`
clean. Playwright not run (owned by the UI agent).

Spec discrepancies and assumptions:
- UISpec 5.2 lists `setup.match` with no `update_handicaps`, `n_lookback` or `start_weight`; they are omitted
  from a single match document (updating is not offered, Assumption 73).
- UISpec 5.4 describes `apply_match_setup` as Stage 1 only; Stage 2 reuses `apply_stage2` (it takes two rows and
  starts the match) rather than adding a command. The UI passes `updating` = {} and any integer `seed`.
- `new_document` keeps `format` optional (default "round_robin") so existing callers still work; the UI must
  always pass the user's choice.
- `record_end` takes `index` = None as "the next one" as well as the integer; a correction is only of the latest
  set or end, and not once a shoot-off has been entered.
- The match handicap row of the CSV puts the value in the `Score` column (task 79).
- TypeScript types in `web/src/engine/types.ts` still say `schema_version: 1 | 2` and have no `format` or new
  command types: the UI agent's task.
## Task 82: Team score distributions (2026-12-24) - COMPLETE

- What changed: `h2h/stats.py` gains `team_score_distribution(members, n_pass)` and
  `team_max_score(members, n_pass)`. `members` is a list of `(handicap, target)` pairs. Each member's
  total is `n_pass_score_distribution(per_arrow_pmf(handicap, target), n_pass)`; the members' totals are
  convolved with `numpy.convolve`. The result is a `{score: probability}` dict, so `percentile` works on
  it unchanged. The maximum is the sum of each member's `n_pass` times their best arrow score. No new
  module, so `BUNDLE_MODULES` is unchanged (`stats` is already bundled). `models.py` and `bridge.py`
  are untouched.
- Tests (`tests/test_stats.py`): a team of one equals the archer's pass distribution; the team mean and
  variance equal the sums over three members on two faces (rel 1e-9); two members on different faces
  (compound and recurve WA 18) equal the explicit convolution and the maximum is the sum of maxima;
  an empty team and a non-positive arrow count raise `ValueError`.
- Verification: `uv run python -m pytest`: 1015 passed, 1 failed on the first run
  (`test_every_command_round_trips_through_call_as_json`, a PDF byte comparison); it passes alone, with
  and without this change, so it is timing-dependent (the PDF filename timestamp), not caused by this task.
  The Pyodide gate, Vitest and Playwright were not run: the change only adds functions to `stats.py`.
- Assumptions: scores per arrow are whole numbers (as in `n_pass_score_distribution`).
- Note: the worktree was created from `main`; I fast-forwarded it to `feedback-9-12-spec` before starting.
## Task 83: Team round robin event (Feedback 11) (2026-12-24) - COMPLETE

- What changed (`h2h/models.py` only): `Team(name, members: list[Archer])`; `members_of`; constants `MIN_TEAM_SIZE`
  2, `MAX_TEAM_SIZE` 6, `DEFAULT_TEAM_SIZE` 2; `default_team_arrows(team_size)` (3 for a pair, else 2);
  `team_arrow_options(total_arrows, team_size)` (every `k` with `team_size * k` dividing the total) and
  `nearest_team_arrows(total, size, wanted)` (nearest valid `k`, the smaller on a tie). `Event` accepts a list of
  `Team`s in place of archers: `n_pass` is then the arrows per archer per pass `k`, `pass_arrows` is
  `n_pass * team_size` (equal to `n_pass` for archers), `is_team_event` and `team_size` say which kind it is,
  `member_handicaps(i)` lists a team's starting handicaps. A team's `distribution_for` is
  `stats.team_score_distribution` over its members (each on their own target, resolved from the member's own
  setup or the shared one), `max_score_for` is `stats.team_max_score` (as an int), the score check uses it with the
  whole team pass length in the message ("between 0 and 60 for a 6-arrow pass"), and `PassResult.handicap` is None.
  The schedule, byes, sitting out, the winner rules and the closest-to-the-middle tie-break are the existing
  code unchanged. `handicap_for` raises for a team (no single handicap).
- Refusals in `Event`: mixed archers and teams, teams of different sizes, a size outside 2 to 6, and
  `update_handicaps` for teams (Assumption 77).
- Tests (`tests/test_team_event.py`, 16): the valid `k` lists (60 arrows: pairs 1, 2, 3, 5, 6, 10, 15, 30; teams of
  4 exclude 2), snapping, a 60-arrow event of pairs with `k = 3` has 10 passes of 6 arrows, the team distribution
  and maximum (also with members on different targets), a 3-team event with byes shot and a 5-team sat-out event run
  to completion with one winner per paired pass, handicaps None, score range errors, the tie-break, the refusals
  above, and that individual events are unchanged.
- Verification: `uv run python -m pytest`: 1136 passed. `npm run gate`: GATE PASSED (785 floats compared).
- Where the row-numbered messages live: the task's "repeated team name or member name, team size 1 or 7, `k`
  that does not divide the total are refused with messages naming the rows" are bridge-level form checks (they need
  row numbers), implemented and tested in task 86, together with the valid-`k` command the UI uses.
- Assumptions: `team_arrow_options` also lists `k` whose pass is the whole event (one pass); the schedule builders
  are given passes per team `total_arrows / (team_size * k)`. A tie between two nearest valid `k` snaps to the
  smaller (the spec says only "nearest").
## Task 84: Team outputs and exports (Feedback 11) (2026-12-24) - COMPLETE

- What changed: `h2h/outputs.py`: separate frozen dataclasses for teams, so no handicap field exists at all:
  `TeamLeaderboardRow` (`rank, archer_index, name, points, passes_decided`), `TeamResults` (`archer_index, name,
  members` as `(name, starting handicap)` pairs, `arrows_shot` using `Event.pass_arrows`, `total_score`, `rows`,
  `averages`), `TeamResultRow` (`pass_number, opponent, score, percentile`), `TeamAverages` (`score, percentile`) and
  `TeamPassTableRow` (`archer, score, percentile, winner`). `leaderboard`, `archer_results` (dispatching to the new
  `team_results`) and `pass_table_rows` return them for a team event and are unchanged for archers.
  `h2h/exports.py`: a team leaderboard CSV `Rank,Team,Points,Passes decided,Exported`; a team results CSV
  `Team,Pass,Opponent,Score,Percentile (%),Exported`; the PDF says "N teams of S, k arrows per archer per pass (P per
  team)", has the leaderboard `Rank, Team, Points, Passes decided`, and per team a heading with the total score, a
  "Members: Ann (handicap 30), Abe (handicap 45)" line and a table `Pass, Opponent, Score, Percentile` with the
  Average row (new `_team_sections`). `h2h/chart_data.py`: the legend of a team is "Archers A (handicaps 30, 45)"
  (members in order, `{:g}`); the curves and maxima already came from `Event.distribution_for`/`max_score_for`.
- Tests (`tests/test_team_outputs.py`, 7): leaderboard rows and ranks of a 3-team event with byes shot (and the
  dataclass fields, which hold no handicap), team results (members, rows, averages, arrows shot), the pass table
  rows, the CSV headers and rows (no cell mentions a handicap), the individual headers unchanged, the PDF text
  (members with handicaps, "Team" wording, no to-date or end handicap) and the chart legend.
- Verification: `uv run python -m pytest`: 1143 passed. The Pyodide gate and Vitest are unaffected until the bridge
  can build team events (task 86) and were run there.
- Assumptions: the team results CSV does not list the members (the spec asks for "Team" headers and no handicap
  columns; the members are in the PDF and the bridge view). `opponent` for a bye pass is still "bye".
## Task 85: Team single match (Feedback 11) (2026-12-24) - COMPLETE

- What changed: `h2h/single_match.py`: `SingleMatch` and `Series` accept two `Team`s (`is_team`; archers and teams
  mixed, or teams of different sizes, are refused). For teams `arrows_per_end` is per member, `distribution(c, n)`
  is `stats.team_score_distribution` of `n` arrows per member (so a set or end, a cumulative total and the
  shoot-off, `n = 1`, are the team distributions), the maxima come from the new `max_total(c, n)`
  (`max_arrow` and `max_end_score` now call it; unchanged for archers), `handicaps` holds each team's member
  handicaps as a tuple, `match_handicap` is None and `updated_handicaps` / `Series.rematch("updated")` raise
  `ValueError` ("Updated handicaps are not available for teams: choose the same handicaps."); `same` works.
  Constants `TEAM_DEFAULT_ARROWS_PER_END` 2, `TEAM_DEFAULT_SET_POINTS_TO_WIN` 5, `TEAM_DEFAULT_N_ENDS` 4.
  `h2h/match_outputs.py`: a team results CSV drops the `Handicap used` column and the `Match handicap` rows; the
  PDF heading has no handicaps, lists each team's members with starting handicaps, and has no match handicap line.
  `h2h/chart_data.py`: the match chart's maximum uses `max_total` and a team's legend is "Reds (handicaps 30, 40)".
  The set, cumulative and shoot-off decision rules are unchanged (`h2h/match_play.py` is untouched).
- Tests (`tests/test_team_match.py`, 7): the team defaults; end distributions and maxima; four drawn sets in a first
  to 5 match give 4-4 and a shoot-off on the one-arrow-per-member team distribution (limit 20, tie needs closest);
  a cumulative team match; `updated` refused and `same` kept; mixed or uneven competitors refused; the CSV, PDF and
  chart legend of a team match.
- Verification: `uv run python -m pytest`: 1150 passed. The Pyodide gate and Vitest run with task 86 (the bridge
  cannot build team matches yet).
- Assumptions: the shoot-off of a drawn-level team set match happens at one set point short of the target on both
  sides (4-4 for first to 5), exactly as for archers (5-5 for first to 6), the existing `match_play` rule.
  The `ValueError` for `updated` is a `validation` error in the bridge, not `state`: it is a choice never offered
  to teams, not a state the match is in.
## Task 86: Bridge: team documents (Feedback 11) (2026-12-24) - COMPLETE

- What changed (`h2h/bridge.py`): schema version 4. `setup.competitors` ("individual" | "team") and `setup.team_size`
  (2 to 6, else null) in both formats; a team document stores `teams: [{"name", "members": [archer entry, ...]}]` in
  place of `archers` (same position in the document); in a team round robin `setup.n_archers` is the number of teams
  and `setup.n_pass` the arrows per archer per pass `k` (`team_size * k` must divide `total_arrows`; `schedule_for`
  uses the team pass). `validate_document` migrates version 1, 2 and 3 documents to 4 as individuals with nothing else
  changed, and checks team documents (size, member counts, no updating for teams). `rebuild_event`/`rebuild_series`
  build `Team`s through `_entered`.
- Commands. `apply_stage1(doc, form)`: form also takes `competitors` ("individual" default | "team") and `team_size`
  (default 2); for teams `n_archers` is the number of teams and `n_pass` is `k`. Data gains `competitors` and, for
  teams, `valid_arrows_per_archer`. New `team_arrows(total_arrows, team_size)` returns `{"valid": [k...], "default":
  nearest valid k to the default (smaller on a tie) | null, "default_wanted": 3 for a pair else 2, "passes": {k:
  passes per team}}`. `options()` gains `competitors`, `teams` (`min_size`, `max_size`, `default_size`,
  `default_arrows`) and `match.team_defaults` (2 / 5 / 4). `apply_match_setup(doc, form)`: form takes `competitors` and
  `team_size`; data is `{"competitors", "document"}`. `apply_stage2(doc, archers, updating, seed)`: for teams each
  row is `{"name": team, "members": [member rows]}`; errors carry `row` (team), `member` (0-based, null for the team
  name) and `field`, with messages "Team 2, member 1: ..." / "Team 2: a team name is required." / "Teams 1 and 3 have
  the same name ('x'). ..." / "Team 1, member 1 and Team 3, member 2 have the same name ('x'). ..."; updating is refused
  (`field` "update_handicaps"). An individual's errors are unchanged (no `member` key). Every view command
  (`stage2_info`, `pairings`, `overview`, `match`, `record_match`, `results`, `archer_results`, `single_match`,
  `record_end`, `record_shoot_off`, `rematch`, `series_results`) reports `competitors` at the top level of its data
  ("competitors" inside a single match view is still the list of the two competitors). Chart payloads do not carry
  it (the legend already names a team's members' handicaps). Team views: no `starting_handicap`, `to_date_handicap`,
  `start_handicap`, `handicap` fields; pass table rows are `{archer, score, percentile, winner}`; match view archers
  and single match competitors carry `members: [{"name", "handicap"}]`; `archer_results` sections are `{archer_index,
  name, members, total_score, arrows_shot, rows, average}`; `overview.n_pass` is the team's whole pass with
  `team_size` and `arrows_per_archer` added; `pairings` adds `members` per schedule position; team single match
  `match_handicaps` is null and `rematch.modes` is ["same"] with `handicaps` null; `rematch("updated")` for teams is a
  `validation` error; a tie says "Tick which team's arrow was closest to the middle". Exports: the same kinds;
  the team results CSV is named `team-results_<stamp>.csv`.
- Tests: `tests/test_bridge_teams.py` (48): `team_arrows`, Stage 1 (size 1 or 7, a `k` that does not divide, one
  team, bad competitors), Stage 2 row/member/field errors and repeated team and member names, advanced targets, a
  team round robin replayed from its document equal to an `Event` built directly, views without handicaps, ties,
  exports, document validation, team single match (replay equals the model, 4-4 shoot-off, `updated` refused, `same`
  rematch, exports without handicaps). New bridge fixtures `team_round_robin.json` and `team_single_match.json`
  (every scenario list updated; `team_arrows` is covered) and a `team` and `team_match` output in the Pyodide gate
  (`scenario.py`; golden regenerated: insertions only, 940 floats compared).
- Intended changes to existing tests and fixtures: every committed fixture changed only by `schema_version` 3 -> 4, the
  two new `setup` keys, and the new `competitors` key in view results (`calculator.json` also by the new `options()`
  keys). Regenerated with `uv run python -m tests.bridge_fixtures`. `tests/test_bridge.py`: the document helper and
  `SIMPLE_SETUP` are version 4 with the new keys; the version 1 and 2 migration tests expect version 4 (input without
  the keys); a version 3 migration test added; "schema version 4 is not supported" became 5; `stage2_info` expects the
  new keys; the round trip test also calls `team_arrows`. `tests/test_bridge_single_match.py`: schema 4, the setup
  keys, `options()` keys, `single_match(doc)` including `competitors`. `tests/test_bridge_fixtures.py`: the single
  match skip list includes `team_single_match`.
- Verification: `uv run python -m pytest`: 1201 passed. `npm run gate`: GATE PASSED (940 floats). `npm test` (Vitest): 116
  passed (the two new fixtures replay through Pyodide). `npm run typecheck`, `npm run lint`, `npm run format:check`
  clean. Playwright not run.
- Spec discrepancies and assumptions: UISpec 5.4 does not list `team_arrows` (added so the UI can offer only valid
  `k` before Stage 1 is submitted; its `valid` list is also returned by `apply_stage1`). UISpec 5.2 says a team document
  has `n_pass` holding `k`: `n_archers` keeps meaning "number of competitors" (teams). `competitors` is a top-level data
  key on views, not on chart payloads. The file name of the team results CSV changed to `team-results_...` (the kind
  stays `archer_results_csv`). Team names and member names are compared case-insensitively after trimming, as
  archer names (Assumption 61); a team name may equal a member name. `validate_document` does not re-check name
  distinctness (it never did for archers). `web/src/engine/types.ts` still lacks all of Feedbacks 10 and 11: the UI
  agent's task.

## Merge: engine tasks 77 to 86 into feedback-9-12-spec (2026-12-24) - DONE

What changed
- Tasks 77 to 86 (single match and team engine) were built on a separate worktree branch while UI-31 to UI-35 were built here, then merged.
- Conflicts: `h2h/bridge.py` (both sides added commands at the same place; resolved by taking the engine side and re-adding `_demo_handicap`, `_demo_archer`, `maths_demo` and its `_COMMANDS` entry unchanged), `tests/bridge_fixtures.py` (both scenario sets kept), `tests/test_bridge.py` (the command-coverage test now calls and lists `maths_demo` alongside the single match and team commands), `tests/test_bridge_fixtures.py` (round-robin-only loops skip `maths_demo` and the match scenarios), and this logbook (both sets of entries kept).

Verification
- `uv run python -m pytest`: 1220 passed.
- `npm run typecheck`, `npm run lint`, `npm run format:check`: clean. `npm test`: 122 passed. `npm run build`: succeeded.
- `npm run gate`: GATE PASSED, 940 floats compared, largest relative difference 2.2e-16.
- `npx playwright test --project=chromium`: 128 passed, 188 skipped (screenshot tests, no `SCREENSHOT_DIR`), 0 failed.

Notes
- `web/src/engine/types.ts` still declares `schema_version: 1 | 2` and has no single match or team types; UI-36 onwards adds them. The running UI only creates round-robin individual documents, which the engine now saves as schema 4 with `format: "round_robin"` and `competitors: "individual"`.

## UI-35: Feedback 9 accepted by the owner; owner decisions on the engine (2026-12-24) - DONE

- The owner reviewed the Feedback 9 work and asked to continue; UI-35 is marked complete.
- Owner decisions on the points raised by tasks 77 to 86 (to be applied as task 87):
  1. Team arrows per archer: when two valid values are equally close to the wanted default, take the larger (60 arrows, teams of 4: default 3, not 1).
  2. Correcting the latest set or end after a match is decided may reopen it; once a shoot-off is entered only the shoot-off is correctable. Accepted as built.
  3. The "decided by" value "total score" for cumulative matches settled on the total: explanation sent to the owner; kept as built pending an answer.
  4. Add the `team_arrows` bridge command to UISpec.md 5.4.
  5. Team results CSVs gain a column listing the team's members.
  6. Task 77's test of "5-4 then a drawn set gives 6-5" uses scores that cannot happen with real sets (set points always differ by an even number); replace it with reachable values.
- Implementation order unchanged: UI-36 onwards (Feedback 10, 11, 12) continue.

## UI-36 (2026-12-24) - DONE

What changed: `EventDocument` is now a union (`RoundRobinDocument | SingleMatchDocument`) with the match types in `engine/types.ts`. New "What kind of event?" modal (`NewEventModal`, testids `format-round_robin`, `format-single_match`) opened by New event; the Home cards and Resume card show a format badge. Guards redirect across formats (match events use `/match` and `/series`, two setup stages); navbar and setup shell show Setup/Match/Results and two steps for a single match. IndexedDB accepts match documents (no `n_archers`). `Stage2` bowstyle helpers moved to `setup/bowstyle.ts`; round robin screens narrowed to `RoundRobinDocument`. Playwright config honours `E2E_PORT`.
Verification: Vitest guards, storage-db and storage-backup tests added; typecheck, lint, format clean; existing e2e specs (engine, full-event, resilience) updated to click `format-round_robin` after New event and pass.
Issues and notes: found and fixed a bug in `storage/backup.ts`: a bare event document with a `format` key was treated as a backup file; the accepted formats are now listed explicitly (test added).
Assumptions: `E2E_PORT` is a test-tooling addition so two agents can run Playwright at once.
Spec discrepancies: none.
Note: the UI-36 to UI-41 commits are not individually buildable (shared types and routes); the final tree is verified.

## UI-37 (2026-12-24) - DONE

What changed: `match/MatchStage1.tsx` (scoring system with no default, arrows per set / set points to win / ends from the engine defaults 3 / 6 / 5, simple or advanced round setup, draft "stage1", `apply_match_setup` with `competitors: "individual"`) and `match/MatchStage2.tsx` (two competitor cards, "Start match" via `apply_stage2`, seed 0, handicaps not updated).
Verification: `e2e/single-match.spec.ts` stage tests; screenshots reviewed (below).
Assumptions: Stage 2 uses two cards at every width rather than the round robin table. Bridge errors read "Row 2: ..." for the second competitor (engine wording, left as is). Teams are not built here: `competitors` is always "individual".

## UI-38 (2026-12-24) - DONE

What changed: `match/SingleMatchPage.tsx` and `match/MatchTable.tsx`: entry card (set or end), set-by-set or end-by-end table with percentiles, Edit on the latest row, shoot-off alert with closest-to-the-middle radio, result alert, "Handicaps this match" line and the set-points line.
Verification: single-match.spec (entry, validation, edit, shoot-off, decided, cumulative equal totals). Inputs are `readOnly` while a save is in flight (a fast fill during the previous save lost a value).
Issues and notes: the bridge prints out-of-range scores as "got 31.0" (engine float formatting); left unchanged, for the owner.

## UI-39 (2026-12-24) - DONE

What changed: `DistributionChart` extracted from `MatchChart`; `matchDatasets` in `chartSetup.ts`; `chart/MatchChartPanel.tsx` shows the set or end distributions with dashed lines for each shot, under the existing Graph view toggle, with a caption and "How the match is decided" collapsible.
Verification: `chart.test.ts` new tests; e2e chart test; chart screenshot reviewed.

## UI-40 (2026-12-24) - DONE

What changed: `match/RematchPanel.tsx` (same or updated handicaps, handicap previews shown as text under each button, no confirm modal), `match/SeriesResultsPage.tsx` (tally, one card per match latest first, Download menu), `MATCH_EXPORTS` / `exportsFor` for match CSV and PDF.
Verification: downloads test in single-match.spec (CSV, PDF). Fixed a real bug in `engine/host.ts`: `needsPdf` was true only for the round robin PDF, so the match PDF failed with "No module named 'fpdf'".
Issues and notes: the series test fixtures contain extreme values (for example a handicap 150 with a 0 score) because they come from engine fixtures, not real play.

## UI-41 (2026-12-24) - DONE

What changed: a "Single matches" section in the simple explanation (with a set figure, so five figures) and "10. Single matches" in the full explanation with a worked example; symbols added (n_e, M, N, W, x_A); Table of symbols, Limitations and References renumbered 11, 12, 13. `scripts/maths_figures.py` builds the set figure (3-arrow sets, A hcp 30 scores 27 = 40.8%, B hcp 50 scores 25 = 77.4%, B wins); `figures.json` regenerated; `mathsExplained.md` section 7.7 added with the same content.
Verification: pytest `test_maths_figures` (new), maths.spec updated (figures 4 to 5, "13. References", new single match section test; not weakened), Vitest symbol test.

## UI-42 (2026-12-24) - REVIEW

Checks run on the final tree: `uv run python -m pytest` 1221 passed; typecheck, lint, format:check clean; Vitest 136 passed; `npm run build` ok; `npm run gate` PASSED (940 floats, largest relative difference 2.2e-16); Playwright chromium `single-match`, `maths`, `a11y` (including every `sm-*` route, axe and no sideways scroll), `exports`: 65 passed, 4 skipped (screenshot tests without SCREENSHOT_DIR). Webkit and mobile are left to CI.
Screenshots (1440x900 and 390x844, light and dark; reviewed: modal, stage 1, stage 2, scoring, shoot-off, decided, cumulative, chart, series, maths): the modal shows two clear option cards on both widths. Stage 1 is a single card with the segmented system control, number inputs and Continue. Stage 2 stacks two competitor cards on the phone. The scoring page shows the entry card, with the table below it and the chart panel to the right on desktop (stacked on the phone). The shoot-off alert is orange and legible in dark mode; the decided page shows the green result alert and both rematch buttons with handicap previews. The chart shows two distributions with dashed set markers and legend. On the phone the tables are horizontally scrollable inside their cards (the last column is clipped until scrolled; no page-level sideways scroll, per the a11y spec). Series cards are latest first and readable in both themes. The maths page renders the new section; the full-page phone capture is too long to read in detail, the section is covered by maths.spec.
Open points for the owner: (1) the "got 31.0" wording; (2) in the series fixture a card showed "Ben -" as the final match handicap, from the extreme fixture values; I did not trace it further; (3) teams (UI-43 onwards) are not built.
Spec discrepancies: none beyond the assumptions above. UI-42 is left `completed: false` for the owner's review.
## Task 87: owner decisions on single match and teams (2026-12-24) - DONE

What changed
- Team arrows per archer default: `nearest_team_arrows` now takes the larger of two equally near valid values (60 arrows, teams of 4: valid 1, 3, 5, 15, default 3). `team_arrows`, the `options` defaults and Stage 1 snapping use it; no payload fields changed, only the `default` value.
- Team CSVs gain a `Members` column (names joined with "; " in team order) right after the team column: leaderboard `Rank,Team,Members,Points,Passes decided,Exported`; team results `Team,Members,Pass,Opponent,Score,Percentile (%),Exported`; team match results `Match,Competitor,Members,Set/End,Score,Percentile (%),Set points/Running total,Exported`. Individual CSVs unchanged.
- Task 77's test of "5-4 then a drawn set gives 6-5" replaced by 5-3 (sets A, B, A, then a drawn set) then a second drawn set gives 6-4 and A wins, built from `decide_set`; prd.json task 77 wording corrected.
- Specification: AISpec 5.10 (decided-by "total score", owner-approved), 5.11 (larger on a tie, Members column), section 6 (`decided_by` list), Assumption 70 note and new Assumptions 79 to 81; UISpec 5.4 (`team_arrows` command and Members column). prd.json task 87 added.

Verification
- `uv run python -m pytest`: 1220 passed.
- Bridge fixtures regenerated; diff is only `team_arrows` default 1 to 3 and the three team CSV contents (team_round_robin, team_single_match).
- `npm run gate`: PASSED after regenerating golden.json (diff: only the three team CSV strings). `npm test` 122 passed; `typecheck`, `lint`, `format:check` clean. Playwright not run.

Issues and notes
- Decision 2 (corrections reopening a decided match) recorded as an assumption; no code change. Once a shoot-off is entered only the shoot-off is correctable.
- `web/src/setup/divisors.ts` (individual arrows per pass snap) still takes the smaller on a tie; it is not a team control and was left unchanged.

Assumptions
- In the match CSV the "Competitor" column is the team column, so `Members` follows it.

## UI-43 (2026-12-24) - DONE

What changed
- `engine/types.ts`: team shapes (`DocumentTeam`, `TeamRow`, `TeamArrows`, `competitors` and `team_size` on both setups, `teams` on both documents, `member` on `BridgeError`, `options().teams`, the `team_arrows` command, `Stage1Form.competitors/team_size`).
- `app/teams.ts` (new): `isTeamEvent`, team row helpers used by Stage 2 (UI-44).
- `setup/Stage1.tsx`: a Competitors `SegmentedControl` (Individuals / Teams). With Teams: "Number of teams", "Team size (2 to 6)", "Total arrows (whole team)", and the slider becomes "Arrows per archer per pass" over the valid values from the bridge's `team_arrows` command (re-asked whenever the total or size changes), with the summary line "6 team arrows per pass, 10 passes" (passes from the bridge). The value follows the bridge's default (3 for a pair, else 2, snapped; the larger of two equally near) until the slider is moved (`k_touched`, kept in the draft), then snaps to the valid value nearest the choice (`teamsK` in `setup/divisors.ts`). An orange alert shows when no value fits the total. Wording follows teams (byes text, Simple and Advanced notes). `apply_stage1` gets `competitors` and `team_size`; "unchanged" also compares them. Changing Stage 1 keeps the typed teams as Stage 2's draft.
- `match/MatchStage1.tsx`: the same Competitors control and a Team size field; switching kind replaces a length still at the old default with the new kind's default (teams 2 / 5 / 4, individuals 3 / 6 / 5) and keeps an edited one; the label reads "(per archer)" for teams.

Verification
- `e2e/teams.spec.ts` (new, chromium): defaults 3 for a pair and 2 for sizes 3 to 6, snapped for a team of 4 on 60 arrows (3, not 2), summary 10 passes for 60 arrows, pairs, k = 3; a chosen value is kept; size times k divides the total; Stage 1 submit reaches Stage 2; single match team defaults 2 / 5 / 4 and the way back to 3 / 6 / 5 and 3 / 5 ends. 4 passed.
- Vitest: `teamsK` tests added. `uv run python -m pytest` 1221 passed; typecheck, lint, format:check clean; `npm test` and `npm run build` pass.
- Screenshots (1440x900, 390x844, light and dark; team-stage1 and tm-stage1): Stage 1 is one card; the Competitors control sits above the number fields, the slider shows marks 1, 2, 3, 6, 9, 18 for 36 arrows of pairs, with the summary line beneath, and the stepper's second step reads "Teams". On the phone everything stacks in one column and the segmented controls fit. In dark mode contrast of labels and the slider is fine. A first version had "Team size" with a description that pushed its input out of line with "Number of teams"; the hint moved into the label.

Issues and notes
- The Total arrows value does not change when switching to Teams: the total is the whole team's arrows (AISpec 5.11).

Assumptions
- `k_touched` is true for an event whose Stage 1 was already submitted, so reopening it never resets the saved value.
- A team size outside 2 to 6, or an empty total, does not call `team_arrows`; the last answer stays on screen and `apply_stage1` reports the problem.

## UI-44 (2026-12-24) - DONE

What changed
- `setup/TeamStage2.tsx` (new, used by both formats): one bordered `Card` per team with a "Team name" input above its members. Desktop (from `sm`): a member table (#, Name, Bowstyle, Handicap, plus Face type, Face size and Distance in advanced setup) inside each team section. Below `sm`: one card per team with a nested card per member and stacked fields. Inputs are named for the screen reader "Name, team 2 member 1" and so on. Enter in a name moves to the next name box. The "Update handicaps during matches" control is not shown, and `updating` is sent as not updating. `apply_stage2` gets rows `{name, members}`; the error's `row`, `member` and `field` mark the team name input (no member) or highlight the member's table row or card (with the existing red outline), and a team-level error highlights the whole team section. Nothing typed is lost on an error (draft kept; the form state is untouched).
- `Stage2.tsx` and `match/MatchStage2.tsx` now start with a switch on the event's competitors (individual forms renamed `IndividualStage2` and `IndividualMatchStage2`, otherwise unchanged); a draft of the other kind is ignored. `stage2Draft.ts` keeps a team event's teams in `teams` when Stage 1 changes. The setup stepper's second step reads "Teams" for a team round robin. A single match uses the same component: two teams, "Start match".
- `e2e/routes.ts`: team review routes (team-stage1, team-stage2, team-stage2-advanced, tm-stage1, tm-stage2), so the screenshot and axe specs cover them.

Verification
- `e2e/teams.spec.ts` UI-44 tests (chromium): a repeated team name (case-insensitive) refused with the team section highlighted, the team name input invalid and every typed value kept; a member name repeated across teams refused with exactly one member row highlighted; valid teams reach Stage 3; at 390 px there is one card per team, no table, no updating control; advanced adds the target columns. All 9 tests of the file pass.
- `e2e/a11y.spec.ts` for the five team routes: titles, axe (zero serious or critical), no sideways scroll at all widths, mobile targets: 5 passed.
- typecheck, lint, format:check clean; Vitest 139 passed.
- Screenshots (1440x900, 390x844, light and dark; team-stage2, team-stage2-advanced, tm-stage2): on desktop each team is a bordered section with the name field above a three-column member table (six columns with targets, still within the width, no horizontal scroll); on the phone each team is a card holding two member cards, with labelled fields at full width. Dark mode borders and placeholders are legible. The error highlight was checked through the test's `data-invalid` and `aria-invalid` attributes, not a screenshot.

Issues and notes
- Stage 3 for a team event opens but still shows individual wording until UI-45.

Assumptions
- A team name may equal a member name (the bridge allows it).
- Stage 2's intro text for a team round robin reuses `stage2_info` for the round; a single match reads the round from the options list.

## UI-45 (2026-12-24) - DONE

What changed
- Wording and tables for a team round robin, all from the bridge's team views (no handicap values are shown or computed): `PassTable` takes `team` (heading "Team", no handicap columns); Stage 3 lists "Team members" under the pairings (each team's members with their starting handicaps, from `pairings.members`, named through the document's assignment); the Current pass subtitle reads "6 team arrows per pass (3 per archer, teams of 2)"; the match page labels each score box with the team, adds "Team total of Ann, Abe", and the tie-break text says team; Results: the leaderboard has Rank, Team, Points, Passes decided; Pairwise reads Team A / Team B; the Passes tab uses the team table; the "Archers" tab is "Teams" (route value unchanged, page title "Results: Teams"), each card listing "Members: Ann (starting handicap 30), ..." and the passes table without handicap columns; downloads read "Team results (CSV)" (`TEAM_EXPORTS`, `exportsFor`); Home shows "3 teams"; the chart's "How the winner is decided" text speaks of teams. Types in `engine/types.ts` made handicap fields optional and added `TeamMember`, `members`, `competitors`, `team_size`, `arrows_per_archer`.
- `e2e/routes.ts`: team review routes (stage 3, pass, match new, match saved, match chart, four results tabs).
- Fix found while testing: `competitors` is a top-level key of a view command's data, not of `match`, so the match page uses the event document (`isTeamEvent`) rather than the view.

Verification
- `e2e/teams.spec.ts` (chromium): a 3-team round robin is driven from Stage 2 (teams entered) through Stage 3, six passes of two matches (one bye), the completion alert, and the four results tabs; on every page type the headings and column headers contain neither "Archer" nor "handicap". The CSV test downloads the leaderboard and team results from the Download menu of a completed team event: file names `leaderboard_*.csv` and `team-results_*.csv`, first (header) line equal to the fixture's (`Rank,Team,Members,...`, `Team,Members,Pass,...`). 11 tests in the file pass.
- `e2e/a11y.spec.ts` for the team routes (14 incl. the earlier five): titles, axe zero serious or critical, no sideways scroll, mobile targets: passed. Existing stage1, stage2, stage3, match, overview, results specs (individuals): passed. Vitest 139 passed (an existing `exports` test passes a document without `setup`; `exportsFor` reads `setup?.competitors`), typecheck, lint, format clean, pytest 1221 passed.
- Screenshots (1440x900 and 390x844, light and dark): Stage 3 shows the pairings table (Archers A vs Cadets C with byes) and a "Team members" list below with the starting handicaps; the pass overview, match page (two team score boxes with the "Team total of ..." hint, graph view off note), saved match ("This pass" table with Team, Score, Percentile, Winner only), chart (curves labelled "Archers A (handicaps 30, 45)"), leaderboard (four columns, fits the phone without scrolling), pairwise, passes and the Teams cards were all read: no "Archer" heading or handicap column appears, tables fit at 390 px (the Teams cards' tables are narrow), dark mode legible. Found and fixed: the Teams card said "36 arrows per member"; the bridge's `arrows_shot` is the team's arrows, now "36 team arrows".

Issues and notes
- The Stage 2 and match page intro sentences still say "Compound archers shoot ..." (prose, not a heading).
- A first run of the Stage 1 test failed because the engine was still starting ("none" shown); the control now shows "..." while the engine has not answered, and the test waits for the summary.

Assumptions
- Stage 3 and the Teams cards show members' starting handicaps (the bridge supplies them for that purpose, AISpec 5.11); no table has a handicap column.
- The Results route value `archers` is kept; only the label and page title change.

## UI-46 (2026-12-24) - DONE

What changed
- `match/SingleMatchPage.tsx`: for teams, the page lists each team's members under the title, each score box says "Team total of Rae, Rob", the sub-title reads "2 arrows per archer per set", the shoot-off alert says one arrow from each member entered as the team's total, the closest-to-the-middle choice and the "graph view off" note say team. The score ranges ("0-40", shoot-off "0-20") are the bridge's. `RematchPanel` needed no change: the bridge offers only `same` for teams, with no handicap previews, so "Rematch, updated handicaps" never appears. `SeriesResultsPage.tsx`: each match card lists the teams' members with their handicaps. No match handicaps are shown (the bridge's `match_handicaps` is null).
- `e2e/routes.ts`: team single match review routes (scoring, shoot-off due, decided, chart, series).

Verification
- `e2e/teams.spec.ts` UI-46 (chromium): from the fixture's started team match, four level sets of 30 give "Set points: Reds 4 - 4 Blues", the shoot-off alert and shoot-off boxes ("Reds shoot-off score (0-20)", each "Team total of ..."); a 15-15 shoot-off is refused with the closest-to-the-middle choice, choosing Blues decides "Blues won the shoot-off (closest to the middle) after 4-4 on set points."; no match handicaps; "Rematch, same handicaps" is offered and "Rematch, updated handicaps" is not; no heading or column header says "Archer" or "handicap"; starting the rematch shows the series tally. Passes. `e2e/single-match.spec.ts` (individuals): all pass. a11y (titles, axe, scroll, targets) for the five team match routes pass. Vitest 139, typecheck, lint, format clean.
- Screenshots (1440x900 and 390x844, light and dark; tm-scoring, tm-shoot-off, tm-decided, tm-chart, tm-series): the scoring page shows the members line, the entry card with team-total hints, the match table with team names; the shoot-off alert is legible in dark; the decided page has the green result alert and a single rematch button; on the phone the match table scrolls inside its card (the last column is clipped until scrolled, as for individuals; no page-level sideways scroll); the series cards list members with handicaps and the result line; the chart legend names the members' handicaps ("Reds (handicaps 30, 40)").

Issues and notes
- Spec discrepancy (engine wording): the single match shoot-off tie message for teams still reads "Tick which competitor's arrow was closest to the middle" (round robin says team). The UI's own radio text says team. Left unchanged (engine wording is not to be changed here); for the owner.
- The shoot-off alert, the "0-20" range and the hint are enough for the team total entry; no separate per-member entry exists (AISpec 5.11).

Assumptions
- A team's members line appears on the match page rather than in a table, to keep the entry card compact.

## UI-47 (2026-12-24) - DONE

What changed
- `scripts/maths_figures.py` (and the committed `web/src/maths/figures.json`): a `teams` figure from the engine: two members (handicap 30 and 50) of 3 arrows each at WA 18 m, their separate distributions, and the team total's distribution (`team_score_distribution`: average 51.1, standard deviation 3.0, a total of 48 is 18.8%).
- Simple explanation: a "Teams" section after Single matches (a team's score is the total of its members' arrows, so the spreads add; same percentile winner; ties; match totals and the shoot-off of one arrow per member; no team handicap, no rematch with updated handicaps, no updating; arrows per archer times team size must divide the total) with a sixth figure (members' curves on the left, the team total with the area up to 48 shaded on the right).
- Full explanation: "11. Teams" (the sum Y of the members' totals, convolution, means and variances adding, the worked example from the figure data, events and matches); the table of symbols, Limitations and References are now 12, 13 and 14; symbols c, i, X_i, Y, u, mu_Y, sigma_Y, mu_{X_i}, sigma_{X_i} added; a limitation about judging a team only by its total.
- `mathsExplained.md`: section 7.8 "Teams (Feedback 11)" with the same derivation and numbers, and limitation 8 in section 9 (LF kept; no control characters).

Verification
- The UI-33 symbol check (`tests/maths-full.test.tsx`: every symbol in an equation is in the table) and the no-code-names check pass unchanged. `e2e/maths.spec.ts`: figure count 5 to 6, the set figure is now the fifth caption (`nth(4)`), heading numbers 12 and 14 (as UI-41 did when it renumbered), new test for the teams section; 15 maths tests pass on chromium including the axe scan and phone fit, light and dark. pytest 1222 passed (new `test_team_figure_matches_the_engine_and_the_page_text`; the figure sums to 1 within the +-4 standard deviation window, tolerance 5e-4). typecheck, lint, format:check clean; Vitest 139; build ok.
- Screenshots (1440x900, 390x844, light and dark; the teams figure and the "11. Teams" part of the open page): the figure shows two bell curves in the member chart and one wider-in-scores, narrower-relative bell curve for the team with the dashed marker at 48 and the shaded area to its left; the legend and axes are legible in both colour schemes and the two charts stack on the phone. The open page shows the equations (Y = X_1 + ... + X_c, the convolution sum, the mean and variance sums) typeset by KaTeX and readable at both widths; no overflow on the phone.

Issues and notes
- Section numbers 11 to 13 of the full explanation moved to 12 to 14 (text mentions "section 8" and "section 9" are earlier sections and unchanged).

Assumptions
- A figure with a pair at 3 arrows each (a 6-arrow team pass, the app's default for pairs) was chosen over a larger team to keep the picture readable.

## UI-48 (2026-12-24) - REVIEW

Checks run on the final tree
- `uv run python -m pytest`: 1222 passed. `npm run gate`: GATE PASSED (940 floats, largest relative difference 2.2e-16). `npm run typecheck`, `npm run lint`, `npm run format:check`: clean. `npm test` (Vitest): 139 passed. `npm run build`: ok.
- Playwright, chromium only (webkit and mobile are left to CI): `teams`, `single-match`, `maths`, `stage1`, `stage2`, `stage3`, `results`, `match`, `overview`, `exports`, `a11y` (every route including the 30-odd team routes: titles, axe with zero serious or critical violations, no sideways scroll at 1440, 1280, 768 and 390 px) and the team review screenshots: 233 passed, 0 failed.

Screenshots (1440x900 and 390x844, light and dark; every team route: team-stage1, team-stage2, team-stage2-advanced, team-stage3, team-pass, team-match-new, team-match-saved, team-match-chart, team-results-leaderboard, -pairwise, -passes, -teams, tm-stage1, tm-stage2, tm-scoring, tm-shoot-off, tm-decided, tm-chart, tm-series, plus the maths page's teams figure and section, in UI-47) were read and are described in the entries of UI-43 to UI-47. Final look: team Stage 1 has the Competitors control, "Number of teams", "Team size (2 to 6)", "Total arrows (whole team)", the "Arrows per archer per pass" slider and the "6 team arrows per pass, 10 passes" line; Stage 2 has one bordered section per team (name above a member table) or one card per team on the phone; Stage 3 lists "Team members" with their starting handicaps under the pairings; the pass, match and results pages show "Team" headings and no handicap columns; the Teams tab lists members with starting handicaps; single match team pages show the members, team-total hints, the shoot-off alert, only "Rematch, same handicaps", and the series cards list members. Dark mode is legible throughout.

Open points for the owner
1. Engine wording: a team single match's tie message still says "Tick which competitor's arrow was closest to the middle" (the round robin's says team). The UI's own radio text says team; the engine message is left unchanged.
2. On the phone, the "Not scored" badge of a bye card on the pass overview is clipped ("NOT SCO..."); this predates Feedback 11 (long team or archer names narrow the card title) and was not changed.
3. Stage 3 and the Teams cards show members' starting handicaps in sentences (not columns), because the bridge supplies them for that purpose; say if you would rather hide them.
4. The Stage 1 control for teams snaps a chosen value to the nearest valid one, the larger on a tie, in the UI (`teamsK`), matching the engine's default rule; the individual control still takes the smaller (unchanged).
5. UISpec 7.3 says the "Update handicaps" control is hidden for teams: it is hidden in Stage 2 (advanced). `.gitignore` has an uncommitted `.claude/*` line that is not mine; it was left alone.

UI-48 is left `completed: false` for the owner's review.
## UI-49 Help toggle (2026-12-24) - DONE

What changed
- `web/src/storage/autosave.ts`: new device setting `help: boolean` (default false, ill-typed values fall back to the default), beside `graph_view`. No schema or migration change (settings are a free-form record).
- `web/src/components/Header.tsx`: `HelpSwitch`, an outlined `Chip` "Help" like Graph view, placed before it. Shown on pages that take input only.
- `web/src/help/useHelp.ts` (new): `isInputPage(pathname)` (Home, calculator, maths, setup stages, pass overview, match pages, single match, series; not About or results) and `useHelp()` returning the boolean. UI-50 reads `useHelp()` to show its panels and field descriptions; no help content or panel yet.
- Tests: `web/tests/storage-autosave.test.ts` updated for the new field; `web/e2e/help-about.spec.ts` (new): default off, toggles on, setting polled in IndexedDB then reload keeps it; chip present on Home, calculator, maths and setup stage 2, absent on About.

Verification
- `uv run python -m pytest`: 1221 passed. `typecheck`, `lint`, `format:check` clean; `npm test`: 136 passed; `npm run build` OK.
- Playwright chromium: `help-about`, `shell`, `chart`, `a11y`, `single-match` all passed (a11y axe and 390 px target checks included).
- Screenshots (1440x900 and 390x844, light and dark) in C:\Users\yy21473\AppData\Local\Temp\claude\s\763333866257\scratchpad\shots12\, named `ui49-*`: Home and pass overview with Help on. The Help chip, outlined and ticked when on, sits left of the Graph view chip and the colour scheme button. At 390 px the burger, event menu, Help, Graph view and colour scheme button all fit on one row without clipping (the app title is already hidden there inside an event). Home has Help alone (no Graph view, no event running). Dark mode: outline and tick keep clear contrast.

Issues and notes
- UI-49 lists UI-48 in `depends_on`; ignored as instructed (built in parallel).
- The Help chip is hidden on the results pages and About (no input). The Home chip also covers the New event dialog, which opens over Home.
- The About test in `help-about.spec.ts` belongs to UI-51 and is committed with it.

Assumptions
- Series (rematch) pages count as input pages.

## UI-51 About page (2026-12-24) - DONE

What changed
- `web/src/routes/About.tsx`: the opening paragraph is followed by a prominent filled button "How it works: the maths explained" (to `#/maths`), then a new "What you can do" list above the existing data, backup and licence text: round robin; single match (sets or cumulative, rematch with the same or updated handicaps); individuals or teams of 2 to 6 archers; simple or advanced setup; handicap updating (advanced setup); Graph view; Help. Plain wording, no code names. The previous in-sentence "How it works" link was replaced by the button.
- `web/e2e/help-about.spec.ts`: the About page names every mode and the button opens `#/maths`.

Verification
- Same full set as UI-49 (pytest 1221 passed, typecheck, lint, format, Vitest 136 passed, build; Playwright chromium `help-about`, `a11y` including the About page axe check). 
- Screenshots in C:\Users\yy21473\AppData\Local\Temp\claude\s\763333866257\scratchpad\shots12\, `ui49-51-about-*` at both sizes, light and dark: desktop shows the title, intro, a blue button, then seven bold-led bullets in a 760 px column; phone (390 px) wraps cleanly, the button fits on one line, no sideways scroll. Dark mode is readable.

Issues and notes
- The Help bullet says the toggle "adds short instructions and field descriptions"; this describes UI-50 and is accurate only once it lands.

Assumptions
- The mode list is described by what the owner sees in the app (Simple picks one standard round for everyone; Advanced gives per-archer targets and the handicap-updating options), checked against Stage 1 and Stage 2.

## Team single match tie-break wording (2026-12-24) - DONE

What changed
- `h2h/single_match.py`: new `TEAM_SHOOT_OFF_TIE_MESSAGE` ("Percentile and score are tied. Tick which team's arrow was closest to the middle, then save again."). `h2h/bridge.py`: `record_shoot_off` returns it for a team match (`series.current.is_team`) and keeps the existing message for individuals; docstring updated.
- `tests/test_bridge_teams.py`: the team shoot-off test now asserts the team message (the individual message is still asserted by `test_bridge_single_match.py`, unchanged).

Spec discrepancy fixed: AISpec 5.11 requires team wording throughout; the single match shoot-off tie message still said "competitor" for teams (reported in the UI-46 and UI-48 entries). The round robin team message already said team.

Verification
- `uv run python -m pytest`: 1222 passed.
- Bridge fixtures regenerated with `uv run python -m tests.bridge_fixtures`; only `team_single_match.json` has a content change (the one message string); the other files were rewritten with different line endings only and were restored. 
- `npm run gate`: PASSED (940 floats, largest relative difference 2.2e-16); the string is not in `golden.json`, so no regeneration was needed.
- The web side shows the bridge's message as given; no web change.

Assumptions
- Only the tie-break prompt was changed. The validation message "The competitor closest to the middle must be 0 or 1." (unreachable from the UI, which offers two radio buttons) still says competitor.

## UI-50 Help content (2026-12-24) - DONE

What changed
- `web/src/help/content.ts` (new): all the help text of the app in one module: the panel text per page (`PAGE_HELP`: intro, ordered steps, extra steps for teams and for advanced setup, and a "What each field means" list for fields that repeat per row) and the one-line field descriptions (`FIELD_HELP`), plus the New event dialog line. No text is in components.
- `web/src/help/HelpPanel.tsx` (new): `HelpPanel` (a light blue `Alert` with an info icon titled "How to use this page", testid `help-panel`, `data-help-page`) and `FieldNote` (a small dimmed line for controls with no `description` prop). Both render nothing while Help is off. `useFieldHelp` and `useHelpInputProps` were added to `useHelp.ts`: with Help off they return the input's own description unchanged, with Help on they append the field's help and move descriptions below the inputs (`inputWrapperOrder`) so side-by-side inputs stay level. `InfoIcon` added to `icons.tsx`.
- Pages with a panel: Home (and the New event dialog line), round robin Stage 1, single match Stage 1, Stage 2 (individuals, teams, single match individuals and teams, with the advanced steps and fields), Stage 3, pass overview, round robin match page, single match page, series results, the calculator (page and drawer) and the maths demo. Team events get their own Stage 2 steps and extra Stage 1 / scoring steps.
- Field descriptions (Help on): competitors, number of archers or teams, team size, total arrows, arrows per pass, setup mode, round, scoring system, arrows per set or end, number of ends, set points, lookback, start weight, the score boxes (pass score, set or end score, shoot-off score), calculator round type, round and score, and the demo's six inputs. Inputs repeated in every table row or card (Stage 2 name, bowstyle, handicap, face, distance) are explained once in the panel instead of under every box.
- With Help off no component changes output: every addition is guarded by the Help setting.

Verification
- New `web/e2e/help.spec.ts` (chromium): for 20 review routes (home, Stage 1 and 2 in every variant, Stage 3, pass, match, single match scoring and shoot-off, series, calculator, maths) the panel is absent with Help off, present with the right `data-help-page` with Help on and absent again after switching off; with Help on at 390 px, in light and dark, axe finds no serious or critical violation that was not already there with Help off, and the page does not scroll sideways. Also: Stage 1 descriptions and team steps only with Help on, score box descriptions, the New event dialog line and the calculator drawer panel, and no panel on About or results. 24 passed. `help-about.spec.ts` 3 passed.
- pytest 1222 passed; `npm run typecheck`, `lint`, `format:check` clean; Vitest 139 passed; `npm run build` ok.
- Screenshots (1440x900 and 390x844, light and dark; Help on for Stage 1, Stage 2, pass overview, match page, single match Stage 1, scoring and shoot-off, team Stage 1 and 2, calculator, maths, Home; Help off for Stage 1; About) reviewed. The panel is a light blue box at the top of the content (dark navy in dark mode, text legible); at 390 px it wraps to a narrow column and the page still fits. Stage 1 shows each description under its input (the two number inputs side by side stay level); Stage 2 lists the three table columns in the panel and the table itself is unchanged; the match page shows the score-box descriptions and a five-step panel; the calculator panel sits above the form. Help off Stage 1 at 390 px looks exactly as before. In the first run the team Stage 2 panel said "Enter a name for each archer" and put the team step after Continue: fixed with team-specific step lists. A first Home text said a finished event opens at its results, which is wrong (Open returns to where the user left off): corrected.
- One screenshot of the calculator on the phone in dark mode caught the engine still starting (error banner); retaken.

Issues and notes
- The axe check in the test compares with Help off because two pages (Stage 3 pairings, series cards) already have a serious `scrollable-region-focusable` finding at 390 px (a table that scrolls inside its card); this predates Help and was not changed. The existing a11y spec only scans at desktop width.
- The wording is for the owner's review (UI-52).

Assumptions
- Help text that depends on rules was checked against AISpec 5.1 to 5.3, 5.10 and 5.11 and the page's own behaviour: winner by percentile, then score, then closest to the middle; 2 set points for a set win and 1 each for a draw; shoot-off conditions; corrections limited to the latest set or end; rematch with updated handicaps for individuals only.
- The maths page has a panel inside the demo (the only input on it), not at the top of the page.

## UI-52 Feedback 12 review checks (2026-12-24) - REVIEW

Checks run on the final tree
- `uv run python -m pytest`: 1222 passed. `npm run gate`: GATE PASSED (940 floats, largest relative difference 2.2e-16). `npm run typecheck`, `npm run lint`, `npm run format:check`: clean. `npm test` (Vitest): 139 passed. `npm run build`: ok.
- Full Playwright suite on chromium (`npx playwright test --project=chromium`, 625 tests): first run 202 passed, 1 failed, 10 did not run (the rest of one serial file after the failure), 412 skipped (the screenshot tests, skipped without SCREENSHOT_DIR). The failure was `e2e/teams.spec.ts` "a chosen value is kept and snapped": the page is reloaded by the test's `open()` and the engine takes longer than the 5 s default `expect` timeout to answer, so the Stage 1 control still showed "...". Measured, not guessed: it failed 3 of 3 runs in isolation and the next two serial tests in the file failed the same way once the first was lengthened (Stage 1 of a single match had no form yet: "Arrows per set" not found). Cause: a wait too short for engine start, not a Help change (Stage 1 behaves the same with Help off). Fix in the test only: `open()` now waits (up to 240 s) for the form's "Loading the form" status to go and for the Continue or Start match button to stop loading, plus long timeouts on the two assertions that follow a Teams click. No assertion weakened or removed. `teams.spec.ts` then passed 12 of 12; with its 10 tests that had not run, the suite is 213 passed, 0 failed, 412 skipped by design. I did not rerun the whole suite a second time (about 13 min); the other spec files were unchanged between the two runs.
- Webkit and mobile are left to CI after the owner pushes.

Screenshots (1440x900 and 390x844, light and dark; 56 in `C:\Users\yy21473\AppData\Local\Temp\claude\s\763333866257\scratchpad\shots12b\`) - all looked at; see UI-50 for the page-by-page detail:
- Help on, round robin: Stage 1 (blue panel with six steps, every input has a one-line description beneath it, the number inputs side by side stay level, slider note under the label), Stage 2 (panel with three steps and the three column meanings above the unchanged table), pass overview, match page (five-step panel, descriptions under both score boxes). Team Stage 1 and 2 (team steps; one panel above the team sections, cards on the phone).
- Help on, single match: Stage 1 (scoring system note, set points description combined with the existing one), scoring page (five-step panel, set and shoot-off score descriptions), shoot-off page.
- Calculator, maths demo and Home with Help on: panel above the form, descriptions under each field; Home panel above Events.
- About: no Help chip, the "What you can do" list with the Help entry, button to the maths page.
- Help off, Stage 1 at 390 px: identical to the page before this feature (no panel, no extra lines).
- Dark mode: the panel is a dark navy box with white text, descriptions in the usual dimmed grey; both legible. At 390 px the panel is a narrow column and nothing scrolls sideways. One calculator phone capture caught the engine still starting and was retaken.

Open questions for the owner (from the logbook entries UI-35 to UI-51, and this round)
1. Wording of the Help panels and field descriptions (`web/src/help/content.ts`, the one place to edit): please review. The About page's mode list (UI-51) too.
2. Single match scoring: the bridge prints an out-of-range score as "got 31.0" (engine float formatting) (UI-38). Left unchanged; say if the engine wording should change.
3. Series fixture card showed "Ben -" as a final match handicap, from extreme fixture values (UI-40, UI-42); not traced. Probably a fixture artefact, worth a check with real play.
4. On a phone, the single match and team match tables scroll inside their card and the last column is clipped until scrolled (UI-42, UI-46); the pass overview's "Not scored" badge on a bye card is clipped ("NOT SCO...") (UI-48). Both predate Feedback 11 or 12. New in this round: axe reports `scrollable-region-focusable` (serious) at 390 px for the Stage 3 pairings table and the series cards (a scrolling table with nothing focusable in it); the existing a11y spec only scans at desktop width. Want these fixed?
5. Stage 3 and the Teams cards show members' starting handicaps in sentences (UI-45, UI-48); the bridge supplies them for that purpose. Hide them instead?
6. Team arrows control snaps a chosen value to the nearest valid one, the larger on a tie, while the individual arrows-per-pass control still takes the smaller (UI-43, UI-48): deliberate inconsistency; make them the same?
7. The Stage 2 and match page intro sentences for teams still say "Compound archers shoot ..." (prose, not a heading) (UI-45).
8. "Update handicaps during matches" is hidden for teams in Stage 2 advanced, as UISpec 7.3 says (UI-48): confirm that matches what you want, and that a team single match has no updated-handicap rematch (the engine offers only "same").
9. Series (rematch) pages show the Help chip because they take input (UI-49); results pages and About do not. Confirm.
10. Stage 2's repeated fields (name, bowstyle, handicap, targets) are explained once in the panel, not under every row (UI-50); say if you want a description under each box instead.
11. The "decided by" value "total score" (UI-35 decision 3) was accepted by you as is; recorded here as closed.
12. Only the tie-break prompt was changed to say "team" (separate commit); the unreachable validation text "The competitor closest to the middle must be 0 or 1." still says competitor.
13. `.gitignore` has an uncommitted `.claude/*` line that is not part of this work; I left it alone.

UI-52 is left `completed: false` for the owner's review.

## Owner decisions after the Feedback 10 to 12 build, and score wording (2026-12-24) - DONE

Owner answers to the UI-52 review questions, plus one wording fix.

**Change: out-of-range scores show whole numbers**
- New helper `format_number` in `h2h/models.py` (whole-number floats print without ".0"; 30.5 and nan are unchanged).
- Used in `h2h/single_match.py` for the set, end and shoot-off score message ("... from 0 to 30, got 31.") and for the single match handicap range message (a whole-number handicap such as 151.0 had the same problem).
- Not changed: round robin `record_match` and `_validate_score` already receive integers or print fractional values; the bridge setup-row handicap message quotes the typed text; the calculator and team entry go through the same single match message.
- Fixtures regenerated: `single_match`, `single_match_cumulative`, `team_single_match` (messages only; other fixtures restored, line endings only).
- AISpec section 7 assumption 82 added.

**Verification**
- `uv run python -m pytest`: 1222 passed (new assertions in `tests/test_single_match.py`, exact-end assertions in `tests/test_bridge_single_match.py`).
- `npm run gate` passed (the golden does not contain these strings); `npm test` 139 passed; `npm run typecheck` and `npm run lint` clean.
- No web test or Playwright spec asserts the old "got 31.0" text, so no spec was changed or run.

**Owner decisions recorded**
1. Out-of-range score messages show whole numbers (above).
2. Members' starting handicaps stay in the Stage 3 and Teams results sentences.
3. The individual arrows-per-pass control keeps taking the smaller value on a tie; only the team control takes the larger.
4. The "Compound archers shoot ..." intro text stays as it is for teams.
5. The Help chip stays off the results pages.
6. Stage 2's repeated fields stay explained once in the help panel.

## CI fix: mobile e2e failures after Feedbacks 9 to 12 (2026-12-25) - DONE

**What failed (CI, `mobile` project, iPhone 13, 390 x 664):** 4 a11y routes (`sm-decided`, `sm-series`, `tm-decided`, `tm-series`: axe `scrollable-region-focusable`), `maths.spec.ts` "the navbar opens the page..." (click timeout, "element is outside of the viewport"), and one flake (the live demo).

**Measured causes:**
- A: a throwaway spec listed every element with `overflow-x: auto|scroll` and `scrollWidth > clientWidth`. On those 4 routes the only ones were Mantine `ScrollArea` viewports of `Table.ScrollContainer` (440 px content in 324 to 358 px), with no `tabindex` and no role. Stage 3 pairings (360 in 332 px, `stage3` and `team-stage3`) had the same.
- B: not a layout bug. At 390 px the navbar is an off-canvas drawer: closed, it is at x = -390 (width 390, height 608 within the 664 viewport) and the link at x = -380; opened, the navbar is at x = 0 and the link at x = 10, fully inside. The test never opened the burger. The navbar content is already a `ScrollArea` section.
- C: reproduced 5 of 6 runs with `--repeat-each=6`. The test waited for `demo-mean-a` to contain "percentile", which is true after only Archer A's score is processed, then read the results text once; Archer B's percentile (62.6%) was not there yet.

**Fixes:**
- A: `scrollAreaProps.viewportProps = { tabIndex: 0, role: "region", "aria-label": ... }` on the `Table.ScrollContainer` in `MatchTable.tsx` (all match/series tables) and `Stage3.tsx` (pairings, individual and team). Layout unchanged; sideways scroll is kept and is keyboard-reachable.
- B: test fix (the test was wrong): on mobile it opens the burger ("Open navigation") before clicking the link.
- C: test fix: wait for `demo-winner` ("B wins on percentile.", which needs both scores) before reading the results text.
- Owner request (bye card): in `PassOverview.tsx` the card header `Group` no longer has `wrap="nowrap"`, and the badge has `flexShrink: 0`, so the long bye label wraps and the "Not scored" badge is no longer squeezed. Cards without a bye look unchanged.

**Verification:** `npx playwright test e2e/a11y.spec.ts e2e/maths.spec.ts -g <affected routes, navbar, live demo> --project=mobile --project=chromium --project=webkit`: 94 passed; 5 a11y tests (match-new, match-chart, match-saved, results-passes) timed out at 240 s on the 4-worker run (waiting for a checkbox, a load timeout in routes.ts), and all passed when re-run with 2 workers on the three projects (24 passed). The maths specs pass 3 of 3 times with `--repeat-each=3` on mobile. `npm run typecheck`, `lint`, `format:check`, `npm test` (139 passed) and `npm run build` pass.

**Screenshots** (390 x 844 and 1440 x 900, light and dark, in the session scratchpad `shotsci/`): the match table and pass cards look as before; the table still scrolls sideways at 390 px, the pass cards (no bye in the seed) are unchanged.

**Notes:** `maths.spec.ts` "the page text is readable before the engine has loaded" fails on the `mobile` project locally (4 of 4, also without these changes) because the aborted Pyodide import makes the engine fail at once, so the "Loading the demo" status has already gone; it passed in CI and on chromium. Not changed; it is timing dependent and worth a look if it ever fails in CI. The bye badge fix was not seen on a seeded bye match.

## CI fix: maths "readable before the engine has loaded" test (2026-12-25) - DONE

- Cause (measured by the CI-fix agent): the test aborted the Pyodide CDN request, so the engine failed almost at once and the "Loading the demo" status could disappear before it was checked. It failed 4 of 4 locally on mobile, including with the other CI fixes stashed, and passed in CI only by timing.
- Fix: the test now holds the CDN request open (a route handler that never answers), so the engine stays loading for the whole test, which is what the test means to check. No assertion changed.
- Verification: `npx playwright test e2e/maths.spec.ts -g "readable before the engine" --project=mobile --project=chromium --project=webkit --repeat-each=4`: 12 passed. Prettier and eslint clean on the file. Full mobile suite afterwards (`npx playwright test --project=mobile --workers=2`, on c42b74c): 213 passed, 0 failed, 0 flaky, 412 skipped (screenshot tests).
