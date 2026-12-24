import { readFileSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { fixtureDoc, fixtureSteps, readStored, seed, setGraphView } from "./seed";

/**
 * Feedback 10 (UI-36 to UI-40) through the real engine, on one shared page (serial); each test
 * seeds its own events from the bridge fixtures in tests/fixtures/bridge (single_match.json and
 * single_match_cumulative.json), so the expected values are the engine's own.
 */

type Doc = Record<string, unknown> & { id: string; series: SeriesEntry[] };
interface SeriesEntry {
  handicap_mode: string;
  ends: Record<string, number>[];
  shoot_off: { scores: Record<string, number>; closest: number | null } | null;
}

/** A single match document at Stage 1's end (set system, Portsmouth, nothing entered). */
const SETUP = fixtureDoc("apply_match_setup@-1", { id: "sm-setup" }, "single_match") as Doc;
/** The same match started: Ann and Ben, both handicap 35, no set shot. */
const STARTED = fixtureDoc("apply_stage2@-1", { id: "sm-run" }, "single_match") as Doc;
/** The cumulative scenario started (advanced setup, 70 m, two ends of three arrows). */
const CUMULATIVE = fixtureDoc("apply_stage2", { id: "sm-cum" }, "single_match_cumulative") as Doc;

/** The fixture's sets that lead to 5-5 on set points (Ann, Ben). */
const LEVEL_SETS: [number, number][] = [
  [28, 26],
  [26, 28],
  [27, 27],
  [27, 27],
  [27, 27],
];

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
 * A copy of a started match with sets (and perhaps a shoot-off) already entered.
 *
 * @param doc - The started single match document.
 * @param id - The new event id.
 * @param sets - Ann's and Ben's score for each set or end.
 * @param shootOff - The shoot-off, if there is one.
 * @returns The document.
 */
function withSets(
  doc: Doc,
  id: string,
  sets: [number, number][],
  shootOff: SeriesEntry["shoot_off"] = null,
): Doc {
  const entry = { ...doc.series[0], ends: sets.map(([a, b]) => ({ "0": a, "1": b })) };
  return { ...doc, id, series: [{ ...entry, shoot_off: shootOff }] };
}

/**
 * Seed events and open a route once the engine has answered.
 *
 * @param docs - The events.
 * @param hash - The route, e.g. "#/e/sm-run/match".
 * @param ready - What shows once the page has loaded.
 */
async function open(docs: Doc[], hash: string, ready: (p: Page) => Locator) {
  await page.goto("./");
  await seed(page, { events: docs });
  await page.goto(`./${hash}`);
  await expect(ready(page)).toBeVisible({ timeout: 240_000 });
}

const openMatch = (doc: Doc) =>
  open([doc], `#/e/${doc.id}/match`, (p) => p.getByRole("heading", { level: 1 }));

/** Click a `SegmentedControl` option (its radio input is visually hidden). */
const pick = (label: string) =>
  page.locator("label", { hasText: new RegExp(`^${label}$`) }).click();

/**
 * Enter one set or end through the form.
 *
 * @param a - Ann's score.
 * @param b - Ben's score.
 * @param kind - The button's noun ("set", "end" or "shoot-off").
 */
async function enter(a: number, b: number, kind = "set") {
  const word = kind === "shoot-off" ? "shoot-off score" : "score";
  await page.getByLabel(new RegExp(`^Ann ${word} \\(0-\\d+\\)$`)).fill(String(a));
  await page.getByLabel(new RegExp(`^Ben ${word} \\(0-\\d+\\)$`)).fill(String(b));
  await page.getByRole("button", { name: `Save ${kind}`, exact: true }).click();
}

/** The cells of the match table's rows, as text. */
async function tableRows(): Promise<string[][]> {
  const rows = page.getByTestId("match-table").locator("tbody tr");
  return rows.evaluateAll((trs) =>
    trs.map((tr) => [...tr.querySelectorAll("td")].map((td) => td.textContent ?? "")),
  );
}

/** The set rows the bridge recorded in a fixture step: number, scores, percentiles, set points. */
function expectedSetRows(step: number): string[][] {
  const steps = fixtureSteps("single_match");
  const data = steps[step].result.data as {
    match: {
      rows: {
        number: number;
        scores: string[];
        percentiles: string[];
        running: string[];
      }[];
    };
  };
  return data.match.rows.map((r) => [
    String(r.number),
    r.scores[0],
    r.percentiles[0],
    r.scores[1],
    r.percentiles[1],
    `${r.running[0]}-${r.running[1]}`,
  ]);
}

const storedSeries = async (id: string) =>
  (await readStored(page, `event:${id}`)) as { status: string; series: SeriesEntry[] };

test.describe("UI-36: the format choice", () => {
  test("New event asks for a format with no default, and each choice has its own Stage 1", async () => {
    await page.goto("./");
    await seed(page, { events: [] });
    await page.getByRole("button", { name: "New event" }).first().click();
    const dialog = page.getByRole("dialog", { name: "What kind of event?" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByRole("button")).toHaveCount(3); // the two choices and Close
    await expect(dialog).toContainText(
      "A group of archers or teams, each shooting against every other in turn.",
    );
    await expect(dialog).toContainText(
      "Two archers or teams in a one-off match, with optional rematches.",
    );
    // Dismissing the modal creates nothing.
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(page.getByTestId("event-card")).toHaveCount(0);

    await page.getByRole("button", { name: "New event" }).first().click();
    await page.getByTestId("format-single_match").click();
    await expect(page).toHaveURL(/#\/e\/[0-9a-f-]+\/setup\/1$/, { timeout: 240_000 });
    await expect(page.getByRole("heading", { name: "Stage 1" })).toBeVisible();
    await expect(page.getByText("Scoring system", { exact: true })).toBeVisible();
    await expect(page.getByLabel("Number of archers")).toHaveCount(0);
    await expect(page.getByText("Competitors", { exact: true }).first()).toBeVisible(); // step 2
    await expect(page.getByText("Pairings")).toHaveCount(0);

    await page.goto("./");
    await page.getByRole("button", { name: "New event" }).first().click();
    await page.getByTestId("format-round_robin").click();
    await expect(page).toHaveURL(/#\/e\/[0-9a-f-]+\/setup\/1$/, { timeout: 240_000 });
    await expect(page.getByLabel("Number of archers")).toBeVisible();
    await expect(page.getByText("Pairings")).toBeVisible();

    await page.goto("./");
    const cards = page.getByTestId("event-card");
    await expect(cards).toHaveCount(2);
    const badges = await cards.getByTestId("format-badge").allTextContents();
    expect(badges.sort()).toEqual(["Round robin", "Single match"]);
  });

  test("a single match opens at its own routes and the navbar follows the format", async () => {
    await open([STARTED], "#/e/sm-run/pass", (p) => p.getByRole("heading", { level: 1 }));
    await expect(page).toHaveURL(/#\/e\/sm-run\/match$/); // a round robin route redirects
    const nav = page.getByRole("navigation", { name: "Main" });
    await expect(nav.getByRole("link", { name: "Match" })).toBeVisible();
    await expect(nav.getByRole("link", { name: "Results" })).toBeVisible();
    await expect(nav.getByText("Current pass")).toHaveCount(0);
    await page.goto("./#/e/sm-run/setup/3");
    await expect(page).toHaveURL(/#\/e\/sm-run\/match$/);
    // A match that has not started has no scoring page yet.
    await open([SETUP], "#/e/sm-setup/match", (p) => p.getByRole("heading", { name: "Stage 2" }));
    await expect(page).toHaveURL(/#\/e\/sm-setup\/setup\/2$/);
  });

  test("an imported schema 2 backup opens as a round robin", async () => {
    const old = structuredClone(
      fixtureDoc("start_event", { id: "old-ev", name: "Old night" }),
    ) as Record<string, unknown>;
    old.schema_version = 2;
    delete old.format;
    delete (old.setup as Record<string, unknown>).competitors;
    delete (old.setup as Record<string, unknown>).team_size;
    const backup = {
      format: "handicapped-h2hs-backup",
      version: 1,
      exported_at: "2026-10-04T15:30:12",
      events: [old],
    };
    await page.goto("./");
    await seed(page, { events: [] });
    await page.locator('input[type="file"]').setInputFiles({
      name: "backup.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(backup)),
    });
    const card = page.getByTestId("event-card");
    await expect(card).toContainText("Old night", { timeout: 240_000 });
    await expect(card.getByTestId("format-badge")).toHaveText("Round robin");
    const stored = (await readStored(page, "event:old-ev")) as Record<string, unknown>;
    expect(stored.schema_version).toBe(4);
    expect(stored.format).toBe("round_robin");
    await card.getByRole("button", { name: "Open" }).click();
    await expect(page).toHaveURL(/#\/e\/old-ev\/pass$/);
  });
});

test.describe("UI-37: single match setup", () => {
  test("defaults follow the system, 0 and 31 are refused, drafts survive a reload", async () => {
    const stage0 = fixtureDoc("new_document", { id: "sm-new" }, "single_match") as Doc;
    await open([stage0], "#/e/sm-new/setup/1", (p) => p.getByRole("button", { name: "Continue" }));
    // The system must be chosen: there is no default.
    await expect(page.getByRole("radio", { name: "Set system" })).not.toBeChecked();
    await expect(page.getByRole("radio", { name: "Cumulative system" })).not.toBeChecked();
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByTestId("stage1-error")).toContainText(
      "Choose a scoring system: the set system or the cumulative system.",
    );

    await pick("Set system");
    await expect(page.getByLabel("Arrows per set")).toHaveValue("3");
    await expect(page.getByLabel("Set points to win")).toHaveValue("6");
    await pick("Cumulative system");
    await expect(page.getByLabel("Arrows per end")).toHaveValue("3");
    await expect(page.getByLabel("Number of ends")).toHaveValue("5");

    for (const bad of ["0", "31"]) {
      await page.getByLabel("Arrows per end").fill(bad);
      await page.getByRole("button", { name: "Continue" }).click();
      await expect(page.getByTestId("stage1-error")).toContainText(
        `Arrows per end must be a whole number from 1 to 30`,
      );
    }
    await page.getByLabel("Number of ends").fill("0");
    await page.getByLabel("Arrows per end").fill("3");
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByTestId("stage1-error")).toContainText("Number of ends must");
    await expect(page).toHaveURL(/setup\/1$/);

    // A draft is stored while typing and restored after a reload.
    await pick("Set system");
    await page.getByLabel("Arrows per set").fill("4");
    await page.getByLabel("Set points to win").fill("7");
    await expect
      .poll(async () => {
        const draft = (await readStored(page, "draft:sm-new")) as
          | {
              stage1?: { arrows_per_end: string | number; system: string };
            }
          | undefined;
        return `${draft?.stage1?.system}/${draft?.stage1?.arrows_per_end}`;
      })
      .toBe("sets/4");
    await page.reload();
    await expect(page.getByLabel("Arrows per set")).toHaveValue("4", { timeout: 240_000 });
    await expect(page.getByLabel("Set points to win")).toHaveValue("7");
    await expect(page.getByRole("radio", { name: "Set system" })).toBeChecked();
  });

  test("Continue, Stage 2 checks and Start match open the match page", async () => {
    await open([SETUP], "#/e/sm-setup/setup/2", (p) =>
      p.getByRole("button", { name: "Start match" }),
    );
    await expect(page.getByText("Competitor 1")).toBeVisible();
    await expect(page.getByText("Competitor 2")).toBeVisible();
    await page.getByLabel("Name, competitor 1").fill("Ann");
    await page.getByRole("combobox", { name: "Bowstyle, competitor 1" }).click();
    await page.getByRole("option", { name: "Recurve", exact: true }).click();
    await page.getByLabel("Handicap, competitor 1").fill("35");
    await page.getByLabel("Name, competitor 2").fill("ann ");
    await page.getByRole("combobox", { name: "Bowstyle, competitor 2" }).click();
    await page.getByRole("option", { name: "Recurve", exact: true }).click();
    await page.getByLabel("Handicap, competitor 2").fill("151");
    await page.getByRole("button", { name: "Start match" }).click();
    // The first problem found is reported against its competitor, as in the round robin.
    await expect(page.getByTestId("stage2-error")).toContainText("Row 2: handicap must be between");
    await expect(page.getByLabel("Name, competitor 2")).toHaveValue("ann ");
    await page.getByLabel("Handicap, competitor 2").fill("35");
    await page.getByRole("button", { name: "Start match" }).click();
    await expect(page.getByTestId("stage2-error")).toContainText("same name");
    await page.getByLabel("Name, competitor 2").fill("Ben");
    await page.getByRole("button", { name: "Start match" }).click();
    await expect(page).toHaveURL(/#\/e\/sm-setup\/match$/);
    await expect(page.getByRole("heading", { name: "Ann vs Ben" })).toBeVisible();
    const stored = await storedSeries("sm-setup");
    expect(stored.status).toBe("running");
    expect(stored.series).toHaveLength(1);
    // The setup is now a read-only summary.
    await page.goto("./#/e/sm-setup/setup/1");
    await expect(page.getByTestId("setup-locked")).toBeVisible();
    await expect(page.getByRole("button", { name: "Continue" })).toHaveCount(0);
  });
});

test.describe("UI-38: single match scoring", () => {
  test("a set match won 6-2 ends with the result and no more entry", async () => {
    await openMatch(STARTED);
    await expect(page.getByTestId("entry-title")).toHaveText("Set 1");
    await enter(28, 26);
    await expect(page.getByTestId("set-points")).toHaveText("Set points: Ann 2 - 0 Ben");
    await expect(page.getByTestId("entry-title")).toHaveText("Set 2");
    await enter(28, 26);
    await enter(26, 28);
    await enter(28, 26);
    await expect(page.getByTestId("match-result")).toContainText("Ann won 6-2 on set points.");
    await expect(page.getByTestId("entry-card")).toHaveCount(0);
    expect((await tableRows()).map((r) => r.slice(0, 6))).toEqual([
      ["1", "28", "52.1%", "26", "5.6%", "2-0"],
      ["2", "28", "52.1%", "26", "5.6%", "4-0"],
      ["3", "26", "5.6%", "28", "52.1%", "4-2"],
      ["4", "28", "52.1%", "26", "5.6%", "6-2"],
    ]);
    const stored = await storedSeries("sm-run");
    expect(stored.status).toBe("complete");
    expect(stored.series[0].ends).toHaveLength(4);
    await expect(page.getByTestId("rematch-panel")).toBeVisible();
  });

  test("a 5-5 match goes to a shoot-off that asks for closest to the middle when tied", async () => {
    await openMatch(STARTED);
    for (const [a, b] of LEVEL_SETS) await enter(a, b);
    await expect(page.getByTestId("set-points")).toHaveText("Set points: Ann 5 - 5 Ben");
    // The values on screen are the bridge's recorded ones (fixture step 16).
    expect((await tableRows()).map((r) => r.slice(0, 6))).toEqual(expectedSetRows(16));
    await expect(page.getByTestId("shoot-off-alert")).toBeVisible();
    await expect(page.getByTestId("entry-title")).toHaveText("Shoot-off");
    await expect(page.getByTestId("tiebreak")).toHaveCount(0);

    await enter(9, 9, "shoot-off");
    // Tied on percentile and score: refused, scores kept, the choice appears.
    await expect(page.getByTestId("match-error")).toContainText(
      "Percentile and score are tied. Tick which competitor's arrow was closest to the middle",
    );
    await expect(page.getByLabel(/^Ann shoot-off score/)).toHaveValue("9");
    const tiebreak = page.getByTestId("tiebreak");
    await expect(tiebreak.getByRole("radio")).toHaveCount(2);
    await expect(tiebreak.getByRole("radio", { checked: true })).toHaveCount(0);
    await tiebreak.getByRole("radio", { name: "Ben" }).check();
    await page.getByRole("button", { name: "Save shoot-off", exact: true }).click();
    await expect(page.getByTestId("match-result")).toContainText(
      "Ben won the shoot-off (closest to the middle) after 5-5 on set points.",
    );
    await expect(page.getByTestId("shoot-off-line")).toContainText(
      "Ben wins (closest to the middle)",
    );
    const stored = await storedSeries("sm-run");
    expect(stored.series[0].shoot_off).toEqual({ scores: { "0": 9, "1": 9 }, closest: 1 });
    // Only the shoot-off can be corrected now (owner decision): no Edit on the sets.
    await expect(page.getByRole("button", { name: /^Edit Set/ })).toHaveCount(0);
    await page.getByRole("button", { name: "Edit the shoot-off" }).click();
    await expect(page.getByTestId("entry-title")).toHaveText("Correct the shoot-off");
    await page.getByLabel(/^Ann shoot-off score/).fill("10");
    await page.getByLabel(/^Ben shoot-off score/).fill("9");
    await page.getByRole("button", { name: "Save changed shoot-off" }).click();
    await expect(page.getByTestId("match-result")).toContainText(
      "Ann won the shoot-off (higher percentile) after 5-5 on set points.",
    );
  });

  test("a shoot-off decided by percentile needs no closest-to-the-middle choice", async () => {
    await open([withSets(STARTED, "sm-so", LEVEL_SETS)], "#/e/sm-so/match", (p) =>
      p.getByTestId("shoot-off-alert"),
    );
    await enter(10, 9, "shoot-off");
    await expect(page.getByTestId("match-result")).toContainText(
      "Ann won the shoot-off (higher percentile) after 5-5 on set points.",
    );
    await expect(page.getByTestId("tiebreak")).toHaveCount(0);
  });

  test("only the latest set can be edited, and a correction can reopen a decided match", async () => {
    await openMatch(
      withSets(STARTED, "sm-edit", [
        [28, 26],
        [26, 28],
      ]),
    );
    await expect(page.getByRole("button", { name: "Edit Set 2" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Edit Set 1" })).toHaveCount(0);
    await page.getByRole("button", { name: "Edit Set 2" }).click();
    await expect(page.getByTestId("entry-title")).toHaveText("Correct Set 2");
    await expect(page.getByLabel(/^Ann score/)).toHaveValue("26");
    await expect(page.getByLabel(/^Ben score/)).toHaveValue("28");
    await page.getByLabel(/^Ann score/).fill("28");
    await page.getByLabel(/^Ben score/).fill("26");
    await page.getByRole("button", { name: "Save changed set" }).click();
    await expect(page.getByTestId("set-points")).toHaveText("Set points: Ann 4 - 0 Ben");
    expect((await storedSeries("sm-edit")).series[0].ends[1]).toEqual({ "0": 28, "1": 26 });
    // Cancel leaves the entry alone.
    await page.getByRole("button", { name: "Edit Set 2" }).click();
    await page.getByRole("button", { name: "Cancel" }).click();
    await expect(page.getByTestId("entry-title")).toHaveText("Set 3");
    // Decide the match, then correct its last set so that it is open again.
    await enter(28, 26);
    await expect(page.getByTestId("match-result")).toContainText("Ann won 6-0 on set points.");
    await page.getByRole("button", { name: "Edit Set 3" }).click();
    await page.getByLabel(/^Ann score/).fill("20");
    await page.getByLabel(/^Ben score/).fill("28");
    await page.getByRole("button", { name: "Save changed set" }).click();
    await expect(page.getByTestId("match-result")).toHaveCount(0);
    await expect(page.getByTestId("entry-title")).toHaveText("Set 4");
    expect((await storedSeries("sm-edit")).status).toBe("running");
    // A score outside 0 to the maximum is refused with the bridge's message.
    await page.getByLabel(/^Ann score/).fill("31");
    await page.getByLabel(/^Ben score/).fill("20");
    await page.getByRole("button", { name: "Save set", exact: true }).click();
    await expect(page.getByTestId("match-error")).toContainText(
      "must be a whole number from 0 to 30",
    );
  });

  test("a cumulative match is won on total percentile (the bridge's fixture values)", async () => {
    await openMatch(CUMULATIVE);
    await expect(page.getByTestId("entry-title")).toHaveText("End 1");
    await enter(24, 20, "end");
    await enter(25, 22, "end");
    const steps = fixtureSteps("single_match_cumulative");
    const recorded = steps[5].result.data as {
      match: {
        result_line: string;
        rows: { number: number; scores: string[]; running: string[]; percentiles: string[] }[];
      };
    };
    await expect(page.getByTestId("match-result")).toContainText(recorded.match.result_line);
    expect((await tableRows()).map((r) => r.slice(0, 7))).toEqual(
      recorded.match.rows.map((r) => [
        String(r.number),
        r.scores[0],
        r.running[0],
        r.percentiles[0],
        r.scores[1],
        r.running[1],
        r.percentiles[1],
      ]),
    );
    await expect(page.getByRole("columnheader", { name: "Ann total percentile" })).toBeVisible();
  });

  test("a cumulative match with equal totals goes to a shoot-off", async () => {
    // Equal handicaps on one round (the started set match, switched to two cumulative ends).
    const cumulative = {
      ...STARTED,
      setup: {
        ...(STARTED.setup as Record<string, unknown>),
        match: { system: "cumulative", arrows_per_end: 3, set_points_to_win: null, n_ends: 2 },
      },
    } as Doc;
    const equal = withSets(cumulative, "sm-cum-eq", [[27, 27]]);
    await openMatch(equal);
    // Two ends: the first is in, the second makes the totals equal.
    await expect(page.getByTestId("entry-title")).toHaveText("End 2");
    await enter(27, 27, "end");
    await expect(page.getByTestId("shoot-off-alert")).toBeVisible();
    await enter(10, 9, "shoot-off");
    await expect(page.getByTestId("match-result")).toContainText(
      "Ann won the shoot-off (higher percentile) after equal totals.",
    );
  });
});

test.describe("UI-39: the single match chart", () => {
  /** The marker labels the chart drew (the canvas mirrors them in `data-marker-labels`). */
  async function markerLabels(): Promise<string[]> {
    const raw = await page.getByTestId("match-chart").getAttribute("data-marker-labels");
    return (JSON.parse(raw ?? "[]") as { text: string }[]).map((b) => b.text).sort();
  }

  test("with Graph view on the chart's markers follow the entered sets", async () => {
    await openMatch(
      withSets(STARTED, "sm-chart", [
        [28, 26],
        [26, 28],
      ]),
    );
    await expect(page.getByTestId("graph-view-off")).toBeVisible();
    await setGraphView(page, true);
    await expect(page.getByTestId("match-chart")).toBeVisible();
    await expect.poll(markerLabels).toEqual(["S1", "S1", "S2", "S2"]);
    await expect(page.getByTestId("chart-caption")).toContainText("One set of 3 arrows");
    await enter(28, 26);
    await expect.poll(markerLabels).toEqual(["S1", "S1", "S2", "S2", "S3", "S3"]);
    await setGraphView(page, false);
    await expect(page.getByTestId("match-chart")).toHaveCount(0);
  });

  test("the cumulative chart marks each competitor's running total with T", async () => {
    await openMatch(withSets(CUMULATIVE, "sm-chart-cum", [[24, 20]]));
    await setGraphView(page, true);
    await expect.poll(markerLabels).toEqual(["T", "T"]);
    await expect(page.getByTestId("chart-caption")).toContainText("running total");
    await setGraphView(page, false);
  });
});

test.describe("UI-40: rematches, the series and the exports", () => {
  const LEVEL = withSets(STARTED, "sm-level", LEVEL_SETS, {
    scores: { "0": 9, "1": 9 },
    closest: 1,
  });

  test("an updated-handicap rematch previews the new handicaps, then the series reads 1-1", async () => {
    await openMatch(LEVEL);
    const recorded = fixtureSteps("single_match")[22].result.data as {
      rematch: { handicaps: { same: string[]; updated: string[] } };
    };
    const { same, updated } = recorded.rematch.handicaps;
    await expect(page.getByTestId("rematch-same-handicaps")).toHaveText(
      `Ann ${same[0]}, Ben ${same[1]}`,
    );
    await expect(page.getByTestId("rematch-updated-handicaps")).toHaveText(
      `Ann ${updated[0]}, Ben ${updated[1]}`,
    );
    await page.getByRole("button", { name: "Rematch, updated handicaps" }).click();
    await expect(page.getByTestId("entry-title")).toHaveText("Set 1");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Ann vs Ben");
    await expect(page.getByTestId("handicaps-used")).toHaveText(
      `Handicaps this match: Ann ${updated[0]}, Ben ${updated[1]}`,
    );
    await expect(page.getByTestId("series-tally")).toHaveText("Series: Ann 0 - 1 Ben");
    await expect(page.getByTestId("match-subtitle")).toContainText("Match 2 of 2");
    expect((await storedSeries("sm-level")).series.map((m) => m.handicap_mode)).toEqual([
      "start",
      "updated",
    ]);
    for (let i = 0; i < 3; i++) await enter(28, 26);
    await expect(page.getByTestId("match-result")).toContainText("Ann won 6-0 on set points.");
    await expect(page.getByTestId("series-tally")).toHaveText("Series: Ann 1 - 1 Ben");

    await page.getByRole("link", { name: "Series results" }).click();
    await expect(page).toHaveURL(/#\/e\/sm-level\/series$/);
    await expect(page.getByTestId("series-tally")).toHaveText("Series: Ann 1 - 1 Ben");
    const cards = page.getByTestId("series-match");
    await expect(cards).toHaveCount(2);
    await expect(cards.first()).toContainText("Match 2"); // latest first
    await expect(cards.first().getByTestId("series-result")).toHaveText(
      "Ann won 6-0 on set points.",
    );
    await expect(cards.last().getByTestId("series-result")).toContainText(
      "Ben won the shoot-off (closest to the middle)",
    );
    await expect(cards.first().getByTestId("series-handicaps")).toHaveText(
      `Handicaps used: Ann ${updated[0]}, Ben ${updated[1]}`,
    );
  });

  test("a same-handicap rematch keeps the handicaps", async () => {
    await openMatch(
      withSets(STARTED, "sm-same", [
        [28, 26],
        [28, 26],
        [28, 26],
      ]),
    );
    await page.getByRole("button", { name: "Rematch, same handicaps" }).click();
    await expect(page.getByTestId("handicaps-used")).toHaveText(
      "Handicaps this match: Ann 35, Ben 35",
    );
    expect((await storedSeries("sm-same")).series[1].handicap_mode).toBe("same");
  });

  test("the downloads are the fixture's files except for the timestamp, and the PDF is a PDF", async () => {
    const raw = fixtureSteps("single_match", "validate_document")[0].payload.raw as Doc;
    await open([{ ...raw, id: "sm-dl" }], "#/e/sm-dl/series", (p) =>
      p.getByRole("heading", { name: "Match results" }),
    );
    await expect(page.getByTestId("series-tally")).toHaveText("Series: Ann 2 - 0 Ben");
    await expect(page.getByTestId("series-match")).toHaveCount(3);

    const exported = fixtureSteps("single_match", "export");
    const csv = exported.find((s) => s.payload.kind === "match_results_csv")!.result.data as {
      content: string;
    };
    /** Drop the "Exported" column (the last field), which holds the time of the download. */
    const withoutTime = (text: string) =>
      text.split(/\r?\n/).map((line) => line.replace(/,[^,]*$/, ""));

    await page.getByRole("button", { name: "Download" }).click();
    const [csvDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("menuitem", { name: "Match results (CSV)" }).click(),
    ]);
    expect(csvDownload.suggestedFilename()).toMatch(/^match-results_\d{8}-\d{6}\.csv$/);
    const text = readFileSync(await csvDownload.path(), "utf-8");
    expect(withoutTime(text)).toEqual(withoutTime(csv.content));

    await page.getByRole("button", { name: "Download" }).click();
    const [pdfDownload] = await Promise.all([
      page.waitForEvent("download", { timeout: 240_000 }),
      page.getByRole("menuitem", { name: "Match report (PDF)" }).click(),
    ]);
    expect(pdfDownload.suggestedFilename()).toMatch(/^match-report_\d{8}-\d{6}\.pdf$/);
    expect(
      readFileSync(await pdfDownload.path())
        .subarray(0, 5)
        .toString("latin1"),
    ).toBe("%PDF-");
  });
});
