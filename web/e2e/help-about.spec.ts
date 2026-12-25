import { expect, test, type Page } from "@playwright/test";
import { fixtureDoc, readStored, seed } from "./seed";

/** UI-49 (Help toggle) and UI-51 (About page overview). */

const STAGE1 = fixtureDoc("apply_stage1", { id: "ev-setup", name: "Club night" });

const helpBox = (page: Page) => page.getByRole("checkbox", { name: "Help", exact: true });

// The checkbox input is visually hidden, so visibility and clicks go through its label.
const helpLabel = (page: Page) => page.locator("label", { hasText: /^Help$/ });

test.beforeEach(async ({ page }) => {
  await page.goto("./");
});

test("the Help toggle is off by default, turns on, and survives a reload", async ({ page }) => {
  await expect(helpLabel(page)).toBeVisible();
  await expect(helpBox(page)).not.toBeChecked();
  await helpLabel(page).click();
  await expect(helpBox(page)).toBeChecked();
  // The setting is written to IndexedDB without waiting; let it land before reloading.
  await expect
    .poll(async () => (await readStored(page, "settings")) as unknown)
    .toMatchObject({ help: true });
  await page.reload();
  await expect(helpBox(page)).toBeChecked();
});

test("the Help toggle shows on pages with input and is absent elsewhere", async ({ page }) => {
  await seed(page, { events: [STAGE1] });
  for (const route of ["./#/", "./#/calculator", "./#/maths", "./#/e/ev-setup/setup/2"]) {
    await page.goto(route);
    await expect(helpLabel(page)).toBeVisible({ timeout: 60_000 });
  }
  await page.goto("./#/about");
  await expect(page.getByRole("heading", { name: "About Handicapped H2Hs" })).toBeVisible();
  await expect(helpBox(page)).toHaveCount(0);
});

test("the About page names every mode and links to How it works", async ({ page }) => {
  await page.goto("./#/about");
  const main = page.getByRole("main");
  for (const word of [
    "Round robin",
    "Single match",
    "sets",
    "cumulative",
    "rematch",
    "Individuals or teams",
    "Simple or advanced setup",
    "Handicap updating",
    "Graph view",
    "Help",
  ]) {
    await expect(main.getByText(word, { exact: false }).first()).toBeVisible();
  }
  await page.getByTestId("about-maths-link").click();
  await expect(page).toHaveURL(/#\/maths$/);
});
