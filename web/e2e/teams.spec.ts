import { expect, test, type Page } from "@playwright/test";
import { fixtureDoc, seed } from "./seed";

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
    await expect(nPass()).toHaveText("3");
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
    await expect(summary()).toBeVisible();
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
