import { Text } from "@mantine/core";
import type { ReactNode } from "react";

/**
 * A figure with a visible caption (UISpec.md 7.3). The drawing inside carries its own accessible
 * name (`role="img"` and `aria-label`); the caption says what to see in it.
 *
 * @param props.caption - The caption text.
 * @param props.children - The drawing(s).
 * @returns The figure.
 */
export function Figure({ caption, children }: { caption: ReactNode; children: ReactNode }) {
  return (
    <figure style={{ margin: "var(--mantine-spacing-sm) 0" }}>
      {children}
      <Text component="figcaption" size="sm" c="dimmed" mt="xs">
        {caption}
      </Text>
    </figure>
  );
}
