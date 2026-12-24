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
