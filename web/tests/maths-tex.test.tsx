import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Tex } from "../src/maths/Tex";
import { render } from "./render";

/** UI-31: equations on the maths page are typeset by KaTeX (decision D19). */
describe("Tex", () => {
  it("renders a sample equation as KaTeX markup", () => {
    const { container } = render(
      <Tex>{String.raw`P(r > R) = \exp\!\left(-\frac{R^2}{\sigma_r^2}\right)`}</Tex>,
    );
    expect(container.querySelector(".katex")).not.toBeNull();
    expect(container.querySelector(".katex-mathml")).not.toBeNull();
  });

  it("renders display mode on its own line", () => {
    const { container } = render(<Tex block>{String.raw`x^2`}</Tex>);
    expect(container.querySelector(".katex-display")).not.toBeNull();
  });

  it("throws on invalid LaTeX, so a typo cannot ship", () => {
    expect(() => render(<Tex>{String.raw`\notacommand`}</Tex>)).toThrow();
    expect(screen.queryByText("notacommand")).toBeNull();
  });
});
