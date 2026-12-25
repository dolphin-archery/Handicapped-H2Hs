import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { fixtureDoc, fixtureSteps, seed } from "./seed";

/**
 * Feedback 11 (UI-43 to UI-46) through the real engine, on one shared page (serial); each test
 * seeds its own events from the team bridge fixtures in tests/fixtures/bridge.
 */

const NEW_RR = fixtureDoc("new_document", { id: "tr-new", name: "Team night" }, "team_round_robin");
const NEW_MATCH = fixtureDoc(
  "new_document",
  { id: "tm-new", name: "Team match" },
  "team_single_match",
);

test.describe.configure({ mode: "serial", timeout: 300_000 });
let page: Page;

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.goto("./");
});

test.afterAll(async () => {
  await page.close();
});

/**
 * Seed events and open a route.
 *
 * @param docs - The event documents.
 * @param hash - The route, e.g. "#/e/tr-new/setup/1".
 */
async function open(docs: Record<string, unknown>[], hash: string) {
  await page.goto("./");
  await seed(page, { events: docs });
  await page.goto(`./${hash}`);
  await expect(page.getByRole("heading", { level: 1, name: /Stage/ })).toBeVisible({
    timeout: 240_000,
  });
  // The page was just reloaded and the engine may still be starting (about 5 s or more): the
  // form's Continue button shows "loading" until it answers, and the checks below need it.
  await expect(page.getByRole("status", { name: "Loading the form" })).toHaveCount(0, {
    timeout: 240_000,
  });
  const next = page.getByRole("button", { name: /^(Continue|Start match)$/ });
  if ((await next.count()) > 0) {
    await expect(next).not.toHaveAttribute("data-loading", /.*/, { timeout: 240_000 });
  }
}

const nPass = () => page.getByTestId("n-pass-value");
const summary = () => page.getByTestId("team-summary");
const slider = () => page.getByRole("slider");

test.describe("Stage 1 of a team round robin (UI-43)", () => {
  test("labels, defaults following the team size, and the divisor rule", async () => {
    await open([NEW_RR], "#/e/tr-new/setup/1");
    await expect(page.getByLabel("Number of archers")).toBeVisible();
    await page.getByText("Teams", { exact: true }).click();
    await expect(page.getByLabel("Number of teams")).toBeVisible();
    // The valid values come from the engine, which may still be starting.
    await expect(summary()).toBeVisible({ timeout: 240_000 });
    await expect(page.getByLabel("Team size (2 to 6)")).toHaveValue("2");
    await expect(page.getByLabel("Total arrows (whole team)")).toHaveValue("60");

    // A pair defaults to 3 arrows each per pass: 6 team arrows, 10 passes.
    await expect(nPass()).toHaveText("3");
    await expect(summary()).toHaveText("6 team arrows per pass, 10 passes");

    // Sizes 3 to 6 default to 2 where valid; team of 4 snaps (60 arrows: 1, 3, 5, 15 are valid).
    await page.getByLabel("Team size (2 to 6)").fill("3");
    await expect(nPass()).toHaveText("2");
    await expect(summary()).toHaveText("6 team arrows per pass, 10 passes");
    await page.getByLabel("Team size (2 to 6)").fill("4");
    await expect(nPass()).toHaveText("3");
    await expect(summary()).toHaveText("12 team arrows per pass, 5 passes");
    await page.getByLabel("Team size (2 to 6)").fill("5");
    await expect(nPass()).toHaveText("2");
    await page.getByLabel("Team size (2 to 6)").fill("6");
    await expect(nPass()).toHaveText("2");
    await expect(summary()).toHaveText("12 team arrows per pass, 5 passes");

    // Back to a pair: the default follows the size again.
    await page.getByLabel("Team size (2 to 6)").fill("2");
    await expect(nPass()).toHaveText("3");
  });

  test("a chosen value is kept and snapped, and size times arrows always divides the total", async () => {
    await open([NEW_RR], "#/e/tr-new/setup/1");
    await page.getByText("Teams", { exact: true }).click();
    // The page was just reloaded, so the engine may still be starting: wait for it, not 5 s.
    await expect(nPass()).toHaveText("3", { timeout: 120_000 });
    // Pairs, 60 arrows: valid 1 2 3 5 6 10 15 30. One step right of 3 is 5.
    await slider().focus();
    await page.keyboard.press("ArrowRight");
    await expect(nPass()).toHaveText("5");
    await expect(summary()).toHaveText("10 team arrows per pass, 6 passes");
    // Once chosen, a new team size does not reset it: 5 is valid for a team of 4.
    await page.getByLabel("Team size (2 to 6)").fill("4");
    await expect(nPass()).toHaveText("5");
    await expect(summary()).toHaveText("20 team arrows per pass, 3 passes");
    // A total that does not allow 5 snaps to the nearest valid value, never one that fails to divide.
    await page.getByLabel("Total arrows (whole team)").fill("48");
    // 48 / 4 = 12 has six divisors, so the control has six positions.
    await expect(slider()).toHaveAttribute("aria-valuemax", "5");
    const k = Number(await nPass().textContent());
    expect(48 % (4 * k)).toBe(0);
  });

  test("a team event continues to Stage 2 with the teams stored", async () => {
    await open([NEW_RR], "#/e/tr-new/setup/1");
    await page.getByText("Teams", { exact: true }).click();
    await page.getByLabel("Number of teams").fill("3");
    await expect(summary()).toBeVisible({ timeout: 120_000 });
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page).toHaveURL(/setup\/2$/);
  });
});

test.describe("Stage 1 of a team single match (UI-43)", () => {
  test("team defaults are 2 / 5 / 4 and individual ones return when unchanged", async () => {
    await open([NEW_MATCH], "#/e/tm-new/setup/1");
    await expect(page.getByLabel("Arrows per set")).toHaveValue("3");
    await expect(page.getByLabel("Set points to win")).toHaveValue("6");
    await page.getByText("Teams", { exact: true }).click();
    await expect(page.getByLabel("Team size (2 to 6)")).toHaveValue("2");
    await expect(page.getByLabel("Arrows per set (per archer)")).toHaveValue("2");
    await expect(page.getByLabel("Set points to win")).toHaveValue("5");
    await page.getByText("Cumulative system").click();
    await expect(page.getByLabel("Arrows per end (per archer)")).toHaveValue("2");
    await expect(page.getByLabel("Number of ends")).toHaveValue("4");
    await page.getByText("Individuals", { exact: true }).click();
    await expect(page.getByLabel("Arrows per end", { exact: true })).toHaveValue("3");
    await expect(page.getByLabel("Number of ends")).toHaveValue("5");
  });
});

const STAGE1_TEAMS = fixtureDoc(
  "apply_stage1@-1",
  { id: "tr-s1", name: "Team night" },
  "team_round_robin",
);
const TEAMS = [
  {
    name: "Reds",
    members: [
      { name: "Ann", handicap: "30" },
      { name: "Abe", handicap: "45" },
    ],
  },
  {
    name: "Blues",
    members: [
      { name: "Ben", handicap: "35" },
      { name: "Bea", handicap: "40" },
    ],
  },
  {
    name: "Greens",
    members: [
      { name: "Cal", handicap: "50" },
      { name: "Cy", handicap: "25" },
    ],
  },
];

/**
 * Seed the Stage 1 team event and open its Stage 2 once the engine's lists have loaded.
 *
 * @param size - The viewport.
 */
async function openTeamStage2(size = { width: 1440, height: 900 }) {
  await page.setViewportSize(size);
  await page.goto("./");
  await seed(page, { events: [STAGE1_TEAMS] });
  await page.goto("./#/e/tr-s1/setup/2");
  await expect(page.getByRole("button", { name: "Continue" })).toBeEnabled({ timeout: 240_000 });
}

/**
 * Type the teams into the form.
 *
 * @param teams - Team names and members' names and handicaps.
 */
async function typeTeams(teams: typeof TEAMS) {
  for (const [t, team] of teams.entries()) {
    await page.getByLabel(`Team name, team ${t + 1}`).fill(team.name);
    for (const [m, member] of team.members.entries()) {
      const who = `team ${t + 1} member ${m + 1}`;
      await page.getByLabel(`Name, ${who}`).fill(member.name);
      await page.getByRole("combobox", { name: `Bowstyle, ${who}` }).click();
      await page.getByRole("option", { name: "Recurve", exact: true }).click();
      await page.getByLabel(`Handicap, ${who}`).fill(member.handicap);
    }
  }
}

test.describe("Stage 2 of a team round robin (UI-44)", () => {
  test("a repeated team name is refused with its section highlighted and nothing lost", async () => {
    await openTeamStage2();
    await typeTeams([TEAMS[0], { ...TEAMS[1], name: "reds" }, TEAMS[2]]);
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByTestId("stage2-error")).toContainText("have the same name");
    await expect(page).toHaveURL(/setup\/2$/);
    await expect(page.getByTestId("team-section-1")).toHaveAttribute("data-invalid", "true");
    await expect(page.getByTestId("team-section-0")).not.toHaveAttribute("data-invalid");
    // The bridge names a team, so the team name box is the one marked invalid.
    await expect(page.getByLabel("Team name, team 2")).toHaveAttribute("aria-invalid", "true");
    for (const [t, team] of TEAMS.entries()) {
      for (const [m, member] of team.members.entries()) {
        await expect(page.getByLabel(`Name, team ${t + 1} member ${m + 1}`)).toHaveValue(
          member.name,
        );
        await expect(page.getByLabel(`Handicap, team ${t + 1} member ${m + 1}`)).toHaveValue(
          member.handicap,
        );
      }
    }
    await expect(page.getByLabel("Team name, team 2")).toHaveValue("reds");
  });

  test("a member name repeated across teams is refused with that member's row highlighted", async () => {
    await openTeamStage2();
    await typeTeams([
      TEAMS[0],
      { ...TEAMS[1], members: [{ name: "ann", handicap: "35" }, TEAMS[1].members[1]] },
      TEAMS[2],
    ]);
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByTestId("stage2-error")).toContainText("have the same name");
    await expect(page).toHaveURL(/setup\/2$/);
    const invalid = page.locator("[data-testid^=team-section-] tr[data-invalid=true]");
    await expect(invalid).toHaveCount(1);
    await expect(page.getByLabel("Name, team 2 member 1")).toHaveValue("ann");
    await expect(page.getByLabel("Name, team 1 member 1")).toHaveValue("Ann");
  });

  test("valid teams are stored and Stage 3 opens", async () => {
    await openTeamStage2();
    await typeTeams(TEAMS);
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page).toHaveURL(/setup\/3$/, { timeout: 60_000 });
  });

  test("the phone layout shows one card per team and the updating control is hidden", async () => {
    await openTeamStage2({ width: 390, height: 844 });
    await expect(page.getByTestId("team-cards")).toBeVisible();
    await expect(page.locator("[data-testid^=team-card-]")).toHaveCount(3);
    await expect(page.getByTestId("team-sections")).toHaveCount(0);
    await expect(page.getByText("Update handicaps during matches")).toHaveCount(0);
  });

  test("advanced setup adds target columns and still has no updating control", async () => {
    const advanced = {
      ...STAGE1_TEAMS,
      id: "tr-adv",
      setup: { ...(STAGE1_TEAMS.setup as object), setup_mode: "advanced" },
    };
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("./");
    await seed(page, { events: [advanced] });
    await page.goto("./#/e/tr-adv/setup/2");
    await expect(page.getByRole("button", { name: "Continue" })).toBeEnabled({ timeout: 240_000 });
    await expect(page.getByRole("combobox", { name: "Distance, team 1 member 1" })).toBeVisible();
    await expect(page.getByText("Update handicaps during matches")).toHaveCount(0);
  });
});

/** No heading or column header of the page may say "Archer" or name a handicap (AISpec 5.11). */
async function expectTeamWording() {
  const headers = await page.locator("th, h1, h2, h3, h4").allTextContents();
  const bad = headers.filter((text) => /\barchers?\b|handicap/i.test(text));
  expect(bad, `headings and column headers: ${headers.join(" | ")}`).toEqual([]);
}

test.describe("A team round robin (UI-45)", () => {
  test("three teams run to completion with team wording and no handicap columns", async () => {
    test.setTimeout(600_000);
    await openTeamStage2();
    await typeTeams(TEAMS);
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page).toHaveURL(/setup\/3$/, { timeout: 60_000 });
    await expect(page.getByTestId("team-members")).toContainText("Reds: Ann (handicap 30)");
    await expectTeamWording();
    await page.getByRole("button", { name: "Confirm pairings and start event" }).click();
    await expect(page).toHaveURL(/\/pass$/);
    await expect(page.getByText("6 team arrows per pass (3 per archer, teams of 2)")).toBeVisible();

    for (let pass = 1; pass <= 6; pass++) {
      await expect(page.getByRole("heading", { name: `Pass ${pass} of 6` })).toBeVisible();
      await expectTeamWording();
      for (let match = 0; match < 2; match++) {
        await page.getByRole("link", { name: "Enter scores" }).first().click();
        const inputs = page.getByLabel(/score \(0-\d+\)$/);
        await expect(inputs.first()).toBeEditable();
        await inputs.nth(0).fill(String(50 + match));
        if ((await inputs.count()) > 1) await inputs.nth(1).fill(String(30 - pass));
        await page.getByRole("button", { name: "Save scores" }).click();
        await expect(page.getByTestId("match-saved")).toBeVisible();
        if (match === 0) await expectTeamWording();
        await page.getByRole("link", { name: "Back to overview" }).first().click();
      }
      await expect(page.getByTestId("scored-count")).toHaveText("2 of 2 matches scored");
      if (pass < 6) {
        await page.getByRole("button", { name: "Advance to next pass" }).click();
        await page.getByRole("dialog").getByRole("button", { name: "Advance" }).click();
      }
    }
    await expect(page.getByTestId("completion")).toBeVisible();
    await expect(page.getByRole("button", { name: "Team results (CSV)" })).toBeVisible();

    for (const tab of ["leaderboard", "pairwise", "passes", "archers"]) {
      await page.goto(`./#/e/${(page.url().match(/\/e\/([^/]+)/) ?? [])[1]}/results/${tab}`);
      await expect(page.getByRole("heading", { name: "Event results" })).toBeVisible();
      await expect(page.getByRole("tab", { name: "Teams" })).toBeVisible();
      await expectTeamWording();
    }
  });

  test("the CSV downloads have the fixtures' headers and the team file name", async () => {
    const done = fixtureDoc("record_match@-1", { id: "tr-done", name: "Done" }, "team_round_robin");
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("./");
    await seed(page, { events: [done] });
    await page.goto("./#/e/tr-done/results/leaderboard");
    await expect(page.getByTestId("leaderboard-table")).toBeVisible({ timeout: 240_000 });
    const exports = fixtureSteps("team_round_robin", "export");
    for (const [label, kind, name] of [
      ["Leaderboard (CSV)", "leaderboard_csv", /^leaderboard_\d{8}-\d{6}\.csv$/],
      ["Team results (CSV)", "archer_results_csv", /^team-results_\d{8}-\d{6}\.csv$/],
    ] as const) {
      await page.getByRole("button", { name: "Download" }).click();
      const [download] = await Promise.all([
        page.waitForEvent("download", { timeout: 200_000 }),
        page.getByRole("menuitem", { name: label }).click(),
      ]);
      expect(download.suggestedFilename()).toMatch(name);
      const text = readFileSync(await download.path(), "utf-8");
      const expected = exports.find((s) => s.payload.kind === kind)?.result.data?.content as string;
      expect(text.split("\n")[0].trim()).toBe(expected.split("\n")[0].trim());
    }
  });
});

const TEAM_MATCH = fixtureDoc(
  "apply_stage2@-1",
  { id: "tm-run", name: "Team final" },
  "team_single_match",
);

/**
 * Enter one set or shoot-off for Reds and Blues through the form.
 *
 * @param reds - Reds' team total.
 * @param blues - Blues' team total.
 * @param kind - The button's noun ("set" or "shoot-off").
 */
async function enterTeams(reds: number, blues: number, kind = "set") {
  const word = kind === "shoot-off" ? "shoot-off score" : "score";
  await page.getByLabel(new RegExp(`^Reds ${word} \\(0-\\d+\\)$`)).fill(String(reds));
  await page.getByLabel(new RegExp(`^Blues ${word} \\(0-\\d+\\)$`)).fill(String(blues));
  await page.getByRole("button", { name: `Save ${kind}`, exact: true }).click();
}

test.describe("A team single match (UI-46)", () => {
  test("level sets reach a shoot-off entered as team totals and only 'same handicaps' is offered", async () => {
    test.setTimeout(300_000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("./");
    await seed(page, { events: [TEAM_MATCH] });
    await page.goto("./#/e/tm-run/match");
    await expect(page.getByRole("heading", { level: 1, name: "Reds vs Blues" })).toBeVisible({
      timeout: 240_000,
    });
    await expect(page.getByTestId("team-members")).toContainText("Reds: Rae, Rob");
    await expect(page.getByText("Team total of Rae, Rob")).toBeVisible();
    // 2 arrows per archer in a team of 2: a set of 4 arrows, maximum 40.
    await expect(page.getByLabel(/^Reds score \(0-40\)$/)).toBeVisible();
    for (let set = 1; set <= 4; set++) await enterTeams(30, 30);
    await expect(page.getByTestId("set-points")).toHaveText("Set points: Reds 4 - 4 Blues");
    await expect(page.getByTestId("shoot-off-alert")).toContainText("one arrow from each member");
    // One arrow per member: a team total of at most 2 x 10.
    await expect(page.getByLabel(/^Reds shoot-off score \(0-20\)$/)).toBeVisible();
    await enterTeams(15, 15, "shoot-off");
    // The engine's single match message still says "competitor's" for teams (logged for the owner).
    await expect(page.getByTestId("match-error")).toContainText(
      /Tick which (team|competitor)'s arrow/,
    );
    await page.getByTestId("tiebreak").getByRole("radio", { name: "Blues" }).check();
    await page.getByRole("button", { name: "Save shoot-off", exact: true }).click();
    await expect(page.getByTestId("match-result")).toContainText(
      "Blues won the shoot-off (closest to the middle) after 4-4 on set points.",
    );
    await expect(page.getByTestId("match-handicaps")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Rematch, same handicaps" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Rematch, updated handicaps" })).toHaveCount(0);
    await expect(page.getByTestId("rematch-updated-handicaps")).toHaveCount(0);
    await expectTeamWording();

    await page.getByRole("button", { name: "Rematch, same handicaps" }).click();
    await expect(page.getByTestId("series-tally")).toContainText("Series");
  });
});
