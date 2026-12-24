import { Button, Stack, Text } from "@mantine/core";
import { modals } from "@mantine/modals";
import type { EventFormat } from "../engine/types";

/** The two formats as the modal offers them (UISpec.md 7.3, New event; decision D22). */
const CHOICES: { format: EventFormat; label: string; description: string }[] = [
  {
    format: "round_robin",
    label: "Round robin",
    description: "A group of archers or teams, each shooting against every other in turn.",
  },
  {
    format: "single_match",
    label: "Single match",
    description: "Two archers or teams in a one-off match, with optional rematches.",
  },
];

/**
 * Ask what kind of event to create. There is no default: the user chooses one of the two formats,
 * which decides the setup stages (AISpec.md 5.9).
 *
 * @param onChoose - Called with the chosen format once the modal has closed.
 */
export function openNewEventModal(onChoose: (format: EventFormat) => void): void {
  modals.open({
    title: "What kind of event?",
    children: (
      <Stack>
        {CHOICES.map(({ format, label, description }) => (
          <Button
            key={format}
            variant="default"
            h="auto"
            p="md"
            fullWidth
            data-testid={`format-${format}`}
            styles={{
              inner: { justifyContent: "flex-start" },
              label: { whiteSpace: "normal", textAlign: "left" },
            }}
            onClick={() => {
              modals.closeAll();
              onChoose(format);
            }}
          >
            <Stack gap={2}>
              <Text fw={700}>{label}</Text>
              <Text size="sm" c="dimmed" fw={400}>
                {description}
              </Text>
            </Stack>
          </Button>
        ))}
      </Stack>
    ),
  });
}
