import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

/** UI-31 onwards: the How it works page (`#/maths`). */

test("the navbar opens the page and the full explanation shows and hides", async ({ page }) => {
  await page.goto("./");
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
  const figures = simple.locator("figure");
  await expect(figures).toHaveCount(4);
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
  await expect(main.getByRole("heading", { name: "12. References" })).toBeVisible();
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
      await page.waitForLoadState("networkidle");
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
