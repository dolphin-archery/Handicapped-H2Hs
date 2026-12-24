import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { openRoute, ROUTES } from "./routes";

/** UI-50: the "How to use this page" panels and field descriptions (Feedback 12, UISpec 7.3). */

const helpBox = (page: Page) => page.getByRole("checkbox", { name: "Help", exact: true });
const helpLabel = (page: Page) => page.locator("label", { hasText: /^Help$/ });
const panel = (page: Page) => page.getByTestId("help-panel");
const SCHEMES = ["light", "dark"] as const;

/**
 * The serious or critical axe findings in a colour scheme, as short lines.
 *
 * @param page - The page.
 * @param scheme - The colour scheme to scan in.
 * @returns One line per finding (rule and the start of the element).
 */
async function scan(page: Page, scheme: (typeof SCHEMES)[number]): Promise<string[]> {
  await page.emulateMedia({ colorScheme: scheme });
  await page.waitForTimeout(200); // let the new colours settle before the scan
  const { violations } = await new AxeBuilder({ page }).analyze();
  return violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.html.slice(0, 100)}`));
}

/** Review route name -> the page key its panel carries (`data-help-page`). */
const PANELS: Record<string, string> = {
  home: "home",
  stage1: "stage1",
  "team-stage1": "stage1",
  "sm-stage1": "matchStage1",
  "tm-stage1": "matchStage1",
  stage2: "stage2",
  "stage2-advanced": "stage2",
  "team-stage2": "stage2",
  "sm-stage2": "matchStage2",
  "tm-stage2": "matchStage2",
  stage3: "stage3",
  pass: "pass",
  "match-new": "match",
  "team-match-new": "match",
  "sm-scoring": "singleMatch",
  "sm-shoot-off": "singleMatch",
  "tm-scoring": "singleMatch",
  "sm-series": "series",
  calculator: "calculator",
  maths: "maths",
};

for (const [name, key] of Object.entries(PANELS)) {
  test(`${name}: the help panel shows with Help on and not with Help off`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width: 390, height: 844 });
    const route = ROUTES.find((r) => r.name === name)!;
    await openRoute(page, route);
    await expect(helpBox(page)).not.toBeChecked();
    await expect(panel(page)).toHaveCount(0);
    // Serious axe findings with Help off at 390 px: some pages already have them (a table that
    // scrolls sideways inside its card), and Help must add none.
    const before: string[][] = [];
    for (const scheme of SCHEMES) before.push(await scan(page, scheme));
    await helpLabel(page).click();
    await expect(panel(page)).toHaveCount(1);
    await expect(panel(page)).toHaveAttribute("data-help-page", key);
    await expect(panel(page).getByText("How to use this page")).toBeVisible();
    for (const [i, scheme] of SCHEMES.entries()) {
      const after = await scan(page, scheme);
      expect(after.filter((line) => !before[i].includes(line))).toEqual([]);
    }
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      ),
    ).toBe(0);
    await helpLabel(page).click();
    await expect(panel(page)).toHaveCount(0);
  });
}

test("Stage 1 field descriptions appear only with Help on, team steps only for teams", async ({
  page,
}) => {
  await openRoute(
    page,
    ROUTES.find((r) => r.name === "stage1")!,
  );
  const description = page.getByText("How many archers take part, at least 2.");
  await expect(description).toHaveCount(0);
  await helpLabel(page).click();
  await expect(description).toBeVisible();
  await expect(panel(page).getByText("team size", { exact: false })).toHaveCount(0);

  await openRoute(
    page,
    ROUTES.find((r) => r.name === "team-stage1")!,
  );
  await helpLabel(page).click();
  await expect(panel(page).getByText("enter the team size", { exact: false })).toBeVisible();
  await expect(page.getByText("How many teams take part, at least 2.")).toBeVisible();
});

test("the score boxes and the single match entry gain descriptions with Help on", async ({
  page,
}) => {
  await openRoute(
    page,
    ROUTES.find((r) => r.name === "match-new")!,
  );
  await helpLabel(page).click();
  await expect(
    page.getByText("The total of all this competitor's arrows in this pass"),
  ).toHaveCount(2);

  await openRoute(
    page,
    ROUTES.find((r) => r.name === "sm-scoring")!,
  );
  await helpLabel(page).click();
  await expect(
    page.getByText("The total of this competitor's arrows in this set or end"),
  ).toHaveCount(2);
});

test("the New event dialog and the calculator drawer show help with Help on", async ({ page }) => {
  await openRoute(
    page,
    ROUTES.find((r) => r.name === "home")!,
  );
  await helpLabel(page).click();
  await page.getByRole("button", { name: "New event" }).first().click();
  await expect(page.getByTestId("new-event-help")).toBeVisible();
  await page.keyboard.press("Escape");

  await openRoute(
    page,
    ROUTES.find((r) => r.name === "stage2")!,
  );
  await helpLabel(page).click();
  await page.getByRole("button", { name: "Handicap calculator" }).click();
  await expect(page.getByRole("dialog").getByTestId("help-panel")).toHaveAttribute(
    "data-help-page",
    "calculator",
  );
});

test("pages that take no input never show a panel", async ({ page }) => {
  await openRoute(
    page,
    ROUTES.find((r) => r.name === "about")!,
  );
  await expect(panel(page)).toHaveCount(0);
  await openRoute(
    page,
    ROUTES.find((r) => r.name === "results-leaderboard")!,
  );
  await expect(panel(page)).toHaveCount(0);
});
