import katex from "katex";
import "katex/dist/katex.min.css";
import { useEffect, useMemo, useRef, useState } from "react";

/**
 * A display equation in a box that scrolls sideways when the equation is wider than the screen,
 * and then can be focused so that keyboard users can scroll it.
 *
 * @param props.html - KaTeX's markup.
 * @returns The box.
 */
function ScrollingBlock({ html }: { html: string }) {
  const box = useRef<HTMLDivElement | null>(null);
  const [overflows, setOverflows] = useState(false);
  useEffect(() => {
    const element = box.current;
    if (element === null) return;
    const check = () => setOverflows(element.scrollWidth > element.clientWidth);
    check();
    // The equation's own size changes when KaTeX's fonts arrive, without the box changing size.
    const observer = new ResizeObserver(check);
    observer.observe(element);
    const equation = element.querySelector(".katex");
    if (equation) observer.observe(equation);
    document.fonts?.addEventListener("loadingdone", check);
    return () => {
      observer.disconnect();
      document.fonts?.removeEventListener("loadingdone", check);
    };
  }, [html]);
  return (
    <div
      ref={box}
      tabIndex={overflows ? 0 : undefined}
      role={overflows ? "group" : undefined}
      aria-label={overflows ? "Equation (scrolls sideways)" : undefined}
      style={{ overflowX: "auto", overflowY: "hidden", maxWidth: "100%" }}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}

/**
 * A LaTeX equation typeset with KaTeX (decision D19). KaTeX and its stylesheet and fonts are
 * bundled and are only loaded with the maths page, which imports this module lazily.
 *
 * @param props.children - The LaTeX source (write it as a raw string, e.g. String.raw`\sigma_r`).
 * @param props.block - Display mode (centred, on its own line) instead of inline.
 * @returns The typeset equation; invalid LaTeX throws, so a typo fails the tests.
 */
export function Tex({ children, block = false }: { children: string; block?: boolean }) {
  const html = useMemo(
    () => katex.renderToString(children, { displayMode: block, throwOnError: true }),
    [children, block],
  );
  return block ? (
    <ScrollingBlock html={html} />
  ) : (
    <span dangerouslySetInnerHTML={{ __html: html }} />
  );
}
