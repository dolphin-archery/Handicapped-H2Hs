import { matchPath } from "react-router";
import { useSettings } from "../app/settings";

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
