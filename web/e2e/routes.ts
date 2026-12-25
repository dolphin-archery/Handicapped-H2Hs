import { expect, type Page } from "@playwright/test";
import { fixtureDoc, fixtureSteps, seed, setGraphView } from "./seed";

/**
 * Every view the app has, with the seeded events that reach them, for the review screenshots and
 * the accessibility and layout checks (UI-19). A `graph` route turns Graph view on and shows every
 * pass's markers (`openChart` first opens the first pairwise chart).
 */
export interface ReviewRoute {
  name: string;
  hash: string;
  /** The page title expected for this route. */
  title: string;
  graph?: boolean;
  openChart?: boolean;
  /** Turn Graph view on and wait for a single match's chart. */
  matchGraph?: boolean;
}

export const ROUTES: ReviewRoute[] = [
  { name: "home", hash: "", title: "Handicapped H2Hs" },
  { name: "stage1", hash: "#/e/ev-setup/setup/1", title: "Stage 1" },
  { name: "stage1-locked", hash: "#/e/ev-run/setup/1", title: "Stage 1" },
  { name: "stage2", hash: "#/e/ev-setup/setup/2", title: "Stage 2" },
  { name: "stage2-advanced", hash: "#/e/ev-adv/setup/2", title: "Stage 2" },
  { name: "stage2-locked", hash: "#/e/ev-run/setup/2", title: "Stage 2" },
  { name: "stage3", hash: "#/e/ev-odd/setup/3", title: "Stage 3" },
  { name: "stage3-locked", hash: "#/e/ev-run/setup/3", title: "Stage 3" },
  { name: "pass", hash: "#/e/ev-run/pass", title: "Pass 1" },
  { name: "pass-complete", hash: "#/e/ev-done/pass", title: "Pass 3" },
  { name: "match-new", hash: "#/e/ev-run/pass/match/0", title: "Match 1" },
  { name: "match-saved", hash: "#/e/ev-done/pass/match/1", title: "Match 2" },
  { name: "match-chart", hash: "#/e/ev-chart/pass/match/1", title: "Match 2", graph: true },
  {
    name: "results-leaderboard",
    hash: "#/e/ev-done/results/leaderboard",
    title: "Results: Leaderboard",
  },
  { name: "results-pairwise", hash: "#/e/ev-done/results/pairwise", title: "Results: Pairwise" },
  {
    name: "results-pairwise-chart",
    hash: "#/e/ev-done/results/pairwise",
    title: "Results: Pairwise",
    graph: true,
    openChart: true,
  },
  { name: "results-passes", hash: "#/e/ev-done/results/passes", title: "Results: Passes" },
  { name: "results-archers", hash: "#/e/ev-done/results/archers", title: "Results: Archers" },
  { name: "results-archers-none", hash: "#/e/ev-run/results/archers", title: "Results: Archers" },
  { name: "sm-stage1", hash: "#/e/sm-new/setup/1", title: "Stage 1" },
  { name: "sm-stage2", hash: "#/e/sm-setup/setup/2", title: "Stage 2" },
  { name: "sm-stage2-advanced", hash: "#/e/sm-adv/setup/2", title: "Stage 2" },
  { name: "sm-scoring", hash: "#/e/sm-play/match", title: "Match" },
  { name: "sm-shoot-off", hash: "#/e/sm-so/match", title: "Match" },
  { name: "sm-decided", hash: "#/e/sm-level/match", title: "Match" },
  { name: "sm-cumulative", hash: "#/e/sm-cum/match", title: "Match" },
  { name: "sm-chart", hash: "#/e/sm-play/match", title: "Match", matchGraph: true },
  { name: "sm-series", hash: "#/e/sm-series/series", title: "Results" },
  { name: "team-stage1", hash: "#/e/tr-setup/setup/1", title: "Stage 1" },
  { name: "team-stage2", hash: "#/e/tr-setup/setup/2", title: "Stage 2" },
  { name: "team-stage2-advanced", hash: "#/e/tr-adv/setup/2", title: "Stage 2" },
  { name: "team-stage3", hash: "#/e/tr-s3/setup/3", title: "Stage 3" },
  { name: "team-pass", hash: "#/e/tr-run/pass", title: "Pass 1" },
  { name: "team-match-new", hash: "#/e/tr-run/pass/match/0", title: "Match 1" },
  { name: "team-match-saved", hash: "#/e/tr-done/pass/match/0", title: "Match 1" },
  { name: "team-match-chart", hash: "#/e/tr-chart/pass/match/0", title: "Match 1", graph: true },
  {
    name: "team-results-leaderboard",
    hash: "#/e/tr-done/results/leaderboard",
    title: "Results: Leaderboard",
  },
  {
    name: "team-results-pairwise",
    hash: "#/e/tr-done/results/pairwise",
    title: "Results: Pairwise",
  },
  { name: "team-results-passes", hash: "#/e/tr-done/results/passes", title: "Results: Passes" },
  { name: "team-results-teams", hash: "#/e/tr-done/results/archers", title: "Results: Teams" },
  { name: "tm-stage1", hash: "#/e/tm-setup/setup/1", title: "Stage 1" },
  { name: "tm-stage2", hash: "#/e/tm-setup/setup/2", title: "Stage 2" },
  { name: "tm-scoring", hash: "#/e/tm-play/match", title: "Match" },
  { name: "tm-shoot-off", hash: "#/e/tm-so/match", title: "Match" },
  { name: "tm-decided", hash: "#/e/tm-done/match", title: "Match" },
  { name: "tm-chart", hash: "#/e/tm-play/match", title: "Match", matchGraph: true },
  { name: "tm-series", hash: "#/e/tm-series/series", title: "Results" },
  { name: "calculator", hash: "#/calculator", title: "Handicap calculator" },
  { name: "about", hash: "#/about", title: "About" },
  { name: "maths", hash: "#/maths", title: "How it works" },
  { name: "not-found", hash: "#/e/missing/pass", title: "Event not found" },
];

/** The sets of the fixture's match that reaches 5-5 on set points (Ann, Ben). */
const LEVEL_SETS = [
  [28, 26],
  [26, 28],
  [27, 27],
  [27, 27],
  [27, 27],
];

/**
 * A single match event for the review: a started match of the bridge fixture with sets entered.
 *
 * @param id - The event id.
 * @param name - The event name.
 * @param sets - Ann's and Ben's score for each set.
 * @param shootOff - The shoot-off, if there is one.
 * @param scenario - The fixture scenario.
 * @returns The document.
 */
function matchEvent(
  id: string,
  name: string,
  sets: number[][],
  shootOff: unknown = null,
  scenario = "single_match",
): Record<string, unknown> {
  const started = fixtureDoc("apply_stage2@-1", { id, name }, scenario);
  const series = started.series as Record<string, unknown>[];
  return {
    ...started,
    series: [
      { ...series[0], ends: sets.map(([a, b]) => ({ "0": a, "1": b })), shoot_off: shootOff },
    ],
  };
}

/**
 * A team event document switched to advanced setup, to show Stage 2's target columns.
 *
 * @param doc - A team round robin document at Stage 1.
 * @returns The document with advanced setup.
 */
function advancedTeams(doc: Record<string, unknown>): Record<string, unknown> {
  return { ...doc, setup: { ...(doc.setup as object), setup_mode: "advanced" } };
}

/**
 * Seed the review events, open a route and wait until it has settled (engine ready, nothing
 * loading, the chart drawn for a `graph` route).
 *
 * @param page - A page on the app.
 * @param route - The route.
 */
export async function openRoute(page: Page, route: ReviewRoute): Promise<void> {
  await page.goto("./");
  await seed(page, {
    events: [
      fixtureDoc("apply_stage1", { id: "ev-setup", name: "Club night 3 Oct" }),
      fixtureDoc("start_event", { id: "ev-run", name: "League round 2" }),
      fixtureDoc("apply_stage1", { id: "ev-adv", name: "Mixed targets" }, "advanced"),
      fixtureDoc("redraw", { id: "ev-odd", name: "Five archers" }, "byes_sat_out"),
      fixtureDoc("record_match@-1", { id: "ev-done", name: "Finished night" }),
      fixtureDoc("record_match@4", { id: "ev-chart", name: "Chart night" }),
      fixtureDoc("new_document", { id: "sm-new", name: "Club final" }, "single_match"),
      fixtureDoc("apply_match_setup@-1", { id: "sm-setup", name: "Club final" }, "single_match"),
      fixtureDoc(
        "apply_match_setup",
        { id: "sm-adv", name: "Long range final" },
        "single_match_cumulative",
      ),
      fixtureDoc("apply_stage1@-1", { id: "tr-setup", name: "Team night" }, "team_round_robin"),
      advancedTeams(
        fixtureDoc(
          "apply_stage1@-1",
          { id: "tr-adv", name: "Team night, mixed" },
          "team_round_robin",
        ),
      ),
      fixtureDoc("record_end@2", { id: "tm-play", name: "Team final" }, "team_single_match"),
      fixtureDoc("record_end@4", { id: "tm-so", name: "Level team final" }, "team_single_match"),
      fixtureDoc("record_shoot_off@-1", { id: "tm-done", name: "Team final" }, "team_single_match"),
      {
        ...(fixtureSteps("team_single_match", "validate_document")[0].payload.raw as object),
        id: "tm-series",
        name: "Team series",
      },
      fixtureDoc("redraw@-1", { id: "tr-s3", name: "Team night" }, "team_round_robin"),
      fixtureDoc("start_event", { id: "tr-run", name: "Team league" }, "team_round_robin"),
      fixtureDoc("record_match@-1", { id: "tr-done", name: "Team finals" }, "team_round_robin"),
      fixtureDoc("record_match@4", { id: "tr-chart", name: "Team chart" }, "team_round_robin"),
      fixtureDoc(
        "apply_match_setup@-1",
        { id: "tm-setup", name: "Team final" },
        "team_single_match",
      ),
      matchEvent("sm-play", "Club final", [
        [28, 26],
        [26, 28],
      ]),
      matchEvent("sm-so", "Level final", LEVEL_SETS),
      matchEvent("sm-level", "Decided final", LEVEL_SETS, {
        scores: { "0": 9, "1": 9 },
        closest: 1,
      }),
      matchEvent("sm-cum", "Cumulative final", [[24, 20]], null, "single_match_cumulative"),
      {
        ...(fixtureSteps("single_match", "validate_document")[0].payload.raw as object),
        id: "sm-series",
        name: "Series",
      },
    ],
  });
  await page.goto(`./${route.hash}`);
  // The shell (with the engine banner, while it shows) renders after settings are read.
  await page.getByRole("button", { name: "Colour scheme" }).waitFor();
  await page
    .getByText("Getting the scoring engine ready")
    .waitFor({ state: "detached", timeout: 200_000 });
  await expect(page.locator('[aria-label^="Loading"]:visible')).toHaveCount(0, { timeout: 60_000 });
  if (route.matchGraph) {
    await setGraphView(page, true);
    await page.getByTestId("match-chart").waitFor();
    await page.waitForTimeout(500);
  }
  if (route.graph) {
    await setGraphView(page, true);
    if (route.openChart)
      await page
        .getByRole("button", { name: /^View chart/ })
        .first()
        .click();
    // The Results chart shows the pair's shared passes by default (Feedback 8); keep that view.
    if (!route.openChart)
      await page.getByRole("checkbox", { name: "Show previous passes' scores too" }).check();
    await page.getByTestId("pair-chart").waitFor();
    await page.waitForTimeout(500); // let a modal finish fading in
  }
}
