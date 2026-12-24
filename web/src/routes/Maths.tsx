import { Button, Collapse, Stack, Text, Title } from "@mantine/core";
import { useState } from "react";
import { Demo } from "../maths/Demo";
import { FullExplanation } from "../maths/FullExplanation";
import { SimpleExplanation } from "../maths/SimpleExplanation";
import { usePageTitle } from "../components/usePageTitle";

/**
 * How it works (`#/maths`, UISpec.md 7.3): a plain-language explanation that is always visible
 * and a full derivation that the reader reveals with a button. The reveal state is not stored.
 *
 * @returns The page.
 */
export function Maths() {
  usePageTitle("How it works");
  const [full, setFull] = useState(false);
  return (
    <Stack maw="42rem" mx="auto" gap="md">
      <Title order={1}>How it works</Title>
      <Text>
        Handicapped H2Hs runs fair head-to-head archery between archers of different ability. This
        page explains how, in plain words first. The button after the explanation opens the full
        mathematics, step by step.
      </Text>
      <Stack gap="md" data-testid="simple-explanation">
        <SimpleExplanation demo={<Demo />} />
      </Stack>
      <Button
        variant="default"
        w="fit-content"
        aria-expanded={full}
        aria-controls="full-explanation"
        onClick={() => setFull((value) => !value)}
      >
        {full ? "Hide the full explanation" : "Show the full explanation"}
      </Button>
      <Collapse expanded={full} id="full-explanation">
        <Stack gap="md">
          <Title order={2}>The full explanation</Title>
          <FullExplanation />
        </Stack>
      </Collapse>
    </Stack>
  );
}
