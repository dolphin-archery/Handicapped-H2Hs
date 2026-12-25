import { Alert, Button, Group, Stack, Text } from "@mantine/core";
import { useState } from "react";
import { useCurrentEvent } from "../app/currentEvent";
import { useServices } from "../app/services";
import { EngineError } from "../engine/client";
import type { SingleMatchData, SingleMatchDocument } from "../engine/types";

const LABELS = { same: "Rematch, same handicaps", updated: "Rematch, updated handicaps" } as const;

/**
 * The rematch choice once the latest match is decided (UISpec.md 7.3, Single match scoring):
 * a button per mode the bridge offers, each with the handicaps that rematch would use, so the new
 * handicaps are visible before starting. Starting calls `rematch`, stores the document and hands
 * the new match to the page.
 *
 * @param props.doc - The single match document.
 * @param props.data - The bridge's data for the current match.
 * @param props.onChange - Called with the data of the new match once it is stored.
 * @returns The panel, or nothing while the match is undecided.
 */
export function RematchPanel({
  doc,
  data,
  onChange,
}: {
  doc: SingleMatchDocument;
  data: SingleMatchData;
  onChange: (data: SingleMatchData) => void;
}) {
  const { engine } = useServices();
  const { commit } = useCurrentEvent();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { rematch, match } = data;
  if (!rematch.available) return null;
  const names = match.competitors.map((c) => c.name);

  async function start(mode: "same" | "updated") {
    setBusy(mode);
    setError(null);
    try {
      const answer = await engine.call("rematch", { doc, mode });
      if (!answer.ok) {
        setError(answer.error.message);
        return;
      }
      if (await commit(answer.data.document)) onChange(answer.data);
    } catch (caught) {
      setError(caught instanceof EngineError ? caught.message : String(caught));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Stack gap="xs" data-testid="rematch-panel">
      <Text fw={600}>Another match?</Text>
      {error !== null && <Alert color="red">{error}</Alert>}
      <Group align="flex-start" gap="md">
        {rematch.modes.map((mode) => (
          <Stack key={mode} gap={4} maw={260}>
            <Button
              variant="default"
              loading={busy === mode}
              disabled={busy !== null}
              onClick={() => void start(mode)}
            >
              {LABELS[mode]}
            </Button>
            {rematch.handicaps !== null && (
              <Text size="xs" c="dimmed" data-testid={`rematch-${mode}-handicaps`}>
                {names.map((name, i) => `${name} ${rematch.handicaps?.[mode][i]}`).join(", ")}
              </Text>
            )}
          </Stack>
        ))}
      </Group>
    </Stack>
  );
}
