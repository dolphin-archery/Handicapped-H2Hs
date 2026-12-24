import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { PassTableRow } from "../src/engine/types";
import { PassTable } from "../src/scoring/PassTable";
import { render } from "./render";

/**
 * A pass table row with the given archer and winner text.
 *
 * @param archer - The archer's name.
 * @param winner - "Yes", "No" or "-".
 * @returns The row, as the bridge sends it.
 */
function row(archer: string, winner: string): PassTableRow {
  return {
    archer,
    score: "100",
    percentile: "50.0%",
    start_handicap: "-",
    handicap: "40.0",
    winner,
  };
}

describe("PassTable", () => {
  it("colours Yes green and No red, keeps the text, and leaves a bye's dash plain (Feedback 8)", () => {
    render(
      <PassTable
        groups={[[row("Ann", "Yes"), row("Ben", "No")], [row("Cat", "-")]]}
        showStartHandicap={false}
      />,
    );
    const table = screen.getByTestId("pass-table");
    const yes = within(table).getByText("Yes");
    const no = within(table).getByText("No");
    const bye = within(table).getByText("-");
    expect(yes.closest("td")).toHaveStyle({ color: "var(--mantine-color-green-text)" });
    expect(no.closest("td")).toHaveStyle({ color: "var(--mantine-color-red-text)" });
    expect(bye.closest("td")?.getAttribute("style") ?? "").not.toContain("color");
  });
});
