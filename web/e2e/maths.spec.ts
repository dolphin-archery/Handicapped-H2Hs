import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

/** UI-31 onwards: the How it works page (`#/maths`). */

test("the navbar opens the page and the full explanation shows and hides", async ({
  page,
  isMobile,
}) => {
  await page.goto("./");
  // On a phone the navbar is an off-canvas drawer (x < 0 until the burger opens it).
  if (isMobile) await page.getByRole("button", { name: "Open navigation" }).click();
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "How it works" })
    .click();
  await expect(page).toHaveURL(/#\/maths$/);
  await expect(page.getByRole("heading", { level: 1, name: "How it works" })).toBeVisible();
  const full = page.getByRole("heading", { name: "The full explanation" });
  await expect(full).toBeHidden();
  await page.getByRole("button", { name: "Show the full explanation" }).click();
  await expect(full).toBeVisible();
  await expect(page.locator(".katex").first()).toBeVisible();
  await page.getByRole("button", { name: "Hide the full explanation" }).click();
  await expect(full).toBeHidden();
});

test("every figure of the simple explanation has a caption and an accessible name", async ({
  page,
}) => {
  await page.goto("./#/maths");
  const simple = page.getByTestId("simple-explanation");
  const figures = simple.locator(":scope > figure");
  await expect(figures).toHaveCount(6); // the fifth is the single match set (UI-41), the sixth the team figure (UI-47)
  for (const figure of await figures.all()) {
    await figure.scrollIntoViewIfNeeded();
    await expect(figure).toBeVisible();
    await expect(figure.locator("figcaption")).toBeVisible();
    await expect(figure.locator("figcaption")).not.toHaveText("");
    const drawings = figure.locator('[role="img"]');
    expect(await drawings.count()).toBeGreaterThan(0);
    for (const drawing of await drawings.all()) {
      await expect(drawing).toBeVisible();
      expect(((await drawing.getAttribute("aria-label")) ?? "").length).toBeGreaterThan(20);
    }
  }
  // The charts are drawn (not blank canvases): each canvas has a non-zero size.
  for (const canvas of await simple.locator("canvas").all()) {
    const box = await canvas.boundingBox();
    expect(box?.width ?? 0).toBeGreaterThan(100);
    expect(box?.height ?? 0).toBeGreaterThan(60);
  }
});

test("the single match section explains sets, cumulative and shoot-offs, in both explanations", async ({
  page,
}) => {
  await page.goto("./#/maths");
  const simple = page.getByTestId("simple-explanation");
  await expect(simple.getByRole("heading", { name: "Single matches" })).toBeVisible();
  for (const topic of ["The set system.", "The cumulative system.", "Shoot-offs.", "Rematches."]) {
    await expect(simple.getByText(topic, { exact: true })).toBeVisible();
  }
  // The figure's numbers come from the engine: the lower raw score has the higher percentile.
  await expect(simple.locator("figcaption").nth(4)).toContainText("40.8%");
  await expect(simple.locator("figcaption").nth(4)).toContainText("77.4%");
  await page.getByRole("button", { name: "Show the full explanation" }).click();
  const heading = page.getByRole("heading", { name: "10. Single matches" });
  await expect(heading).toBeVisible();
  await expect(page.getByRole("heading", { name: "12. Table of symbols" })).toBeVisible();
  await expect(
    page.getByRole("region", {
      name: /^Worked example: A is handicap 30, B is handicap 50, 3-arrow sets/,
    }),
  ).toContainText("77.4%");
});

test("the teams section explains the sum of the members' spreads, in both explanations", async ({
  page,
}) => {
  await page.goto("./#/maths");
  const simple = page.getByTestId("simple-explanation");
  await expect(simple.getByRole("heading", { name: "Teams" })).toBeVisible();
  // The figure's numbers come from the engine: two members averaging 27.7 and 23.4 give a team average of 51.1.
  const caption = simple.locator("figcaption").last();
  await expect(caption).toContainText("27.7");
  await expect(caption).toContainText("23.4");
  await expect(caption).toContainText("51.1");
  await expect(caption).toContainText("18.8%");
  await page.getByRole("button", { name: "Show the full explanation" }).click();
  await expect(page.getByRole("heading", { name: "11. Teams" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "12. Table of symbols" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "13. Limitations" })).toBeVisible();
});

test("the simple explanation has no equations and no code names", async ({ page }) => {
  await page.goto("./#/maths");
  const simple = page.getByTestId("simple-explanation");
  await expect(simple.getByRole("heading", { name: "The percentile method" })).toBeVisible();
  await expect(simple.locator(".katex")).toHaveCount(0);
});

test("the open page names no code, has the references and a symbol table", async ({ page }) => {
  await page.goto("./#/maths");
  await page.getByRole("button", { name: "Show the full explanation" }).click();
  const main = page.getByRole("main");
  await expect(main.getByRole("heading", { name: "14. References" })).toBeVisible();
  await expect(main.getByTestId("symbol-table").locator(".katex").first()).toBeVisible();
  const text = (await main.innerText()).replace(/References[\s\S]*$/, "");
  for (const name of ["per_arrow_pmf", "handicap_scheme", "stats.py", "h2h", "archeryutils"]) {
    expect(text).not.toContain(name);
  }
  // Headings never skip a level.
  const levels = await main
    .locator("h1, h2, h3, h4")
    .evaluateAll((nodes) => nodes.map((node) => Number(node.tagName.slice(1))));
  levels.forEach((level, i) => {
    if (i > 0) expect(level - levels[i - 1]).toBeLessThanOrEqual(1);
  });
});

for (const scheme of ["light", "dark"] as const) {
  test(`the open page fits a phone and has no serious accessibility violations (${scheme})`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ colorScheme: scheme });
    await page.goto("./#/maths");
    await page.getByRole("button", { name: "Show the full explanation" }).click();
    await expect(page.locator(".katex").first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
    const { violations } = await new AxeBuilder({ page }).analyze();
    const serious = violations
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => `${v.id}: ${v.nodes[0]?.html.slice(0, 100)}`);
    expect(serious).toEqual([]);
  });
}

test("the page text is readable before the engine has loaded", async ({ page }) => {
  // The engine's runtime comes from the Pyodide CDN. Holding the request open (never answering it)
  // keeps the engine loading for the whole test; aborting it made the engine fail at once on fast
  // machines, so the "Loading the demo" status could vanish before it was checked.
  await page.route("**://cdn.jsdelivr.net/**", () => {});
  await page.goto("./#/maths");
  await expect(page.getByRole("heading", { name: "The percentile method" })).toBeVisible();
  await expect(page.getByText("A higher percentile means a better pass")).toBeVisible();
  await expect(page.getByRole("status", { name: "Loading the demo" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Show the full explanation" })).toBeEnabled();
  await page.getByRole("button", { name: "Show the full explanation" }).click();
  await expect(page.getByRole("heading", { name: "14. References" })).toBeVisible();
});

test("the live demo: changing a handicap moves the curve and the percentile text", async ({
  page,
}) => {
  test.setTimeout(240_000);
  await page.goto("./#/maths");
  const demo = page.getByTestId("maths-demo");
  await expect(demo.getByTestId("demo-results")).toBeVisible({ timeout: 200_000 });
  await expect(demo.getByTestId("demo-mean-a")).toContainText("handicap 30: average");
  // The round is chosen from the Stage 1 list.
  await demo.getByRole("combobox", { name: "Round" }).click();
  await page.getByRole("option", { name: "WA 18m", exact: true }).click();
  await expect(demo.getByTestId("demo-mean-a")).toContainText("average 110.8");
  const peaks = async () => demo.locator("canvas").getAttribute("data-peaks");
  const before = await peaks();
  await demo.getByLabel("Archer A score (optional)").fill("108");
  await demo.getByLabel("Archer B score (optional)").fill("95");
  // Wait for the result that needs both scores: A's percentile alone appears before B's score is
  // processed, and reading the text then caught the page between the two updates.
  await expect(demo.getByTestId("demo-winner")).toHaveText("B wins on percentile.");
  const text = await demo.getByTestId("demo-results").innerText();
  expect(text).toContain("at percentile 18.9%");
  expect(text).toContain("at percentile 62.6%");
  await demo.getByLabel("Archer B handicap").fill("40");
  await expect(demo.getByTestId("demo-mean-b")).toContainText("handicap 40");
  await expect.poll(peaks).not.toBe(before);
  const after = await demo.getByTestId("demo-results").innerText();
  expect(after).not.toContain("62.6%");
});

test("the page makes no request outside the site apart from Pyodide and PyPI", async ({
  page,
  baseURL,
}) => {
  const origin = new URL(baseURL ?? "").origin;
  const foreign = new Set<string>();
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.protocol === "data:" || url.protocol === "blob:") return;
    if (url.origin === origin) return;
    foreign.add(url.host);
  });
  await page.goto("./#/maths");
  await page.getByRole("button", { name: "Show the full explanation" }).click();
  await expect(page.locator(".katex").first()).toBeVisible();
  await page.waitForLoadState("networkidle");
  const allowed = new Set(["cdn.jsdelivr.net", "pypi.org", "files.pythonhosted.org"]);
  expect([...foreign].filter((host) => !allowed.has(host))).toEqual([]);
});

/**
 * Review screenshots of the page (UILoopPrompt step 4), skipped unless SCREENSHOT_DIR is set:
 * the full explanation closed and open, at 1440x900 and 390x844, light and dark. The demo is
 * shot on its own once the engine has answered.
 */
const dir = process.env.SCREENSHOT_DIR;
for (const viewport of [
  { name: "desktop", width: 1440, height: 900 },
  { name: "phone", width: 390, height: 844 },
]) {
  for (const scheme of ["light", "dark"] as const) {
    test(`screenshots ${viewport.name} ${scheme}`, async ({ page }, info) => {
      test.skip(!dir || info.project.name !== "chromium", "set SCREENSHOT_DIR (chromium only)");
      test.setTimeout(240_000);
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto("./#/maths");
      await page.getByRole("heading", { level: 1, name: "How it works" }).waitFor();
      const demo = page.getByTestId("maths-demo");
      await expect(demo.getByTestId("demo-results")).toBeVisible({ timeout: 200_000 });
      await demo.getByRole("combobox", { name: "Round" }).click();
      await page.getByRole("option", { name: "WA 18m", exact: true }).click();
      await demo.getByLabel("Archer A score (optional)").fill("108");
      await demo.getByLabel("Archer B score (optional)").fill("95");
      await expect(demo.getByTestId("demo-winner")).toBeVisible();
      await page.waitForLoadState("networkidle");
      await demo.screenshot({ path: `${dir}/maths-demo-${viewport.name}-${scheme}.png` });
      await page.screenshot({
        path: `${dir}/maths-closed-${viewport.name}-${scheme}.png`,
        fullPage: true,
      });
      await page.getByRole("button", { name: "Show the full explanation" }).click();
      await expect(page.locator(".katex").first()).toBeVisible();
      await page.waitForTimeout(500); // the Collapse transition
      await page.screenshot({
        path: `${dir}/maths-open-${viewport.name}-${scheme}.png`,
        fullPage: true,
      });
    });
  }
}
