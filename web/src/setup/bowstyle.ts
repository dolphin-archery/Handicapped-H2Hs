import type { ComboboxItem, OptionsFilter } from "@mantine/core";

/**
 * Bowstyle matching by the start of the name (Feedback 8): "R" leaves only Recurve, so typing a
 * letter then Enter, or leaving the field, chooses it (the four bowstyles start with different
 * letters).
 *
 * @param input - Mantine's filter input: the options and the typed search.
 * @returns The options whose label starts with the search, ignoring case.
 */
export const startsWith: OptionsFilter = ({ options, search }) => {
  const typed = search.trim().toLowerCase();
  return (options as ComboboxItem[]).filter((option) =>
    option.label.toLowerCase().startsWith(typed),
  );
};

/**
 * The bowstyle that best matches typed text (Feedback 8), chosen when the field is left: the first
 * whose name starts with the text, else the first that contains it, ignoring case.
 *
 * @param typed - The text in the bowstyle box.
 * @param bowstyles - The bowstyles, in their listed order.
 * @returns The matching bowstyle, or null when the text is blank or matches none (the field then
 *   keeps its value).
 */
export function bestBowstyle(typed: string, bowstyles: string[]): string | null {
  const text = typed.trim().toLowerCase();
  if (text === "") return null;
  const starts = bowstyles.find((b) => b.toLowerCase().startsWith(text));
  return starts ?? bowstyles.find((b) => b.toLowerCase().includes(text)) ?? null;
}
