import katex from "katex";
import "katex/dist/katex.min.css";
import { useMemo } from "react";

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
  const Tag = block ? "div" : "span";
  return (
    <Tag className={block ? "tex-block" : undefined} dangerouslySetInnerHTML={{ __html: html }} />
  );
}
