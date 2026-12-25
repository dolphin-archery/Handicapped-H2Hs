// @vitest-environment node
import { describe, expect, it } from "vitest";
import { eventHomePath, guardEventView, NOT_STARTED_MESSAGE } from "../src/app/guards";
import type { EventDocument } from "../src/engine/types";

/** A document stub at a given stage and status. */
function doc(stage: 0 | 1 | 2 | 3, status: EventDocument["status"] = "setup") {
  return { id: "e1", status, setup: { stage } as EventDocument["setup"] };
}

describe("eventHomePath", () => {
  it.each([
    [doc(0), "/e/e1/setup/1"],
    [doc(1), "/e/e1/setup/2"],
    [doc(2), "/e/e1/setup/3"],
    [doc(3, "running"), "/e/e1/pass"],
    [doc(3, "complete"), "/e/e1/pass"],
  ])("opens %o at %s", (d, path) => {
    expect(eventHomePath(d)).toBe(path);
  });
});

describe("guardEventView", () => {
  it("lets every stage up to the next one through, and sends a later stage back", () => {
    expect(guardEventView(doc(0), { kind: "setup", stage: 1 })).toEqual({ allowed: true });
    expect(guardEventView(doc(0), { kind: "setup", stage: 2 })).toEqual({
      allowed: false,
      redirect: "/e/e1/setup/1",
      message: "Complete Stage 1 first.",
    });
    expect(guardEventView(doc(1), { kind: "setup", stage: 3 })).toEqual({
      allowed: false,
      redirect: "/e/e1/setup/2",
      message: "Complete Stage 2 first.",
    });
    expect(guardEventView(doc(2), { kind: "setup", stage: 3 })).toEqual({ allowed: true });
  });

  it("keeps the setup stages reachable after the start (read-only summaries)", () => {
    for (const stage of [1, 2, 3] as const) {
      expect(guardEventView(doc(3, "running"), { kind: "setup", stage })).toEqual({
        allowed: true,
      });
    }
  });

  it.each([
    { kind: "pass" },
    { kind: "match", index: "0" },
    { kind: "results", tab: "leaderboard" },
  ] as const)("sends %o back to setup before the start", (view) => {
    expect(guardEventView(doc(2), view)).toEqual({
      allowed: false,
      redirect: "/e/e1/setup/3",
      message: NOT_STARTED_MESSAGE,
    });
  });

  it("allows the scoring views once running or complete (D11)", () => {
    for (const status of ["running", "complete"] as const) {
      expect(guardEventView(doc(3, status), { kind: "pass" })).toEqual({ allowed: true });
      expect(guardEventView(doc(3, status), { kind: "match", index: "2" })).toEqual({
        allowed: true,
      });
      expect(guardEventView(doc(3, status), { kind: "results", tab: "archers" })).toEqual({
        allowed: true,
      });
    }
  });

  it("sends an unknown results tab to the leaderboard and a malformed match index to the pass", () => {
    expect(guardEventView(doc(3, "running"), { kind: "results", tab: "charts" })).toMatchObject({
      redirect: "/e/e1/results/leaderboard",
    });
    expect(guardEventView(doc(3, "running"), { kind: "match", index: "x1" })).toMatchObject({
      redirect: "/e/e1/pass",
    });
  });
});

describe("single match events (Feedback 10)", () => {
  const single = (stage: 0 | 1 | 2, status: EventDocument["status"] = "setup") => ({
    id: "e1",
    status,
    format: "single_match" as const,
    setup: { stage },
  });

  it.each([
    [single(0), "/e/e1/setup/1"],
    [single(1), "/e/e1/setup/2"],
    [single(2, "running"), "/e/e1/match"],
    [single(2, "complete"), "/e/e1/match"],
  ])("opens %o at %s", (d, path) => {
    expect(eventHomePath(d)).toBe(path);
  });

  it("has two setup stages: Stage 3 goes to the match", () => {
    expect(guardEventView(single(2, "running"), { kind: "setup", stage: 3 })).toEqual({
      allowed: false,
      redirect: "/e/e1/match",
      message: "",
    });
    expect(guardEventView(single(1), { kind: "setup", stage: 2 })).toEqual({ allowed: true });
  });

  it("needs a started match for the match and series views", () => {
    for (const kind of ["single", "series"] as const) {
      expect(guardEventView(single(1), { kind })).toMatchObject({
        allowed: false,
        redirect: "/e/e1/setup/2",
      });
      expect(guardEventView(single(2, "running"), { kind })).toEqual({ allowed: true });
    }
  });

  it("keeps the round robin views and the single match views apart", () => {
    const running = single(2, "running");
    expect(guardEventView(running, { kind: "pass" })).toMatchObject({ redirect: "/e/e1/match" });
    expect(guardEventView(running, { kind: "results", tab: "leaderboard" })).toMatchObject({
      allowed: false,
    });
    const robin = { ...doc(3, "running"), format: "round_robin" as const };
    expect(guardEventView(robin, { kind: "single" })).toMatchObject({ redirect: "/e/e1/pass" });
    expect(guardEventView(robin, { kind: "series" })).toMatchObject({ allowed: false });
    // An event stored before Feedback 10 has no format and is a round robin.
    expect(guardEventView(doc(3, "running"), { kind: "pass" })).toEqual({ allowed: true });
  });
});
