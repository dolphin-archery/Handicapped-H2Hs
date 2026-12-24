import { describe, expect, it } from "vitest";
import { FullExplanation } from "../src/maths/FullExplanation";
import { SYMBOLS } from "../src/maths/symbols";
import { SimpleExplanation } from "../src/maths/SimpleExplanation";
import { render } from "./render";

/** LaTeX commands that are operators, spacing or layout rather than symbols. */
const NOT_SYMBOLS = new Set(
  "frac sqrt exp ln min max sum times approx boxed left right quad qquad pm dots infty le ge bar cdot ,"
    .split(" ")
    .map((name) => `\\${name}`),
);

/**
 * The symbols an equation uses, as keys. Text inside `\\text` and `\\mathrm` is ignored. A letter or
 * Greek command is a symbol; for sigma, mu and H the subscript is kept (a numeric one read as `n`),
 * because `\\sigma_r`, `\\sigma_n` and `H_0`, `H_r` are different quantities; for other letters
 * the subscript (an index such as `k`, `k-1`, `K`) is dropped, so one table row stands for the family.
 *
 * @param tex - LaTeX source.
 * @returns The set of symbol keys.
 */
function symbolsIn(tex: string): Set<string> {
  const stripped = tex
    .replace(/\\(?:begin|end)\{[^{}]*\}/g, "")
    .replace(/\\(?:text|mathrm)\{[^{}]*\}/g, "");
  const found = new Set<string>();
  const pattern = /(\\[A-Za-z]+|[A-Za-z])(?:_(\{[^{}]*\}|\\[A-Za-z]+|[A-Za-z0-9]))?/g;
  for (const match of stripped.matchAll(pattern)) {
    const base = match[1];
    if (NOT_SYMBOLS.has(base)) continue;
    let sub = (match[2] ?? "").replace(/^\{|\}$/g, "");
    if (!["\\sigma", "\\mu", "H"].includes(base)) sub = "";
    if (/^\d+$/.test(sub)) sub = "n";
    found.add(sub === "" ? base : `${base}_${sub}`);
  }
  return found;
}

/**
 * The LaTeX source of every equation inside an element (KaTeX keeps it in an annotation).
 *
 * @param root - The element.
 * @returns The sources.
 */
function equationsIn(root: Element): string[] {
  return [...root.querySelectorAll('annotation[encoding="application/x-tex"]')].map(
    (node) => node.textContent ?? "",
  );
}

describe("the full explanation", () => {
  it("defines every symbol its equations use in the table of symbols", () => {
    const { container } = render(<FullExplanation />);
    const table = container.querySelector('[data-testid="symbol-table"]');
    expect(table).not.toBeNull();
    const defined = new Set(equationsIn(table as Element).flatMap((tex) => [...symbolsIn(tex)]));
    const used = new Set<string>();
    for (const tex of equationsIn(container)) {
      for (const symbol of symbolsIn(tex)) used.add(symbol);
    }
    const missing = [...used].filter((symbol) => !defined.has(symbol));
    expect(missing).toEqual([]);
    expect(SYMBOLS.length).toBeGreaterThan(30);
  });

  it("names no function, file or module of the app or its engine, and cites the software only as a reference", () => {
    const { container: full } = render(<FullExplanation />);
    const { container: simple } = render(<SimpleExplanation />);
    const text = `${full.textContent}\n${simple.textContent}`;
    for (const name of [
      "per_arrow_pmf",
      "n_pass_score_distribution",
      "handicap_scheme",
      "sigma_t",
      "_s_bar",
      "stats.py",
      "models.py",
      "h2h",
      "numpy",
      "Pyodide",
      "decide_pass_winner",
    ]) {
      expect(text).not.toContain(name);
    }
    // archeryutils appears only in the reference list (the last ordered list).
    const withoutReferences = full.cloneNode(true) as HTMLElement;
    const lists = withoutReferences.querySelectorAll("ol");
    lists[lists.length - 1].remove();
    expect(withoutReferences.textContent).not.toContain("archeryutils");
    expect(full.textContent).toContain("archeryutils");
  });
});
