import { describe, expect, it } from "vitest";
import { exportsFor, localIso } from "../src/components/exports";
import type { EventDocument } from "../src/engine/types";

describe("localIso", () => {
  it("writes the local clock time with no offset, as export's now_iso expects", () => {
    expect(localIso(new Date(2026, 9, 4, 15, 30, 12, 345))).toBe("2026-10-04T15:30:12");
    expect(localIso(new Date(2026, 0, 2, 3, 4, 5))).toBe("2026-01-02T03:04:05");
  });
});

describe("exportsFor", () => {
  it("offers a single match its two downloads and a round robin its three", () => {
    const single = { format: "single_match" } as EventDocument;
    expect(exportsFor(single).map((e) => e.kind)).toEqual([
      "match_results_csv",
      "match_report_pdf",
    ]);
    expect(exportsFor({ format: "round_robin" } as EventDocument).map((e) => e.kind)).toEqual([
      "leaderboard_csv",
      "archer_results_csv",
      "results_pdf",
    ]);
  });
});
