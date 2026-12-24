import { matchPath } from "react-router";
import { useSettings } from "../app/settings";
import { FIELD_HELP, type FieldKey } from "./content";

/** Hash-route patterns of the pages that take input, where the Help toggle is shown (D21). */
const INPUT_PAGES = [
  "/",
  "/calculator",
  "/maths",
  "/e/:id/setup/:stage",
  "/e/:id/pass",
  "/e/:id/pass/match/:i",
  "/e/:id/match",
  "/e/:id/series",
];

/**
 * Whether a route is a page that takes input (so it has the Help toggle and can show help).
 *
 * @param pathname - The router path, for example "/e/abc/pass".
 * @returns True for Home, the calculator, the maths demo and the setup, pass, match and series
 *   pages; false for About, results and the rest.
 */
export function isInputPage(pathname: string): boolean {
  return INPUT_PAGES.some((pattern) => matchPath({ path: pattern, end: true }, pathname) !== null);
}

/**
 * Whether help is switched on (Feedback 12, decision D21: a device setting, off by default).
 * Pages that take input read this to show their "How to use this page" panel and field
 * descriptions.
 *
 * @returns True when the Help chip in the header is on.
 */
export function useHelp(): boolean {
  return useSettings().settings.help;
}

/**
 * The description to put under an input (Feedback 12). With Help off it returns the input's own
 * description unchanged, so the page looks as before; with Help on it adds the field's help.
 *
 * @returns A function taking the field's key and its existing description (if any) and returning
 *   the description to pass to the input, or undefined for none.
 */
export function useFieldHelp(): (key: FieldKey, existing?: string) => string | undefined {
  const on = useHelp();
  return (key, existing) => (on ? [existing, FIELD_HELP[key]].filter(Boolean).join(" ") : existing);
}

/**
 * Props that put an input's description below the input while Help is on, so that inputs side by
 * side in a grid stay level even when their descriptions wrap differently. Empty while Help is
 * off, so inputs keep their usual layout.
 *
 * @returns Props to spread on a Mantine input.
 */
export function useHelpInputProps(): {
  inputWrapperOrder?: ("label" | "input" | "description" | "error")[];
} {
  return useHelp() ? { inputWrapperOrder: ["label", "input", "description", "error"] } : {};
}
